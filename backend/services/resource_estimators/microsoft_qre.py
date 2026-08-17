from __future__ import annotations

import importlib.metadata as importlib_metadata
import math
from dataclasses import dataclass
from typing import Any

from backend.services.compilers.base import CompilationResult
from backend.services.resource_estimators.base import ResourceEstimatorError
from backend.services.resource_estimators.base import ResourceEstimatorUnavailable
from backend.services.resource_estimators.physical_qdk_adapter import VERIFIED_QDK_HARDWARE_MODELS
from backend.services.resource_estimators.physical_qdk_adapter import physical_profile_to_qdk_model
from backend.services.resource_estimators.qre_trace_adapter import logical_ir_to_qdk_trace


QDK_QEC_MODELS = {"surface_code", "surface_code_low_move"}
QDK_API = "qdk.qre.Trace.estimate"
ESTIMATOR_KEY = "microsoft_qre"


@dataclass(frozen=True)
class _Candidate:
    result: Any
    distance: int
    factory_name: str | None


class MicrosoftQreEstimator:
    key = ESTIMATOR_KEY

    def estimate(self, compilation: CompilationResult) -> dict[str, Any]:
        if compilation.estimation_context is None:
            raise ResourceEstimatorError("Microsoft QRE requires an estimation context.")
        if compilation.logical_ir is None:
            raise ResourceEstimatorError("Microsoft QRE requires LogicalIR v1.")

        qdk = _load_qdk_runtime()
        adapter = logical_ir_to_qdk_trace(compilation.logical_ir)
        context = compilation.estimation_context
        if not 0 < context.qec.error_budget <= 1:
            raise ResourceEstimatorError("qec.error_budget must be greater than 0 and no greater than 1.")

        physical = physical_profile_to_qdk_model(context.physical_hardware)
        if isinstance(physical.model, dict):
            raise ResourceEstimatorUnavailable("Microsoft QRE hardware model construction failed; no fallback model is permitted.")

        qec_name, qec_parameters, distances = _qec_configuration(context.qec)
        hardware_model = physical.metadata["selected_qdk_hardware_model"]
        supported_qec_models = VERIFIED_QDK_HARDWARE_MODELS[hardware_model]["supported_qec_models"]
        if qec_name not in supported_qec_models:
            raise ResourceEstimatorError(
                f"Microsoft QRE hardware model '{hardware_model}' does not support QEC model '{qec_name}'. "
                f"Supported QEC models: {', '.join(supported_qec_models)}."
            )
        try:
            psspc_trace = qdk["PSSPC"](num_ts_per_rotation=20).transform(adapter.trace)
            if psspc_trace is None:
                raise ResourceEstimatorError("Microsoft QRE PSSPC transform did not produce an estimable trace.")
            qre_trace = qdk["LatticeSurgery"]().transform(psspc_trace)
            if qre_trace is None:
                raise ResourceEstimatorError("Microsoft QRE lattice-surgery transform did not produce an estimable trace.")
            candidates = _estimate_candidates(
                qre_trace=qre_trace,
                architecture=physical.model,
                qec_name=qec_name,
                qec_parameters=qec_parameters,
                distances=distances,
                max_error=context.qec.error_budget,
                qdk=qdk,
            )
        except ResourceEstimatorError:
            raise
        except Exception as exc:
            raise ResourceEstimatorError(f"Microsoft QRE execution failed ({type(exc).__name__}): {exc}") from exc

        if not candidates:
            raise ResourceEstimatorError(
                "Microsoft QRE produced no feasible estimate for the selected hardware, QEC model, and error budget. "
                "No heuristic result was substituted."
            )

        pareto = _pareto_candidates(candidates)
        selected = min(pareto, key=lambda candidate: (candidate.result.qubits, candidate.result.runtime, candidate.result.error))
        result = selected.result
        properties = _result_properties(result, qdk["property_keys"])
        factories = _factory_summary(result, qdk["instruction_name"])
        qdk_version = _qdk_version()
        qec_summary = {
            "source": context.qec.qec_model_source,
            "name": qec_name,
            "class": qdk["qec_classes"][qec_name].__name__,
            "parameters": qec_parameters,
            "evaluated_distances": distances,
            "selected_distance": selected.distance,
        }
        execution = {
            "provider": "Microsoft Quantum Development Kit",
            "package": "qdk",
            "package_version": qdk_version,
            "api": QDK_API,
            "status": "succeeded",
            "fallback_used": False,
            "selection_policy": "minimum physical qubits, then runtime, across the QDK Pareto frontier",
            "candidate_count": len(candidates),
            "pareto_result_count": len(pareto),
        }
        physical_counts = {
            "physicalQubits": int(result.qubits),
            "runtime": int(result.runtime),
            "rqops": None,
            "breakdown": properties,
        }

        return {
            "physical_qubits": int(result.qubits),
            "runtime": int(result.runtime),
            "runtime_unit": "ns",
            "rqops": None,
            "rqops_status": "unavailable_from_qdk.qre",
            "logical_error": float(result.error),
            "selected_code_distance": selected.distance,
            "logical_counts": {
                "sourceQubits": adapter.summary["source_qubit_count"],
                "activeQubits": adapter.summary["active_qubit_count"],
                "qreComputeQubits": int(qre_trace.compute_qubits),
                "qreTotalQubits": int(qre_trace.total_qubits),
                "qreGates": int(qre_trace.num_gates),
                "qreDepth": int(qre_trace.depth),
            },
            "physical_counts": physical_counts,
            "physical_counts_formatted": {"runtime": f"{int(result.runtime)} ns"},
            "factories": factories,
            "pareto_results": [_candidate_payload(candidate, qdk["property_keys"], qdk["instruction_name"]) for candidate in pareto],
            "job_params": {
                "max_error": context.qec.error_budget,
                "num_ts_per_rotation": 20,
                "qec_model": qec_name,
                "qec_parameters": qec_parameters,
            },
            "report_data": {
                "selection_policy": execution["selection_policy"],
                "candidate_count": len(candidates),
                "pareto_result_count": len(pareto),
            },
            "qre_mode": self.key,
            "qre_input_source": "logical_ir_v1_compacted_qdk_trace",
            "qdk_version": qdk_version,
            "qre_execution": execution,
            "qre_trace": adapter.summary,
            "qre_assumptions": {
                "qre_execution_model": self.key,
                "qre_translation_model": "logical_ir_to_qdk_qre_trace",
                "input_representation": "qdk.qre.Trace",
                "qre_transform": "qdk.qre.PSSPC -> qdk.qre.LatticeSurgery -> qdk.qre.Trace.estimate",
                "qdk_version": qdk_version,
                "estimator_mode": self.key,
                "max_error": context.qec.error_budget,
                "num_ts_per_rotation": 20,
                "qec_model": qec_summary,
                "physical_hardware_profile": context.physical_hardware.to_dict(),
                "physical_hardware": physical.metadata,
                "logical_architecture": context.logical_architecture.to_dict(),
                "network_profile": context.network.to_dict() if context.network is not None else None,
                "remote_cost_policy": "fail_closed_when_remote_operations_are_present",
                "rqops_limitation": "The qdk.qre API does not expose rQOPS; QCE reports it as unavailable.",
                "translation_notes": [
                    "QCE sends a real qdk.qre.Trace built from the compiled LogicalIR.",
                    "Qubit wires unused by every compiled operation are removed only from the estimator input; the exported mapping preserves their original indices.",
                    "Rotation synthesis uses QDK PSSPC with 20 T states per arbitrary rotation, followed by QDK lattice surgery.",
                    "Magic-state costs use the Microsoft QDK Litinski19Factory model when the transformed trace requires resource states.",
                    "Remote operations fail closed because remote-link costs are not implemented.",
                ],
            },
        }


