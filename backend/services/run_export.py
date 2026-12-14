from __future__ import annotations

from datetime import datetime
from datetime import timezone
from typing import Any
from uuid import uuid4

from backend.IR.qasm import export_circuit_to_qasm
from backend.services.circuit_service import circuit_summary
from backend.services.compilers.base import CompilationResult
from backend.services.compilers.pandora_topology import validate_pandora_comparison_ready


def build_reproducible_run_export(
    *,
    qasm: str,
    target_config: dict[str, Any],
    requested_compiler_backend: str,
    requested_resource_estimator: str,
    estimation_profiles: dict[str, Any] | None,
    compilation: CompilationResult,
    resource_estimator_key: str,
    metrics: dict[str, Any],
    routing_artifacts: dict[str, Any],
) -> dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()
    run_id = f"run_{uuid4().hex}"
    logical_ir = compilation.logical_ir.to_dict() if compilation.logical_ir is not None else None
    logical_analysis = logical_ir.get("metadata", {}).get("analysis") if logical_ir is not None else None
    qre_trace = metrics.get("qre_trace", {})
    qre_assumptions = metrics.get("qre_assumptions", {})
    qre_execution = metrics.get("qre_execution", {})
    comparison_readiness = _architecture_comparison_readiness(compilation)

    return {
        "schema_version": "reproducible_run_export.v2",
        "run_id": run_id,
        "timestamp": timestamp,
        "input": {
            "original_qasm": qasm,
            "requested_compiler_backend": requested_compiler_backend,
            "requested_resource_estimator": requested_resource_estimator,
            "selected_resource_estimator": resource_estimator_key,
            "requested_estimation_profiles": estimation_profiles or {},
        },
        "compilation": {
            "selected_compiler": compilation.compiler,
            "compiler_version": _compiler_version(compilation.compiler),
            "compiler_configuration": _compiler_configuration(compilation, routing_artifacts),
            "ftarget_configuration": target_config,
            "original_summary": circuit_summary(compilation.original_circuit),
            "compiled_summary": circuit_summary(compilation.compiled_circuit),
            "compiled_qasm": export_circuit_to_qasm(compilation.compiled_circuit),
            "compiler_warnings": compilation.warnings,
            "placement_routing": _placement_routing(compilation, routing_artifacts),
            "architecture_comparison": comparison_readiness,
            "topology_layers": _topology_layers(compilation),
        },
        "logical_ir": {
            "serialized": logical_ir,
            "operation_counts": logical_ir.get("operation_counts") if logical_ir else None,
            "logical_depth": _logical_depth(logical_analysis),
            "local_operations": _operations_by_kind(logical_ir, remote=False),
            "remote_operations": _operations_by_kind(logical_ir, remote=True),
            "unsupported_operations": _unsupported_operations(metrics),
            "skipped_operations": qre_trace.get("skipped_operations", []),
            "analysis": logical_analysis,
        },
        "qre_input": {
            "input_representation": qre_assumptions.get("input_representation"),
            "trace_operation_summary": {
                "source_qubits": qre_trace.get("source_qubit_count"),
                "active_qubits": qre_trace.get("active_qubit_count"),
                "removed_inactive_qubits": qre_trace.get("removed_inactive_qubit_count"),
                "mapped_operation_count": qre_trace.get("mapped_operation_count"),
                "skipped_operation_count": qre_trace.get("skipped_operation_count"),
                "instruction_counts": qre_trace.get("instruction_counts"),
            },
            "active_qubit_mapping": qre_trace.get("qubit_mapping", {}),
            "logical_ir_to_qre_mapping": qre_trace.get("mapped_operations", []),
            "angle_parameters": _angle_parameters(qre_trace),
            "skipped_operations": qre_trace.get("skipped_operations", []),
            "compaction_policy": qre_trace.get("compaction_policy"),
            "trace_json": qre_trace.get("trace_json"),
        },
        "qre_execution": qre_execution,
        "estimation_assumptions": {
            "physical_hardware_profile": qre_assumptions.get("physical_hardware_profile"),
            "physical_hardware": qre_assumptions.get("physical_hardware"),
            "normalized_qdk_hardware_parameters": (
                qre_assumptions.get("physical_hardware", {}).get("normalized_qdk_parameters")
                if isinstance(qre_assumptions.get("physical_hardware"), dict)
                else None
            ),
            "qec_model": qre_assumptions.get("qec_model"),
            "error_budget": qre_assumptions.get("max_error"),
            "qdk_version": qre_assumptions.get("qdk_version") or metrics.get("qdk_version"),
            "estimator_mode": qre_assumptions.get("estimator_mode") or metrics.get("qre_mode"),
            "selected_code_distance": metrics.get("selected_code_distance"),
            "qre_transform": qre_assumptions.get("qre_transform"),
            "factory_model": "Litinski19Factory" if metrics.get("factories") else None,
            "num_ts_per_rotation": metrics.get("job_params", {}).get("num_ts_per_rotation"),
        },
        "results": {
            "physical_qubits": metrics.get("physical_qubits"),
            "runtime": metrics.get("runtime"),
            "runtime_unit": metrics.get("runtime_unit"),
            "estimated_error": metrics.get("logical_error"),
            "physical_layer_assessment": metrics.get("physical_layer_assessment"),
            "qre_metrics": metrics,
        },
        "limitations": [
            "Remote operations fail closed because remote-link resource costs are not implemented.",
            "Network profile metadata is carried for traceability but is not included unless a supported remote-cost model is implemented.",
            "The qdk.qre API does not expose rQOPS, so QCE reports rQOPS as unavailable.",
            "For QDK GateBased, separate 1Q, SX, 2Q, and measurement errors are reduced to one aggregate error_rate using max(...).",
        ],
        "reproduction": {
            "pipeline": "input QASM -> Qiskit/Pandora -> LogicalIR -> active-qubit compaction -> qdk.qre.Trace -> PSSPC -> LatticeSurgery -> Trace.estimate",
            "instructions": [
                "Use original_qasm and ftarget_configuration as inputs.",
                "Use the selected compiler and compiler_configuration to recreate the compiled circuit.",
                "Use serialized LogicalIR and qre_input.logical_ir_to_qre_mapping to recreate the QDK Trace.",
                "Use estimation_assumptions to instantiate the same QDK physical model and QEC model.",
                "Apply PSSPC with the recorded rotation-synthesis setting, then LatticeSurgery.",
                "Enumerate the recorded QEC distances and factory model, call Trace.estimate with the recorded error budget, and apply the recorded selection policy.",
            ],
        },
    }


