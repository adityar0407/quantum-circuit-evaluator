from __future__ import annotations

import unittest

from backend.api.routes.targets import preview as preview_target_response
from backend.api.schemas import TargetPreviewRequest
from backend.hardware.architecture_presets import get_architecture_preset
from backend.hardware.architecture_presets import list_architecture_presets
from backend.hardware.architecture_presets import resolve_architecture_config
from backend.services.target_service import build_target
from backend.services.target_service import preview_target
from backend.services.target_service import TargetBuildError


class TestArchitecturePresets(unittest.TestCase):
    def test_supported_square_grid_surface_code_builds_target(self) -> None:
        config = resolve_architecture_config("square_grid_surface_code")
        target = build_target(config)

        self.assertEqual(target.type, "tiled_k_nearest")
        self.assertEqual(target.total_qubits, 49)
        self.assertEqual(
            config["topology_metadata"]["node_semantics"],
            "logical_surface_code_patch",
        )
        self.assertEqual(
            config["architecture_metadata"]["physical_layer"]["physical_qubit_count"],
            2401,
        )

    def test_square_grid_preview_labels_compiler_nodes_and_physical_qubits(self) -> None:
        request = TargetPreviewRequest(config={"architecture_preset": "square_grid_surface_code"})
        preview = preview_target_response(request).model_dump(mode="json")

        self.assertEqual(preview["total_qubits"], 49)
        self.assertEqual(preview["compiler_node_semantics"], "logical_surface_code_patch")
        self.assertEqual(preview["compiler_node_count"], 49)
        self.assertEqual(preview["physical_qubit_count"], 2401)
        self.assertEqual(preview["topology_layers"]["compiler"]["node_count"], 49)
        self.assertEqual(preview["topology_layers"]["physical"]["physical_qubit_count"], 2401)

    def test_heavy_hex_preset_builds_existing_heavy_hex_target(self) -> None:
        config = resolve_architecture_config("heavy_hex")
        target = build_target(config)

        self.assertEqual(target.type, "heavy_hex")
        self.assertGreater(target.total_qubits, 0)

    def test_switching_square_grid_to_heavy_square_discards_the_patch_model(self) -> None:
        preview = preview_target({
            "architecture_preset": "square_grid_surface_code",
            "topology": {"type": "heavy_square", "d": 3},
        })
        self.assertEqual(preview["compiler_node_count"], 21)
        self.assertEqual(preview["compiler_node_semantics"], "logical_qubit")
        self.assertIsNone(preview["physical_qubit_count"])
        self.assertNotIn("physical", preview["topology_layers"])

    def test_custom_logical_graph_can_have_idle_nodes_and_a_separate_device(self) -> None:
        config = {
            "architecture_preset": "square_grid_surface_code",
            "topology": {"type": "custom_coupling_map", "num_qubits": 3, "coupling_map": [[0, 1], [1, 0]]},
            "physical_device": {"qubit_count": 25, "coupling_map": [[0, 24]], "source": "Example device"},
        }
        preview = preview_target_response(TargetPreviewRequest(config=config)).model_dump(mode="json")
        self.assertEqual(preview["compiler_node_count"], 3)
        self.assertEqual(preview["total_edges"], 2)
        self.assertIsNone(preview["physical_qubit_count"])
        self.assertEqual(preview["topology_layers"]["physical_device"]["qubit_count"], 25)

        config["physical_device"]["coupling_map"] = [[0, 25]]
        with self.assertRaisesRegex(TargetBuildError, "physical coupling edge"):
            preview_target(config)

    def test_graph_only_presets_report_unmodeled_physical_counts(self) -> None:
        for preset in list_architecture_presets():
            if preset["support_status"] == "unsupported" or "physical_layer" in preset:
                continue
            with self.subTest(preset=preset["id"]):
                request = TargetPreviewRequest(config={"architecture_preset": preset["id"]})
                preview = preview_target_response(request).model_dump(mode="json")

                self.assertEqual(preview["compiler_node_count"], len(preview["nodes"]))
                self.assertGreater(preview["compiler_node_count"], 0)
                self.assertIsNone(preview["physical_qubit_count"])

    def test_modular_superconducting_uses_multiple_blocks(self) -> None:
        payload = preview_target({"architecture_preset": "modular_superconducting"})

        self.assertEqual(payload["topology_type"], "tiled_k_nearest")
        blocks = {node["block"] for node in payload["nodes"]}
        self.assertGreater(len(blocks), 1)

    def test_tiled_preview_makes_dimension_multiplication_explicit(self) -> None:
        payload = preview_target(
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
                "profile": {
                    "sq_gates": {"HGate": {}, "RZGate": {}},
                    "two_q_gates": {"CXGate": {}},
                    "inter_device_gates": {},
                },
            }
        )

        self.assertEqual(payload["total_qubits"], 25)
        self.assertEqual(payload["qubits_per_block"], 25)
        self.assertIn("= 25 qubits", payload["qubit_count_formula"])
        self.assertEqual(payload["k_intra"], 5)
        self.assertIn("Manhattan distance", payload["k_intra_semantics"])

    def test_neutral_atom_reconfigurable_is_marked_approximate(self) -> None:
        preset = get_architecture_preset("neutral_atom_reconfigurable")

        self.assertEqual(preset["support_status"], "approximate")
        self.assertTrue(any("movement" in limitation.lower() for limitation in preset["limitations"]))

    def test_photonic_fusion_is_documented_unsupported(self) -> None:
        preset = get_architecture_preset("photonic_fusion_future")

        self.assertEqual(preset["support_status"], "unsupported")
        self.assertEqual(preset["implemented_as"], "unsupported")

    def test_presets_list_contains_references(self) -> None:
        presets = list_architecture_presets()

        for preset in presets:
            self.assertIn("references", preset)
            self.assertGreater(len(preset["references"]), 0)
            self.assertIn("limitations", preset)


if __name__ == "__main__":
    unittest.main()