def _load_qdk_runtime() -> dict[str, Any]:
    try:
        from qdk.qre import LatticeSurgery, PSSPC, instruction_name
        from qdk.qre.models.factories import Litinski19Factory
        from qdk.qre.models.qec import SurfaceCode, SurfaceCodeLowMove
        from qdk.qre import property_keys
    except (ImportError, ModuleNotFoundError) as exc:
        raise ResourceEstimatorUnavailable(
            "Microsoft QRE is unavailable. Install the pinned qdk[qre] dependency; "
            "QCE will not substitute heuristic estimates."
        ) from exc
    return {
        "LatticeSurgery": LatticeSurgery,
        "PSSPC": PSSPC,
        "Litinski19Factory": Litinski19Factory,
        "instruction_name": instruction_name,
        "property_keys": property_keys,
        "qec_classes": {
            "surface_code": SurfaceCode,
            "surface_code_low_move": SurfaceCodeLowMove,
        },
    }


def _qec_configuration(qec: Any) -> tuple[str, dict[str, Any], list[int]]:
    name = str(qec.qec_model_name).strip().lower()
    if name not in QDK_QEC_MODELS:
        raise ResourceEstimatorError(
            f"Microsoft QRE model '{name}' is not verified by QCE. Supported models: {', '.join(sorted(QDK_QEC_MODELS))}."
        )
    source = str(qec.qec_model_source).strip().lower()
    if source not in {"azure_builtin", "custom"}:
        raise ResourceEstimatorError("qec.qec_model_source must be azure_builtin or custom.")

    allowed = {
        "surface_code": {
            "crossing_prefactor": float,
            "error_correction_threshold": float,
            "one_qubit_gate_depth": int,
            "two_qubit_gate_depth": int,
            "code_cycle_override": int,
            "code_cycle_offset": int,
            "distance": int,
        },
        "surface_code_low_move": {
            "crossing_prefactor": float,
            "error_correction_threshold": float,
            "code_cycle_override": int,
            "code_cycle_offset": int,
            "distance": int,
        },
    }[name]
    raw = qec.qec_model_parameters if source == "custom" else {}
    parameters: dict[str, Any] = {}
    for key, value in raw.items():
        if value in {None, ""}:
            continue
        if key not in allowed:
            raise ResourceEstimatorError(
                f"QEC model {name} does not support parameter '{key}'. Supported parameters: {', '.join(sorted(allowed))}."
            )
        try:
            parameters[key] = _coerce_qec_parameter(key, value, allowed[key])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ResourceEstimatorError(f"Invalid qec.qec_model_parameters.{key}: {value}.") from exc

    fixed_distance = parameters.pop("distance", None)
    if fixed_distance is None:
        distances = list(range(3, 26, 2))
    else:
        if fixed_distance < 3 or fixed_distance > 25 or fixed_distance % 2 == 0:
            raise ResourceEstimatorError("QEC distance must be an odd integer from 3 through 25 for the installed QDK model.")
        distances = [fixed_distance]
    return name, parameters, distances


