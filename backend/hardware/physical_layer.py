from __future__ import annotations

from typing import Any


PHYSICAL_LAYER_VERSION = "1"

# Rotated surface code: d^2 data qubits + (d^2 - 1) syndrome qubits.
# Cross-checked three ways:
#   d=5 -> 49, matching "the 49 qubits used in distance-5" (arXiv:2207.06431)
#   d=3 -> 17, matching a live qdk.qre run (153 physical / 9 logical)
#   d=7 -> 97, against the 101-qubit distance-7 memory of arXiv:2408.13687
_SUPPORTED_CODES = {"surface_code", "surface_code_low_move"}


class PhysicalLayerError(ValueError):
    """Raised when a physical-layer question cannot be answered honestly."""


def physical_qubits_per_logical(code_distance: int, qec_code: str = "surface_code") -> int:
    """Physical qubits consumed by one logical qubit at the given code distance."""

    if qec_code not in _SUPPORTED_CODES:
        raise PhysicalLayerError(
            f"No physical-qubit accounting for QEC code '{qec_code}'. "
            f"Supported: {', '.join(sorted(_SUPPORTED_CODES))}."
        )
    if not isinstance(code_distance, int) or isinstance(code_distance, bool):
        raise PhysicalLayerError("code_distance must be an integer.")
    if code_distance < 3 or code_distance % 2 == 0:
        raise PhysicalLayerError(
            f"code_distance must be an odd integer >= 3, got {code_distance}."
        )
    return 2 * code_distance * code_distance - 1


def logical_capacity(
    physical_qubit_count: int,
    code_distance: int,
    qec_code: str = "surface_code",
) -> dict[str, Any]:
    """How many logical qubits a physical device can host at a given code distance."""

    if not isinstance(physical_qubit_count, int) or isinstance(physical_qubit_count, bool):
        raise PhysicalLayerError("physical_qubit_count must be an integer.")
    if physical_qubit_count < 1:
        raise PhysicalLayerError("physical_qubit_count must be positive.")

    per_logical = physical_qubits_per_logical(code_distance, qec_code)
    available = physical_qubit_count // per_logical

    return {
        "physical_qubit_count": physical_qubit_count,
        "qec_code": qec_code,
        "code_distance": code_distance,
        "physical_qubits_per_logical": per_logical,
        "logical_qubits_available": available,
        "physical_qubits_unused": physical_qubit_count - available * per_logical,
        "accounting": "rotated surface code: d^2 data + (d^2 - 1) syndrome = 2d^2 - 1",
    }


def check_algorithm_fits(
    logical_qubits_required: int,
    physical_qubit_count: int,
    code_distance: int,
    qec_code: str = "surface_code",
) -> dict[str, Any]:
    """Whether a device can host the logical qubits an algorithm needs."""

    if not isinstance(logical_qubits_required, int) or isinstance(logical_qubits_required, bool):
        raise PhysicalLayerError("logical_qubits_required must be an integer.")
    if logical_qubits_required < 1:
        raise PhysicalLayerError("logical_qubits_required must be positive.")

    capacity = logical_capacity(physical_qubit_count, code_distance, qec_code)
    available = capacity["logical_qubits_available"]
    per_logical = capacity["physical_qubits_per_logical"]
    fits = logical_qubits_required <= available

    return {
        **capacity,
        "logical_qubits_required": logical_qubits_required,
        "fits": fits,
        "logical_qubit_shortfall": max(0, logical_qubits_required - available),
        "physical_qubits_required": logical_qubits_required * per_logical,
        "verdict": (
            f"{logical_qubits_required} logical qubits fit: device hosts {available} at d={code_distance}."
            if fits
            else (
                f"Does not fit: needs {logical_qubits_required} logical qubits, "
                f"device hosts {available} at d={code_distance} "
                f"({logical_qubits_required * per_logical} physical required, "
                f"{physical_qubit_count} available)."
            )
        ),
    }


def describe_preset_physical_layer(physical_layer: dict[str, Any] | None) -> dict[str, Any] | None:
    """Expand a preset's declared physical layer into a self-checking record."""

    if not physical_layer:
        return None

    declared_physical = int(physical_layer["physical_qubit_count"])
    distance = int(physical_layer["code_distance"])
    code = str(physical_layer.get("qec_code", "surface_code"))
    declared_logical = int(physical_layer["logical_qubit_count"])

    per_logical = physical_qubits_per_logical(distance, code)
    derived_logical = declared_physical // per_logical

    return {
        "physical_layer_version": PHYSICAL_LAYER_VERSION,
        "physical_qubit_count": declared_physical,
        "qec_code": code,
        "code_distance": distance,
        "physical_qubits_per_logical": per_logical,
        "logical_qubit_count_declared": declared_logical,
        "logical_qubit_count_derived": derived_logical,
        "declaration_consistent": derived_logical == declared_logical,
        "provenance": physical_layer.get("provenance", {}),
    }