def _compiler_version(compiler: str) -> str:
    if compiler == "pandora":
        return "pandora-installed-package"
    if compiler == "qiskit_ftarget":
        try:
            import qiskit

            return getattr(qiskit, "__version__", "unknown")
        except Exception:
            return "unknown"
    return "unknown"


def _topology_layers(compilation: CompilationResult) -> dict[str, Any]:
    target_config = getattr(compilation.target, "config", {})
    if not isinstance(target_config, dict):
        return {}
    architecture_metadata = target_config.get("architecture_metadata", {})
    if not isinstance(architecture_metadata, dict):
        return {}
    layers = architecture_metadata.get("topology_layers", {})
    layers = layers if isinstance(layers, dict) else {}
    coupling_map = getattr(compilation.target, "cmap", None)
    if coupling_map is None:
        return layers
    return {
        **layers,
        "compiler": {
            "role": "placement_and_routing",
            "node_semantics": "logical_qubit",
            **layers.get("compiler", {}),
            "topology_type": compilation.target.type,
            "node_count": compilation.target.total_qubits,
            "coupling_map": [list(edge) for edge in coupling_map.get_edges()],
        },
    }


def _compiler_configuration(compilation: CompilationResult, routing_artifacts: dict[str, Any]) -> dict[str, Any]:
    logical_ir = compilation.logical_ir.to_dict() if compilation.logical_ir is not None else {}
    compiler_metadata = logical_ir.get("metadata", {}).get("compiler_metadata", {})
    return {
        "compiler_metadata": compiler_metadata,
        "routing_artifacts": routing_artifacts,
    }


def _placement_routing(compilation: CompilationResult, routing_artifacts: dict[str, Any]) -> dict[str, Any]:
    logical_ir = compilation.logical_ir.to_dict() if compilation.logical_ir is not None else {}
    compiler_metadata = logical_ir.get("metadata", {}).get("compiler_metadata", {})
    topology_lowering = compilation.artifacts.get("topology_lowering") or {}
    return {
        "placements": logical_ir.get("placements", []),
        "original_layout": compiler_metadata.get("original_layout"),
        "final_layout": compiler_metadata.get("final_layout"),
        "routing_swaps": compiler_metadata.get("routing_swaps"),
        "routing_swaps_basis": compiler_metadata.get("routing_swaps_basis"),
        "routing_stage": compiler_metadata.get("routing_stage"),
        "router_inserted_swaps": topology_lowering.get("routing_swaps"),
        "routing_artifacts": routing_artifacts,
    }


def _architecture_comparison_readiness(compilation: CompilationResult) -> dict[str, Any]:
    if compilation.compiler != "pandora":
        return {"accepted": True, "reason": "non_pandora_compiler"}

    try:
        validate_pandora_comparison_ready(compilation.artifacts)
        return {"accepted": True, "reason": "pandora_topology_validated"}
    except Exception as exc:
        return {"accepted": False, "reason": str(exc)}


def _logical_depth(logical_analysis: dict[str, Any] | None) -> int | None:
    if not logical_analysis:
        return None
    dag = logical_analysis.get("dag", {})
    return dag.get("critical_path_length")


def _operations_by_kind(logical_ir: dict[str, Any] | None, *, remote: bool) -> list[dict[str, Any]]:
    if logical_ir is None:
        return []
    operations = logical_ir.get("operations", [])
    return [
        operation
        for operation in operations
        if bool(operation.get("metadata", {}).get("remote")) is remote
    ]


def _unsupported_operations(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    # Unsupported operations fail before an export is produced. A successful
    # run therefore has no silently omitted operations.
    return []


def _angle_parameters(qre_trace: dict[str, Any]) -> list[dict[str, Any]]:
    angles = []
    for operation in qre_trace.get("mapped_operations", []):
        if operation.get("operation") in {"P", "PHASE", "RX", "RXX", "RY", "RYY", "RZ", "RZZ"}:
            angles.append(
                {
                    "op_id": operation.get("op_id"),
                    "operation": operation.get("operation"),
                    "qre_trace_parameters": operation.get("qre_parameters", []),
                }
            )
    return angles
