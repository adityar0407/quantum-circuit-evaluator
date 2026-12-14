from __future__ import annotations

from copy import deepcopy
from typing import Any

from backend.hardware.physical_layer import describe_preset_physical_layer
from backend.hardware.physical_layer import physical_qubits_per_logical


def list_architecture_presets() -> list[dict[str, Any]]:
    return [deepcopy(preset) for preset in _ARCHITECTURE_PRESETS]


def get_architecture_preset(preset_id: str) -> dict[str, Any]:
    for preset in _ARCHITECTURE_PRESETS:
        if preset["id"] == preset_id:
            return deepcopy(preset)
    supported = ", ".join(sorted(preset["id"] for preset in _ARCHITECTURE_PRESETS))
    raise KeyError(f"Unknown architecture preset '{preset_id}'. Supported presets: {supported}")


def resolve_architecture_config(
    preset_id: str,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    preset = get_architecture_preset(preset_id)
    config = deepcopy(preset["target_config"])
    if overrides:
        _deep_update(config, overrides)

    layout_changed = config["topology"]["type"] != preset["target_config"]["topology"]["type"]
    if layout_changed:
        config.pop("topology_metadata", None)

    metadata = {
        "architecture_preset": preset["id"],
        "display_name": preset["display_name"],
        "category": preset["category"],
        "implemented_as": config["topology"]["type"] if layout_changed else preset["implemented_as"],
        "references": deepcopy(preset["references"]),
        "limitations": deepcopy(preset["limitations"]),
        "support_status": preset["support_status"],
    }
    if layout_changed:
        metadata["limitations"] = [
            "This layout overrides the preset's logical graph. The preset's physical patch model does not apply."
        ]

    physical_layer_config = _resolve_physical_layer_config(
        None if layout_changed else preset.get("physical_layer"),
        config["topology"],
    )
    physical_layer = describe_preset_physical_layer(physical_layer_config)
    if physical_layer is not None:
        physical_layer["logical_capacity_mismatch"] = _logical_capacity_mismatch(
            config["topology"], physical_layer
        )
        metadata["physical_layer"] = physical_layer

    topology_layers = _describe_topology_layers(
        config=config,
        preset={} if layout_changed else preset,
        physical_layer=physical_layer,
    )
    if topology_layers is not None:
        metadata["topology_layers"] = topology_layers

    config["architecture_metadata"] = metadata
    return config


def _deep_update(target: dict[str, Any], updates: dict[str, Any]) -> None:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = deepcopy(value)


def _logical_capacity_mismatch(
    topology: dict[str, Any],
    physical_layer: dict[str, Any],
) -> dict[str, Any] | None:
    """Compare logical nodes the topology exposes against what the device can host."""

    exposed = _topology_node_count(topology)
    if exposed is None:
        return None

    hosted = physical_layer["logical_qubit_count_declared"]
    if exposed == hosted:
        return None

    return {
        "logical_nodes_exposed_by_topology": exposed,
        "logical_qubits_hosted_by_physical_layer": hosted,
        "overstatement_factor": round(exposed / hosted, 2) if hosted else None,
        "explanation": (
            "The topology routes the algorithm across more logical qubits than the declared "
            "physical device can encode. Resolving this requires routing on the logical patch "
            "layout rather than the physical lattice."
        ),
    }


def _resolve_physical_layer_config(
    physical_layer: dict[str, Any] | None,
    compiler_topology: dict[str, Any],
) -> dict[str, Any] | None:
    if not physical_layer:
        return None

    resolved = deepcopy(physical_layer)
    if resolved.get("capacity_mode") != "one_patch_per_compiler_node":
        return resolved

    logical_qubit_count = _topology_node_count(compiler_topology)
    if logical_qubit_count is None:
        raise ValueError(
            "Physical-layer capacity_mode=one_patch_per_compiler_node requires a countable compiler topology."
        )

    distance = int(resolved["code_distance"])
    code = str(resolved.get("qec_code", "surface_code"))
    per_logical = physical_qubits_per_logical(distance, code)
    physical_qubit_count = logical_qubit_count * per_logical
    resolved["logical_qubit_count"] = logical_qubit_count
    resolved["physical_qubit_count"] = physical_qubit_count
    provenance = resolved.setdefault("provenance", {})
    provenance["logical_qubit_count"] = {
        "origin": "derived",
        "note": (
            f"Compiler topology exposes {logical_qubit_count} logical surface-code patch nodes."
        ),
    }
    provenance["physical_qubit_count"] = {
        "origin": "derived",
        "source": resolved["reference_patch"]["source"],
        "note": (
            f"{logical_qubit_count} logical patches x {per_logical} physical qubits per "
            f"distance-{distance} patch = {physical_qubit_count}. This is a data-patch floor, "
            "not a complete fault-tolerant machine total."
        ),
    }
    return resolved


def _describe_topology_layers(
    *,
    config: dict[str, Any],
    preset: dict[str, Any],
    physical_layer: dict[str, Any] | None,
) -> dict[str, Any] | None:
    topology_metadata = config.get("topology_metadata")
    physical_topology = preset.get("physical_topology")
    if not isinstance(topology_metadata, dict) and not isinstance(physical_topology, dict):
        return None

    compiler_node_count = _topology_node_count(config["topology"])
    layers: dict[str, Any] = {
        "compiler": {
            "role": "placement_and_routing",
            "node_semantics": (
                topology_metadata.get("node_semantics", "logical_qubit")
                if isinstance(topology_metadata, dict)
                else "logical_qubit"
            ),
            "node_count": compiler_node_count,
            "topology": deepcopy(config["topology"]),
            "explanation": (
                topology_metadata.get("explanation")
                if isinstance(topology_metadata, dict)
                else "Compiler-facing logical connectivity graph."
            ),
        }
    }

    if isinstance(physical_topology, dict):
        physical = deepcopy(physical_topology)
        physical["role"] = "error_correction_hardware"
        if physical_layer is not None:
            logical_count = int(physical_layer["logical_qubit_count_derived"])
            physical_count = int(physical_layer["physical_qubit_count"])
            reference_patch = physical.get("reference_patch", {})
            data_per_patch = int(reference_patch.get("data_qubits", 0))
            syndrome_per_patch = int(reference_patch.get("syndrome_qubits", 0))
            physical.update(
                {
                    "logical_patch_count": logical_count,
                    "physical_qubit_count": physical_count,
                    "data_qubit_count": logical_count * data_per_patch,
                    "syndrome_qubit_count": logical_count * syndrome_per_patch,
                }
            )
        layers["physical"] = physical
    return layers


def _topology_node_count(topology: dict[str, Any]) -> int | None:
    if topology.get("type") == "tiled_k_nearest":
        return (
            int(topology["n_blocks_row"])
            * int(topology["n_blocks_col"])
            * int(topology["n"])
            * int(topology["m"])
        )
    if topology.get("type") == "custom_coupling_map":
        edges = topology.get("coupling_map", [])
        nodes = {int(node) for edge in edges for node in edge}
        return max(nodes) + 1 if nodes else 0
    return None


_LOGICAL_SURFACE_PROFILE = {
    "sq_gates": {
        "HGate": {"logical_weight": 1, "logical_preference": 1},
        "TGate": {"logical_weight": 2, "logical_preference": 1.2},
        "XGate": {"logical_weight": 1, "logical_preference": 1},
        "RZGate": {"logical_weight": 0.5, "logical_preference": 0.8},
    },
    "two_q_gates": {
        "CXGate": {"logical_weight": 3, "routing_preference": 2},
        "SwapGate": {"logical_weight": 4, "routing_preference": 2.5},
    },
    "inter_device_gates": {},
}

_SUPERCONDUCTING_PROFILE = {
    "sq_gates": {
        "HGate": {"logical_weight": 1, "logical_preference": 1},
        "XGate": {"logical_weight": 1, "logical_preference": 1},
        "RZGate": {"logical_weight": 0.5, "logical_preference": 0.8},
    },
    "two_q_gates": {
        "CXGate": {"logical_weight": 3, "routing_preference": 2},
        "SwapGate": {"logical_weight": 4, "routing_preference": 2.5},
    },
    "inter_device_gates": {},
}

_NEUTRAL_ATOM_PROFILE = {
    "sq_gates": {
        "RXGate": {"logical_weight": 1, "logical_preference": 1},
        "RYGate": {"logical_weight": 1, "logical_preference": 1},
        "RZGate": {"logical_weight": 0.5, "logical_preference": 0.8},
    },
    "two_q_gates": {
        "CZGate": {"logical_weight": 3, "routing_preference": 2},
        "SwapGate": {"logical_weight": 4, "routing_preference": 2.5},
    },
    "inter_device_gates": {},
}

_TRAPPED_ION_PROFILE = {
    "sq_gates": {
        "RXGate": {"logical_weight": 1, "logical_preference": 1},
        "RYGate": {"logical_weight": 1, "logical_preference": 1},
        "RZGate": {"logical_weight": 0.5, "logical_preference": 0.8},
    },
    "two_q_gates": {
        "CXGate": {"logical_weight": 3, "routing_preference": 2},
        "SwapGate": {"logical_weight": 4, "routing_preference": 2.5},
    },
    "inter_device_gates": {
        "SwapGate": {"logical_weight": 5, "routing_preference": 3},
    },
}


_ARCHITECTURE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "square_grid_surface_code",
        "display_name": "Square Grid Surface Code",
        "category": "superconducting_surface_code",
        "implemented_as": "tiled_k_nearest",
        "support_status": "supported",
        "references": [
            "research/papers/square_grid_surface_code/quantum_error_correction_below_surface_code_threshold_2408.13687.pdf",
            "research/papers/square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf",
        ],
        "limitations": [
            "The compiler graph is a scalable 7 x 7 array of logical surface-code patches, not the paper's 7 x 7 physical-qubit lattice.",
            "Captures connectivity and logical gate assumptions, not calibration-cycle timing or decoder latency.",
            "Each logical node is assigned the paper-backed distance-5 footprint of 49 physical qubits. The resulting 2,401-qubit value is a derived data-patch floor; routing ancillas, lattice-surgery workspace, factories, controls, decoders, and spares are not included in that floor.",
        ],
        "physical_layer": {
            "qec_code": "surface_code",
            "code_distance": 5,
            "capacity_mode": "one_patch_per_compiler_node",
            "reference_patch": {
                "physical_qubits": 49,
                "data_qubits": 25,
                "syndrome_qubits": 24,
                "source": "research/papers/square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf",
            },
            "provenance": {
                "physical_qubits_per_logical": {
                    "origin": "from_paper",
                    "source": "research/papers/square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf",
                    "quote": "the 49 qubits used in distance-5",
                    "note": "One measured patch contains 25 data and 24 measure qubits on a 72-transmon Sycamore device.",
                },
                "code_distance": {
                    "origin": "from_paper",
                    "source": "research/papers/square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf",
                    "quote": "distance-5 surface code logical qubit",
                },
            },
        },
        "physical_topology": {
            "type": "rotated_surface_code_patch_array",
            "node_semantics": "physical_qubit",
            "patch_adjacency": "nearest_neighbor_square_lattice",
            "reference_patch": {
                "rows": 7,
                "columns": 7,
                "data_qubits": 25,
                "syndrome_qubits": 24,
                "physical_qubits": 49,
                "code_distance": 5,
                "source": "research/papers/square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf",
            },
            "explanation": (
                "Each compiler node denotes one encoded surface-code patch. The physical layer "
                "expands every node to the paper-backed 25-data + 24-syndrome-qubit footprint."
            ),
        },
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 1,
                "n_blocks_col": 1,
                "n": 7,
                "m": 7,
                "k_intra": 1,
                "k_inter": 1,
                "connector_local": 1,
            },
            "topology_metadata": {
                "layer": "logical_patch",
                "node_semantics": "logical_surface_code_patch",
                "count_label": "Logical patches",
                "explanation": (
                    "This 7 x 7 nearest-neighbor graph is the compiler-facing adjacency of "
                    "encoded logical patches. It is not the 49-physical-qubit lattice from the paper."
                ),
            },
            "profile": deepcopy(_LOGICAL_SURFACE_PROFILE),
        },
    },
    {
        "id": "heavy_hex",
        "display_name": "Heavy Hex",
        "category": "sparse_superconducting",
        "implemented_as": "heavy_hex",
        "support_status": "supported",
        "references": [
            "research/papers/heavy_hex_sparse_superconducting/creating_entangled_logical_qubits_heavy_hex_2404.15989.pdf",
            "research/papers/heavy_hex_sparse_superconducting/linear_depth_qft_ibm_heavy_hex_2402.09705.pdf",
        ],
        "limitations": [
            "Uses the existing heavy_hex topology generator.",
            "Models heavy-hex as a sparse coupling graph rather than a pulse-scheduled device family.",
        ],
        "target_config": {
            "topology": {
                "type": "heavy_hex",
                "d": 3,
                "n_blocks_row": 1,
                "n_blocks_col": 1,
                "k_inter": 1,
            },
            "profile": deepcopy(_SUPERCONDUCTING_PROFILE),
        },
    },
    {
        "id": "superconducting_topology_suite",
        "display_name": "Superconducting Topology Suite",
        "category": "comparison_suite",
        "implemented_as": "tiled_k_nearest",
        "support_status": "supported",
        "references": [
            "research/papers/superconducting_topology_comparison/comparison_of_superconducting_nisq_architectures_2409.02063.pdf",
        ],
        "limitations": [
            "Represents a generic square-like superconducting baseline for architecture comparison.",
            "The paper compares multiple hardware graphs; this preset supplies one baseline buildable topology rather than the entire suite.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 1,
                "n_blocks_col": 1,
                "n": 5,
                "m": 5,
                "k_intra": 1,
                "k_inter": 1,
                "connector_local": 1,
            },
            "profile": deepcopy(_SUPERCONDUCTING_PROFILE),
        },
    },
    {
        "id": "modular_superconducting",
        "display_name": "Modular Superconducting",
        "category": "modular_superconducting",
        "implemented_as": "tiled_k_nearest",
        "support_status": "supported",
        "references": [
            "research/papers/modular_superconducting/codesigned_superconducting_architecture_lattice_surgery_2312.01246.pdf",
            "research/papers/modular_superconducting/modular_superconducting_qubit_architecture_multichip_tunable_coupler_2308.09240.pdf",
        ],
        "limitations": [
            "Approximates multi-chip modular superconducting systems as a tiled block network with explicit inter-block links.",
            "Does not yet encode coupler-specific bandwidth or control-routing contention.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 2,
                "n_blocks_col": 2,
                "n": 5,
                "m": 5,
                "k_intra": 1,
                "k_inter": 1,
                "connector_local": 2,
            },
            "profile": deepcopy(_SUPERCONDUCTING_PROFILE),
        },
    },
    {
        "id": "modular_distributed_surface_code",
        "display_name": "Modular Distributed Surface Code",
        "category": "distributed_surface_code",
        "implemented_as": "tiled_k_nearest",
        "support_status": "supported",
        "references": [
            "research/papers/modular_distributed_surface_code/modular_architectures_and_entanglement_schemes_2408.02837.pdf",
            "research/papers/modular_distributed_surface_code/large_scale_modular_quantum_computer_architecture_1208.0391.pdf",
        ],
        "limitations": [
            "Uses tiled modules plus explicit inter-device swap links as a distributed surface-code approximation.",
            "Entanglement generation rates and heralded-photonic link failure are not yet modeled in the connectivity layer.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 2,
                "n_blocks_col": 3,
                "n": 3,
                "m": 3,
                "k_intra": 1,
                "k_inter": 1,
                "connector_local": 1,
            },
            "profile": {
                "sq_gates": deepcopy(_LOGICAL_SURFACE_PROFILE["sq_gates"]),
                "two_q_gates": deepcopy(_LOGICAL_SURFACE_PROFILE["two_q_gates"]),
                "inter_device_gates": {
                    "SwapGate": {"logical_weight": 6, "routing_preference": 3.5},
                },
            },
        },
    },
    {
        "id": "neutral_atom_reconfigurable",
        "display_name": "Neutral Atom Reconfigurable",
        "category": "neutral_atom",
        "implemented_as": "tiled_k_nearest",
        "support_status": "approximate",
        "references": [
            "research/papers/neutral_atom_reconfigurable/atomique_quantum_compiler_reconfigurable_neutral_atom_arrays_2311.15123.pdf",
            "research/papers/neutral_atom_reconfigurable/compiling_quantum_circuits_dynamic_field_programmable_neutral_atoms_2306.03487.pdf",
            "research/papers/neutral_atom_reconfigurable/logical_quantum_processor_reconfigurable_atom_arrays_2312.03982.pdf",
        ],
        "limitations": [
            "Approximates reconfigurable neutral-atom arrays as a dense 2D tiled graph with CZ-native interactions.",
            "Atom movement, transport, zoning, and dynamic reconfiguration are not yet first-class topology operations.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 1,
                "n_blocks_col": 1,
                "n": 8,
                "m": 8,
                "k_intra": 2,
                "k_inter": 1,
                "connector_local": 1,
            },
            "profile": deepcopy(_NEUTRAL_ATOM_PROFILE),
        },
    },
    {
        "id": "trapped_ion_qccd",
        "display_name": "Trapped-Ion QCCD",
        "category": "trapped_ion",
        "implemented_as": "tiled_k_nearest",
        "support_status": "approximate",
        "references": [
            "research/papers/trapped_ion_qccd/backend_compiler_phases_trapped_ion_2206.00544.pdf",
            "research/papers/trapped_ion_qccd/scaling_and_assigning_resources_ion_trap_qccd_2408.00225.pdf",
            "research/papers/trapped_ion_qccd/orchestrating_multi_zone_shuttling_2505.07928.pdf",
        ],
        "limitations": [
            "Approximates QCCD as a small-module tiled network with explicit inter-module swap movement.",
            "Zone occupancy, junction shuttling, and trap-capacity scheduling are not yet explicit topology resources.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 1,
                "n_blocks_col": 4,
                "n": 4,
                "m": 1,
                "k_intra": 4,
                "k_inter": 1,
                "connector_local": 1,
            },
            "profile": deepcopy(_TRAPPED_ION_PROFILE),
        },
    },
    {
        "id": "cavity_mediated_any_to_any",
        "display_name": "Cavity-Mediated Any-to-Any",
        "category": "any_to_any",
        "implemented_as": "tiled_k_nearest",
        "support_status": "approximate",
        "references": [
            "research/papers/cavity_mediated_any_to_any/any_to_any_connected_cavity_mediated_architecture_2109.11551.pdf",
        ],
        "limitations": [
            "Approximates cavity-mediated entanglement as fully connected intra-module connectivity.",
            "Teleportation latency, heralding, and photonic resource contention are not yet modeled.",
        ],
        "target_config": {
            "topology": {
                "type": "tiled_k_nearest",
                "n_blocks_row": 1,
                "n_blocks_col": 1,
                "n": 1,
                "m": 24,
                "k_intra": 24,
                "k_inter": 1,
                "connector_local": 1,
            },
            "profile": deepcopy(_TRAPPED_ION_PROFILE),
        },
    },
    {
        "id": "photonic_fusion_future",
        "display_name": "Photonic Fusion Future Placeholder",
        "category": "future_unsupported",
        "implemented_as": "unsupported",
        "support_status": "unsupported",
        "references": [
            "research/papers/photonic_fusion_future/tailoring_fusion_based_photonic_qc_2410.06784.pdf",
            "research/papers/photonic_fusion_future/end_to_end_switchless_photonic_architecture_2412.12680.pdf",
            "research/papers/photonic_fusion_future/photonic_fusion_resource_states_quantum_emitter_2312.09070.pdf",
        ],
        "limitations": [
            "Fusion-based photonic computation does not fit the current qubit-coupling-map compiler model.",
            "Stored as a documented future architecture only.",
        ],
        "target_config": {
            "topology": {
                "type": "custom_coupling_map",
                "coupling_map": [],
            },
            "profile": deepcopy(_LOGICAL_SURFACE_PROFILE),
        },
    },
]