def _coerce_qec_parameter(key: str, value: Any, parameter_type: type) -> int | float:
    if isinstance(value, bool):
        raise ValueError("boolean values are not numeric QEC parameters")
    if parameter_type is int:
        numeric = float(value)
        if not numeric.is_integer():
            raise ValueError("integer required")
        coerced: int | float = int(numeric)
    else:
        coerced = float(value)

    if not math.isfinite(float(coerced)):
        raise ValueError("finite value required")
    if key == "error_correction_threshold" and not 0 < coerced <= 1:
        raise ValueError("probability must be in (0, 1]")
    if key == "crossing_prefactor" and coerced <= 0:
        raise ValueError("positive value required")
    if key in {"one_qubit_gate_depth", "two_qubit_gate_depth", "code_cycle_offset"} and coerced < 0:
        raise ValueError("non-negative value required")
    if key == "code_cycle_override" and coerced <= 0:
        raise ValueError("positive value required")
    return coerced


def _estimate_candidates(
    *,
    qre_trace: Any,
    architecture: Any,
    qec_name: str,
    qec_parameters: dict[str, Any],
    distances: list[int],
    max_error: float,
    qdk: dict[str, Any],
) -> list[_Candidate]:
    ctx = architecture.context()
    root_isa = ctx.isa
    resource_states = qre_trace.resource_states or {}
    needs_factory = bool(resource_states)
    factories = list(qdk["Litinski19Factory"]().provided_isa(root_isa, ctx)) if needs_factory else [None]
    if needs_factory and not factories:
        raise ResourceEstimatorError(
            "Microsoft QRE requires magic-state factories for this circuit, but the selected physical error rates "
            "do not satisfy the verified Litinski factory model."
        )

    candidates: list[_Candidate] = []
    qec_class = qdk["qec_classes"][qec_name]
    for distance in distances:
        qec_instances = list(qec_class(distance=distance, **qec_parameters).provided_isa(root_isa, ctx))
        for qec_isa in qec_instances:
            for factory_isa in factories:
                isa = qec_isa if factory_isa is None else qec_isa + factory_isa
                result = qre_trace.estimate(isa, max_error)
                if result is not None:
                    candidates.append(
                        _Candidate(
                            result=result,
                            distance=distance,
                            factory_name=None if factory_isa is None else "Litinski19Factory",
                        )
                    )
    return candidates


