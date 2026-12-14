from __future__ import annotations

import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from qiskit import QuantumCircuit

from backend.IR.logical_ir import build_logical_ir
from backend.models.estimation_profiles import PhysicalHardwareProfile
from backend.services.compilers import get_compiler_backend
from backend.services.compilers.base import CompilationResult
from backend.services.estimation_context import build_estimation_context
from backend.services.resource_estimators import get_resource_estimator
from backend.services.resource_estimators.base import ResourceEstimatorError
from backend.services.resource_estimators.base import ResourceEstimatorUnavailable
from backend.services.resource_estimators.microsoft_qre import MicrosoftQreEstimator
from backend.services.resource_estimators.physical_qdk_adapter import physical_profile_to_qdk_model
from backend.services.resource_estimators.qre_trace_adapter import logical_ir_to_qdk_trace
from backend.services.resource_estimators.qre_trace_adapter import _rotation_parameter
from backend.services.target_service import build_target
from backend.services.transpilation_service import TranspilationError
from backend.services.transpilation_service import _select_resource_estimator
from backend.services.transpilation_service import compile_qasm


FIXTURES = Path(__file__).with_name("fixtures")
QFT5_QASM = (FIXTURES / "qft5_h_rz_cx.qasm").read_text()

CLIFFORD_QASM = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
h q[0];
cx q[0],q[1];
"""


def complete_target(qubit_count: int) -> dict:
    return {
        "topology": {
            "type": "custom_coupling_map",
            "coupling_map": [[source, target] for source in range(qubit_count) for target in range(qubit_count) if source != target],
        },
        "profile": {
            "sq_gates": {"HGate": {}, "RZGate": {}, "TGate": {}, "XGate": {}},
            "two_q_gates": {"CXGate": {}},
            "inter_device_gates": {},
        },
    }


CUSTOM_QRE_PROFILES = {
    "physical_hardware": {
        "physical_profile_mode": "custom",
        "qdk_hardware_model": "gate_based",
        "physical_modality": "gate_based",
        "one_qubit_gate_error_rate": 1e-3,
        "two_qubit_gate_error_rate": 1e-3,
        "measurement_error_rate": 1e-3,
        "one_qubit_gate_time": 50e-9,
        "two_qubit_gate_time": 50e-9,
        "measurement_time": 100e-9,
    },
    "qec": {
        "qec_scheme": "surface_code",
        "qec_model_name": "surface_code",
        "qec_model_source": "azure_builtin",
        "error_budget": 1e-3,
    },
}


class TestMicrosoftQreEstimator(unittest.TestCase):
    def test_microsoft_qre_is_the_only_registered_estimator(self) -> None:
        self.assertEqual(_select_resource_estimator("auto"), "microsoft_qre")
        self.assertEqual(_select_resource_estimator(""), "microsoft_qre")
        self.assertEqual(get_resource_estimator("microsoft_qre").key, "microsoft_qre")
        for retired in ("native_qre", "qiskit_compatibility"):
            with self.subTest(retired=retired):
                with self.assertRaisesRegex(ResourceEstimatorError, "Unsupported resource estimator"):
                    get_resource_estimator(retired)

    def test_success_reports_real_qdk_execution_and_no_rqops(self) -> None:
        result = compile_qasm(CLIFFORD_QASM, complete_target(2), compiler_backend="qiskit_ftarget")
        metrics = result["metrics"]

        self.assertEqual(result["resource_estimator"], "microsoft_qre")
        self.assertEqual(metrics["qre_mode"], "microsoft_qre")
        self.assertEqual(metrics["qre_execution"]["status"], "succeeded")
        self.assertFalse(metrics["qre_execution"]["fallback_used"])
        self.assertEqual(metrics["qre_execution"]["api"], "qdk.qre.Trace.estimate")
        self.assertEqual(metrics["rqops_status"], "unavailable_from_qdk.qre")
        self.assertIsNone(metrics["rqops"])
        self.assertGreater(metrics["physical_qubits"], 0)
        export = result["artifacts"]["reproducible_run_export"]
        self.assertEqual(export["schema_version"], "reproducible_run_export.v2")
        self.assertEqual(export["input"]["selected_resource_estimator"], "microsoft_qre")
        self.assertEqual(export["qre_execution"]["api"], "qdk.qre.Trace.estimate")
        self.assertFalse(export["qre_execution"]["fallback_used"])
        self.assertIn("PSSPC", export["reproduction"]["pipeline"])
        self.assertNotIn("native_qre", json.dumps(export))

    def test_missing_qdk_fails_closed(self) -> None:
        with patch(
            "backend.services.resource_estimators.microsoft_qre._load_qdk_runtime",
            side_effect=ResourceEstimatorUnavailable("QDK missing; no fallback permitted."),
        ):
            with self.assertRaisesRegex(TranspilationError, "no fallback permitted"):
                compile_qasm(CLIFFORD_QASM, complete_target(2), compiler_backend="qiskit_ftarget")

    def test_rotation_angles_use_a_non_executing_numeric_parser(self) -> None:
        self.assertAlmostEqual(_rotation_parameter(["pi / 4"], "rz", "op-1"), 3.141592653589793 / 4)
        with self.assertRaisesRegex(ResourceEstimatorError, "invalid angle"):
            _rotation_parameter(["__import__('os').system('echo unsafe')"], "rz", "op-2")
        with self.assertRaisesRegex(ResourceEstimatorError, "invalid angle"):
            _rotation_parameter(["9 ** 999999999"], "rz", "op-3")

    def test_hardware_and_qec_model_mismatch_fails_before_qdk_execution(self) -> None:
        profiles = json.loads(json.dumps(CUSTOM_QRE_PROFILES))
        profiles["qec"]["qec_model_name"] = "surface_code_low_move"
        with self.assertRaisesRegex(TranspilationError, "does not support QEC model"):
            compile_qasm(
                CLIFFORD_QASM,
                complete_target(2),
                compiler_backend="qiskit_ftarget",
                estimation_profiles=profiles,
            )

    def test_active_qubit_compaction_preserves_mapping(self) -> None:
        circuit = QuantumCircuit(25)
        for qubit in range(5):
            circuit.h(qubit)
        target = build_target(
            {
                "topology": {
                    "type": "tiled_k_nearest",
                    "n_blocks_row": 1,
                    "n_blocks_col": 1,
                    "n": 5,
                    "m": 5,
                    "k_intra": 5,
                    "k_inter": 1,
                    "connector_local": 1,
                },
                "profile": complete_target(5)["profile"],
            }
        )
        logical_ir = build_logical_ir(circuit, target, compiler="qiskit_ftarget")
        adapter = logical_ir_to_qdk_trace(logical_ir)

        self.assertEqual(logical_ir.logical_qubit_count, 25)
        self.assertEqual(adapter.trace.compute_qubits, 5)
        self.assertEqual(adapter.summary["active_qubit_count"], 5)
        self.assertEqual(adapter.summary["removed_inactive_qubit_count"], 20)
        self.assertEqual(adapter.summary["qubit_mapping"], {str(qubit): qubit for qubit in range(5)})

    def test_qft5_uses_an_actual_five_node_complete_target(self) -> None:
        result = compile_qasm(
            QFT5_QASM,
            complete_target(5),
            compiler_backend="qiskit_ftarget",
            estimation_profiles=CUSTOM_QRE_PROFILES,
        )
        metrics = result["metrics"]

        self.assertEqual(result["compiled"]["num_qubits"], 5)
        self.assertEqual(metrics["qre_trace"]["source_qubit_count"], 5)
        self.assertEqual(metrics["qre_trace"]["active_qubit_count"], 5)
        self.assertEqual(metrics["qre_trace"]["removed_inactive_qubit_count"], 0)
        self.assertGreater(metrics["physical_qubits"], 0)
        self.assertGreater(metrics["runtime"], 0)
        self.assertGreater(len(metrics["factories"]), 0)

    def test_qft5_routing_overhead_reaches_qre_after_swap_decomposition(self) -> None:
        complete = complete_target(5)
        line = complete_target(5)
        line["topology"]["coupling_map"] = [
            [source, target]
            for node in range(4)
            for source, target in ((node, node + 1), (node + 1, node))
        ]
        line["physical_device"] = {
            "qubit_count": 25,
            "coupling_map": [[0, 24]],
            "source": "Test device",
        }

        baseline = compile_qasm(QFT5_QASM, complete, compiler_backend="qiskit_ftarget")
        routed = compile_qasm(QFT5_QASM, line, compiler_backend="qiskit_ftarget")

        baseline_cx = baseline["compiled"]["operation_counts"]["cx"]
        routed_cx = routed["compiled"]["operation_counts"]["cx"]
        self.assertGreater(routed_cx, baseline_cx)
        self.assertNotIn("swap", routed["compiled"]["operation_counts"])
        export = routed["artifacts"]["reproducible_run_export"]
        placement = export["compilation"]["placement_routing"]
        self.assertEqual(placement["routing_swaps"], 0)
        self.assertEqual(placement["routing_swaps_basis"], "net_explicit_swaps_in_optimized_output")
        self.assertGreater(placement["routing_stage"]["explicit_swap_count"], 0)
        layers = export["compilation"]["topology_layers"]
        self.assertEqual(layers["compiler"]["coupling_map"], line["topology"]["coupling_map"])
        self.assertEqual(layers["physical_device"]["coupling_map"], [[0, 24]])
        self.assertEqual(layers["physical_device"]["qubit_count"], 25)
        trace_operations = export["qre_input"]["logical_ir_to_qre_mapping"]
        self.assertEqual(
            sum(operation["qre_instructions"].count("CNOT") for operation in trace_operations),
            routed_cx,
        )
        self.assertGreater(routed["metrics"]["runtime"], baseline["metrics"]["runtime"])
        self.assertEqual(export["qre_input"]["trace_operation_summary"]["instruction_counts"]["CNOT"], routed_cx)

    def test_qft5_matches_pinned_qdk_qre_golden_result(self) -> None:
        golden = json.loads((FIXTURES / "qft5_qdk_qre_1.29.1.json").read_text())
        result = compile_qasm(
            QFT5_QASM,
            complete_target(5),
            compiler_backend="qiskit_ftarget",
            estimation_profiles=CUSTOM_QRE_PROFILES,
        )
        metrics = result["metrics"]

        self.assertEqual(metrics["qdk_version"], golden["qdk_version"])
        self.assertEqual(metrics["qre_execution"]["api"], golden["api"])
        self.assertEqual(metrics["physical_qubits"], golden["physical_qubits"])
        self.assertEqual(metrics["runtime"], golden["runtime_ns"])
        self.assertAlmostEqual(metrics["logical_error"], golden["logical_error"], places=15)
        self.assertEqual(metrics["selected_code_distance"], golden["selected_code_distance"])
        self.assertEqual(metrics["qre_trace"]["active_qubit_count"], golden["active_qubits"])
        self.assertEqual(metrics["logical_counts"]["qreComputeQubits"], golden["qre_compute_qubits"])
        self.assertEqual(len(metrics["factories"]), golden["factory_count"])
        self.assertEqual(
            metrics["physical_counts"]["breakdown"]["physicalQubitsForAlgorithm"],
            golden["physical_qubits_for_algorithm"],
        )
        self.assertEqual(
            metrics["physical_counts"]["breakdown"]["physicalQubitsForFactories"],
            golden["physical_qubits_for_factories"],
        )

    def test_qce_matches_independent_direct_qdk_invocation(self) -> None:
        profiles = json.loads(json.dumps(CUSTOM_QRE_PROFILES))
        profiles["qec"]["qec_model_source"] = "custom"
        profiles["qec"]["qec_model_parameters"] = {"distance": 13}
        target_config = complete_target(5)

        compilation = get_compiler_backend("qiskit_ftarget").compile(QFT5_QASM, target_config)
        context = build_estimation_context(compilation.target, profiles)
        logical_ir = build_logical_ir(
            compilation.compiled_circuit,
            compilation.target,
            compilation.compiler,
            artifacts=compilation.artifacts,
            original_circuit=compilation.original_circuit,
        )
        compilation = replace(compilation, estimation_context=context, logical_ir=logical_ir)
        qce = MicrosoftQreEstimator().estimate(compilation)

        from qdk.qre import LatticeSurgery, PSSPC
        from qdk.qre.models.factories import Litinski19Factory
        from qdk.qre.models.qec import SurfaceCode

        trace = logical_ir_to_qdk_trace(logical_ir).trace
        trace = LatticeSurgery().transform(PSSPC(num_ts_per_rotation=20).transform(trace))
        architecture = physical_profile_to_qdk_model(context.physical_hardware).model
        qdk_context = architecture.context()
        root = qdk_context.isa
        qec_isa = list(SurfaceCode(distance=13).provided_isa(root, qdk_context))[0]
        direct_results = []
        for factory_isa in Litinski19Factory().provided_isa(root, qdk_context):
            estimate = trace.estimate(qec_isa + factory_isa, context.qec.error_budget)
            if estimate is not None:
                direct_results.append(estimate)
        direct = min(direct_results, key=lambda estimate: (estimate.qubits, estimate.runtime, estimate.error))

        self.assertEqual(qce["physical_qubits"], direct.qubits)
        self.assertEqual(qce["runtime"], direct.runtime)
        self.assertAlmostEqual(qce["logical_error"], direct.error, places=15)
        self.assertEqual(qce["selected_code_distance"], 13)

    def test_custom_surface_code_distance_is_executed(self) -> None:
        profiles = json.loads(json.dumps(CUSTOM_QRE_PROFILES))
        profiles["qec"]["qec_model_source"] = "custom"
        profiles["qec"]["qec_model_parameters"] = {"distance": 9, "crossing_prefactor": 0.04}
        result = compile_qasm(CLIFFORD_QASM, complete_target(2), compiler_backend="qiskit_ftarget", estimation_profiles=profiles)

        self.assertEqual(result["metrics"]["selected_code_distance"], 9)
        self.assertEqual(result["metrics"]["qre_assumptions"]["qec_model"]["parameters"]["crossing_prefactor"], 0.04)

    def test_fractional_custom_distance_is_rejected_instead_of_truncated(self) -> None:
        profiles = json.loads(json.dumps(CUSTOM_QRE_PROFILES))
        profiles["qec"]["qec_model_source"] = "custom"
        profiles["qec"]["qec_model_parameters"] = {"distance": 9.5}
        with self.assertRaisesRegex(TranspilationError, "Invalid qec.qec_model_parameters.distance"):
            compile_qasm(CLIFFORD_QASM, complete_target(2), compiler_backend="qiskit_ftarget", estimation_profiles=profiles)

    def test_remote_operations_fail_instead_of_ignoring_link_costs(self) -> None:
        target = build_target(
            {
                "topology": {
                    "type": "tiled_k_nearest",
                    "n_blocks_row": 1,
                    "n_blocks_col": 2,
                    "n": 1,
                    "m": 1,
                    "k_intra": 1,
                    "k_inter": 1,
                    "connector_local": 1,
                },
                "profile": {
                    "sq_gates": {"HGate": {}, "XGate": {}},
                    "two_q_gates": {"CXGate": {}},
                    "inter_device_gates": {"CXGate": {}},
                },
            }
        )
        circuit = QuantumCircuit(2)
        circuit.cx(0, 1)
        logical_ir = build_logical_ir(circuit, target, compiler="qiskit_ftarget")
        compilation = CompilationResult(
            compiler="qiskit_ftarget",
            original_circuit=circuit,
            compiled_circuit=circuit,
            target=target,
            estimation_context=build_estimation_context(target),
            logical_ir=logical_ir,
        )

        with self.assertRaisesRegex(ResourceEstimatorError, "remote operation"):
            MicrosoftQreEstimator().estimate(compilation)

    def test_physical_adapter_returns_real_qdk_models(self) -> None:
        for model in ("gate_based", "neutral_atom"):
            with self.subTest(model=model):
                mapping = physical_profile_to_qdk_model(
                    PhysicalHardwareProfile(
                        physical_profile_mode="built_in",
                        qdk_hardware_model=model,
                        physical_modality=model,
                    )
                )
                self.assertFalse(isinstance(mapping.model, dict))
                self.assertEqual(mapping.metadata["selected_qdk_hardware_model"], model)

    def test_legacy_qiskit_baseline_is_preserved_as_reference_only(self) -> None:
        fixture = json.loads((FIXTURES / "qft5_legacy_qdk_qiskit_1.29.1.json").read_text())
        self.assertEqual(fixture["fixture_status"], "reference_only_deprecated_interface")
        self.assertEqual(fixture["physical_qubits"], 197956)
        self.assertEqual(fixture["rqops"], 4090910)


if __name__ == "__main__":
    unittest.main()
