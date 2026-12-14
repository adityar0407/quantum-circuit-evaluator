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


def assess_physical_layer(
    physical_layer: dict[str, Any],
    logical_qubits_required: int,
    *,
    estimated_physical_qubits_required: int | None = None,
    estimated_code_distance: int | None = None,
) -> dict[str, Any]:
    """Compare a program and an optional full QRE result with a physical device.

    The logical-capacity check is deliberately separate from the QRE total. The
    former prices only data patches using the preset's declared code distance;
    the latter may also include routing space, ancillas, and magic-state
    factories. Keeping both answers prevents those two meanings of "physical
    qubits required" from being silently conflated.
    """

    declared_physical = _positive_integer(
        physical_layer.get("physical_qubit_count"),
        "physical_layer.physical_qubit_count",
    )
    distance = _code_distance(physical_layer.get("code_distance"))
    code = str(physical_layer.get("qec_code", "surface_code"))
    data_capacity = check_algorithm_fits(
        logical_qubits_required,
        declared_physical,
        distance,
        code,
    )

    estimator_comparison = None
    total_fits = None
    if estimated_physical_qubits_required is not None:
        estimated_total = _positive_integer(
            estimated_physical_qubits_required,
            "estimated_physical_qubits_required",
        )
        selected_distance = (
            None
            if estimated_code_distance is None
            else _code_distance(estimated_code_distance, "estimated_code_distance")
        )
        total_fits = estimated_total <= declared_physical
        estimator_comparison = {
            "physical_qubits_required": estimated_total,
            "physical_qubits_available": declared_physical,
            "fits_physical_budget": total_fits,
            "physical_qubit_shortfall": max(0, estimated_total - declared_physical),
            "selected_code_distance": selected_distance,
            "matches_device_code_distance": (
                None if selected_distance is None else selected_distance == distance
            ),
            "scope": (
                "Full Microsoft QRE estimate; may include algorithm patches, routing space, "
                "ancillas, and magic-state factories."
            ),
        }

    data_fits = bool(data_capacity["fits"])
    overall_fits = data_fits and (total_fits is not False)
    distance_matches = (
        None
        if estimator_comparison is None
        else estimator_comparison["matches_device_code_distance"]
    )
    if not data_fits:
        available_logical = data_capacity["logical_qubits_available"]
        logical_qubit_label = "logical qubit" if available_logical == 1 else "logical qubits"
        verdict = (
            f"Does not fit: {declared_physical} physical qubits provide capacity for "
            f"{available_logical} {logical_qubit_label} at d={distance}, "
            f"but the program requires {logical_qubits_required}."
        )
    elif total_fits is False and estimator_comparison is not None:
        verdict = (
            f"Data patches fit, but the full QRE estimate does not: "
            f"{estimator_comparison['physical_qubits_required']} physical qubits are required "
            f"and {declared_physical} are available."
        )
    elif estimator_comparison is None:
        verdict = (
            f"The program's data patches fit: {logical_qubits_required} logical qubits require "
            f"{data_capacity['physical_qubits_required']} of {declared_physical} physical qubits "
            f"at d={distance}. A full QRE total was not supplied."
        )
    else:
        verdict = (
            f"Fits: the program and full QRE estimate are within the selected device's "
            f"{declared_physical}-physical-qubit budget."
        )

    if not overall_fits:
        status = "does_not_fit"
    elif distance_matches is False:
        status = "distance_mismatch"
        verdict = (
            f"The physical-qubit counts are within the {declared_physical}-qubit budget, "
            f"but the preset is defined at d={distance} and QRE selected "
            f"d={estimator_comparison['selected_code_distance']}. A same-distance fit claim "
            "cannot be made."
        )
    else:
        status = "fits"

    count_scope = physical_layer.get("count_scope", "declared_capacity")
    if count_scope == "data_patch_floor":
        verdict = (
            f"The preset models {declared_physical} physical qubits for the data patches at "
            f"d={distance}. Complete device capacity is unspecified."
        )

    return {
        "physical_layer_version": physical_layer.get(
            "physical_layer_version", PHYSICAL_LAYER_VERSION
        ),
        "status": status,
        "device": {
            "physical_qubit_count": declared_physical,
            "count_scope": count_scope,
            "qec_code": code,
            "code_distance": distance,
            "physical_qubits_per_logical": data_capacity["physical_qubits_per_logical"],
            "logical_qubits_available": data_capacity["logical_qubits_available"],
            "physical_qubits_unused": data_capacity["physical_qubits_unused"],
        },
        "program": {
            "logical_qubits_required": logical_qubits_required,
            "fits_logical_capacity": data_fits,
            "logical_qubit_shortfall": data_capacity["logical_qubit_shortfall"],
            "data_patch_physical_qubits_required": data_capacity["physical_qubits_required"],
            "scope": "Input program width priced as rotated-surface-code data patches only.",
        },
        "estimator": estimator_comparison,
        "verdict": verdict,
        "provenance": physical_layer.get("provenance", {}),
        "limitations": [
            "The data-patch calculation uses 2d^2 - 1 physical qubits per logical qubit.",
            "It does not add routing, surgery ancillas, factories, control hardware, decoder hardware, or spare qubits.",
            "The Microsoft QRE total is reported separately because it can include several of those overheads.",
        ],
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
        "count_scope": (
            "data_patch_floor"
            if physical_layer.get("capacity_mode") == "one_patch_per_compiler_node"
            else "declared_capacity"
        ),
        "qec_code": code,
        "code_distance": distance,
        "physical_qubits_per_logical": per_logical,
        "logical_qubit_count_declared": declared_logical,
        "logical_qubit_count_derived": derived_logical,
        "declaration_consistent": derived_logical == declared_logical,
        "provenance": physical_layer.get("provenance", {}),
    }


def _positive_integer(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise PhysicalLayerError(f"{field} must be a positive integer.")
    return value


def _code_distance(value: Any, field: str = "physical_layer.code_distance") -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise PhysicalLayerError(f"{field} must be an integer.")
    if value < 3 or value % 2 == 0:
        raise PhysicalLayerError(f"{field} must be an odd integer >= 3, got {value}.")
    return value