def _pareto_candidates(candidates: list[_Candidate]) -> list[_Candidate]:
    pareto: list[_Candidate] = []
    for candidate in candidates:
        dominated = any(
            other is not candidate
            and other.result.qubits <= candidate.result.qubits
            and other.result.runtime <= candidate.result.runtime
            and (other.result.qubits < candidate.result.qubits or other.result.runtime < candidate.result.runtime)
            for other in candidates
        )
        if not dominated:
            pareto.append(candidate)
    return sorted(pareto, key=lambda candidate: (candidate.result.qubits, candidate.result.runtime, candidate.result.error))


def _result_properties(result: Any, property_keys: Any) -> dict[str, Any]:
    properties = result.properties
    return {
        "algorithmComputeQubits": properties.get(property_keys.ALGORITHM_COMPUTE_QUBITS, 0),
        "algorithmMemoryQubits": properties.get(property_keys.ALGORITHM_MEMORY_QUBITS, 0),
        "logicalComputeQubits": properties.get(property_keys.LOGICAL_COMPUTE_QUBITS, 0),
        "logicalMemoryQubits": properties.get(property_keys.LOGICAL_MEMORY_QUBITS, 0),
        "physicalQubitsForAlgorithm": properties.get(property_keys.PHYSICAL_COMPUTE_QUBITS, 0),
        "physicalQubitsForFactories": properties.get(property_keys.PHYSICAL_FACTORY_QUBITS, 0),
        "physicalQubitsForMemory": properties.get(property_keys.PHYSICAL_MEMORY_QUBITS, 0),
    }


def _factory_summary(result: Any, instruction_name: Any) -> list[dict[str, Any]]:
    return [
        {
            "instruction_id": int(instruction_id),
            "instruction": instruction_name(instruction_id),
            "copies": int(factory.copies),
            "runs": int(factory.runs),
            "states": int(factory.states),
            "error_rate": float(factory.error_rate),
        }
        for instruction_id, factory in result.factories.items()
    ]


def _candidate_payload(candidate: _Candidate, property_keys: Any, instruction_name: Any) -> dict[str, Any]:
    return {
        "physical_qubits": int(candidate.result.qubits),
        "runtime": int(candidate.result.runtime),
        "logical_error": float(candidate.result.error),
        "distance": candidate.distance,
        "factory_model": candidate.factory_name,
        "physical_breakdown": _result_properties(candidate.result, property_keys),
        "factories": _factory_summary(candidate.result, instruction_name),
    }


def _qdk_version() -> str:
    try:
        return importlib_metadata.version("qdk")
    except importlib_metadata.PackageNotFoundError as exc:
        raise ResourceEstimatorUnavailable("Microsoft QRE package metadata is unavailable.") from exc
