from __future__ import annotations

from pathlib import Path

import pytest

from backend.hardware.architecture_presets import resolve_architecture_config
from backend.hardware.physical_layer import PhysicalLayerError
from backend.hardware.physical_layer import assess_physical_layer
from backend.hardware.physical_layer import check_algorithm_fits
from backend.hardware.physical_layer import describe_preset_physical_layer
from backend.hardware.physical_layer import logical_capacity
from backend.hardware.physical_layer import physical_qubits_per_logical

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestSurfaceCodeAccounting:
    @pytest.mark.parametrize("distance,expected", [(3, 17), (5, 49), (7, 97)])
    def test_matches_rotated_surface_code_formula(self, distance, expected):
        assert physical_qubits_per_logical(distance) == expected

    def test_distance_5_reproduces_google_paper(self):
        """arXiv:2207.06431 uses 49 physical qubits for one distance-5 logical qubit."""
        capacity = logical_capacity(49, 5)
        assert capacity["logical_qubits_available"] == 1
        assert capacity["physical_qubits_unused"] == 0

    def test_distance_3_matches_observed_qdk_ratio(self):
        """A live qdk.qre run reported 153 physical qubits for 9 logical qubits."""
        assert physical_qubits_per_logical(3) == 17
        assert logical_capacity(153, 3)["logical_qubits_available"] == 9


class TestFailsClosed:
    @pytest.mark.parametrize("distance", [2, 4, 1, 0, -3])
    def test_rejects_invalid_distance(self, distance):
        with pytest.raises(PhysicalLayerError):
            physical_qubits_per_logical(distance)

    def test_rejects_unsupported_code(self):
        with pytest.raises(PhysicalLayerError):
            physical_qubits_per_logical(3, "colour_code")

    def test_rejects_non_positive_device(self):
        with pytest.raises(PhysicalLayerError):
            logical_capacity(0, 3)


class TestCapacityVerdict:
    def test_reports_shortfall_when_algorithm_does_not_fit(self):
        result = check_algorithm_fits(12, 156, 3)
        assert result["fits"] is False
        assert result["logical_qubits_available"] == 9
        assert result["logical_qubit_shortfall"] == 3
        assert result["physical_qubits_required"] == 204

    def test_reports_fit_when_device_is_large_enough(self):
        result = check_algorithm_fits(2, 156, 3)
        assert result["fits"] is True
        assert result["logical_qubit_shortfall"] == 0


class TestRunLevelAssessment:
    @pytest.fixture()
    def physical_layer(self):
        return describe_preset_physical_layer(
            {
                "physical_qubit_count": 49,
                "qec_code": "surface_code",
                "code_distance": 5,
                "logical_qubit_count": 1,
                "provenance": {},
            }
        )

    def test_separates_data_patch_capacity_from_full_qre_total(self, physical_layer):
        result = assess_physical_layer(
            physical_layer,
            logical_qubits_required=1,
            estimated_physical_qubits_required=1000,
            estimated_code_distance=5,
        )

        assert result["program"]["fits_logical_capacity"] is True
        assert result["program"]["data_patch_physical_qubits_required"] == 49
        assert result["estimator"]["fits_physical_budget"] is False
        assert result["estimator"]["physical_qubit_shortfall"] == 951
        assert result["status"] == "does_not_fit"
        assert "Data patches fit" in result["verdict"]

    def test_reports_logical_shortfall_before_estimator_overheads(self, physical_layer):
        result = assess_physical_layer(
            physical_layer,
            logical_qubits_required=2,
            estimated_physical_qubits_required=98,
            estimated_code_distance=5,
        )

        assert result["device"]["logical_qubits_available"] == 1
        assert result["program"]["logical_qubit_shortfall"] == 1
        assert result["program"]["fits_logical_capacity"] is False
        assert result["status"] == "does_not_fit"

    def test_records_when_qre_selects_a_different_distance(self, physical_layer):
        result = assess_physical_layer(
            physical_layer,
            logical_qubits_required=1,
            estimated_physical_qubits_required=17,
            estimated_code_distance=3,
        )

        assert result["estimator"]["matches_device_code_distance"] is False
        assert result["device"]["code_distance"] == 5
        assert result["estimator"]["selected_code_distance"] == 3
        assert result["status"] == "distance_mismatch"

    @pytest.mark.parametrize("invalid", [0, -1, 1.5, True])
    def test_rejects_invalid_estimator_physical_counts(self, physical_layer, invalid):
        with pytest.raises(PhysicalLayerError):
            assess_physical_layer(
                physical_layer,
                logical_qubits_required=1,
                estimated_physical_qubits_required=invalid,
            )


