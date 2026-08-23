from __future__ import annotations

from pathlib import Path

import pytest

from backend.hardware.architecture_presets import resolve_architecture_config
from backend.hardware.physical_layer import PhysicalLayerError
from backend.hardware.physical_layer import check_algorithm_fits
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


class TestSquareGridPreset:
    @pytest.fixture()
    def physical_layer(self):
        config = resolve_architecture_config("square_grid_surface_code")
        return config["architecture_metadata"]["physical_layer"]

    def test_declares_paper_backed_physical_layer(self, physical_layer):
        assert physical_layer["physical_qubit_count"] == 49
        assert physical_layer["code_distance"] == 5
        assert physical_layer["logical_qubit_count_declared"] == 1

    def test_declaration_is_internally_consistent(self, physical_layer):
        assert physical_layer["declaration_consistent"] is True
        assert (
            physical_layer["logical_qubit_count_derived"]
            == physical_layer["logical_qubit_count_declared"]
        )

    def test_surfaces_the_logical_capacity_mismatch(self, physical_layer):
        """The topology still exposes 49 logical nodes; that must be stated, not hidden."""
        mismatch = physical_layer["logical_capacity_mismatch"]
        assert mismatch["logical_nodes_exposed_by_topology"] == 49
        assert mismatch["logical_qubits_hosted_by_physical_layer"] == 1
        assert mismatch["overstatement_factor"] == 49.0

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