class TestSquareGridPreset:
    @pytest.fixture()
    def physical_layer(self):
        config = resolve_architecture_config("square_grid_surface_code")
        return config["architecture_metadata"]["physical_layer"]

    def test_declares_paper_backed_physical_layer(self, physical_layer):
        assert physical_layer["physical_qubit_count"] == 2401
        assert physical_layer["code_distance"] == 5
        assert physical_layer["physical_qubits_per_logical"] == 49
        assert physical_layer["logical_qubit_count_declared"] == 49

    def test_declaration_is_internally_consistent(self, physical_layer):
        assert physical_layer["declaration_consistent"] is True
        assert (
            physical_layer["logical_qubit_count_derived"]
            == physical_layer["logical_qubit_count_declared"]
        )

    def test_logical_topology_and_physical_capacity_now_agree(self, physical_layer):
        assert physical_layer["logical_capacity_mismatch"] is None

    def test_topology_layers_keep_logical_and_physical_nodes_separate(self):
        metadata = resolve_architecture_config("square_grid_surface_code")[
            "architecture_metadata"
        ]
        layers = metadata["topology_layers"]

        assert layers["compiler"]["node_semantics"] == "logical_surface_code_patch"
        assert layers["compiler"]["node_count"] == 49
        assert layers["physical"]["node_semantics"] == "physical_qubit"
        assert layers["physical"]["logical_patch_count"] == 49
        assert layers["physical"]["physical_qubit_count"] == 2401
        assert layers["physical"]["data_qubit_count"] == 1225
        assert layers["physical"]["syndrome_qubit_count"] == 1176

    def test_physical_capacity_scales_with_logical_topology_override(self):
        config = resolve_architecture_config(
            "square_grid_surface_code",
            overrides={"topology": {"n": 3, "m": 3}},
        )
        physical_layer = config["architecture_metadata"]["physical_layer"]

        assert physical_layer["logical_qubit_count_derived"] == 9
        assert physical_layer["physical_qubit_count"] == 441
        assert config["architecture_metadata"]["topology_layers"]["compiler"]["node_count"] == 9

    def test_every_provenance_source_resolves_to_a_real_file(self, physical_layer):
        sources = [
            entry["source"]
            for entry in physical_layer["provenance"].values()
            if "source" in entry
        ]
        assert sources, "paper-backed parameters must cite a source"
        for source in sources:
            assert (REPO_ROOT / source).exists(), f"missing cited paper: {source}"

    def test_every_provenance_entry_declares_an_origin(self, physical_layer):
        allowed = {"from_paper", "vendor_spec", "derived", "illustrative_default"}
        for name, entry in physical_layer["provenance"].items():
            assert entry["origin"] in allowed, f"{name} has unknown origin {entry['origin']}"


class TestOtherPresetsUnaffected:
    def test_presets_without_a_physical_layer_omit_the_key(self):
        config = resolve_architecture_config("heavy_hex")
        assert "physical_layer" not in config["architecture_metadata"]

    def test_existing_metadata_is_preserved(self):
        metadata = resolve_architecture_config("square_grid_surface_code")["architecture_metadata"]
        assert metadata["architecture_preset"] == "square_grid_surface_code"
        assert metadata["references"]
        assert metadata["limitations"]
