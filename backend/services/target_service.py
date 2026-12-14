from __future__ import annotations

from typing import Any

from backend.hardware.architecture_presets import resolve_architecture_config
from backend.services.compilers.pandora_topology import build_pandora_topology_payload
from backend.target_creation.target import FTarget


class TargetBuildError(ValueError):
    """Raised when a target config cannot create a valid FTarget."""


def build_target(config: dict[str, Any]) -> FTarget:
    try:
        resolved = resolve_target_config(config)
        return FTarget(resolved)
    except Exception as exc:
        raise TargetBuildError(f"Invalid target configuration: {exc}") from exc


def resolve_target_config(config: dict[str, Any]) -> dict[str, Any]:
    """Resolve the compiler target and attach any physical device reference."""
    resolved = config
    if "architecture_preset" in config:
        overrides = {
            key: value
            for key, value in config.items()
            if key not in {"architecture_preset", "architecture_metadata"}
        }
        resolved = resolve_architecture_config(str(config["architecture_preset"]), overrides or None)

    if "physical_device" not in resolved:
        return resolved
    device = _validate_physical_device(resolved["physical_device"])
    metadata = resolved.get("architecture_metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}
    layers = metadata.get("topology_layers", {})
    if not isinstance(layers, dict):
        layers = {}
    return {
        **resolved,
        "architecture_metadata": {
            **metadata,
            "topology_layers": {**layers, "physical_device": device},
        },
    }


def _validate_physical_device(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("physical_device must be an object.")
    count = raw.get("qubit_count")
    if type(count) is not int or count < 1:
        raise ValueError("physical_device.qubit_count must be a positive integer.")
    edges = raw.get("coupling_map")
    if not isinstance(edges, list):
        raise ValueError("physical_device.coupling_map must be a list of directed edges.")
    for edge in edges:
        if (
            not isinstance(edge, list)
            or len(edge) != 2
            or any(type(node) is not int or not 0 <= node < count for node in edge)
            or edge[0] == edge[1]
        ):
            raise ValueError(
                "Each physical coupling edge must connect two different integer qubit "
                "indices within physical_device.qubit_count."
            )
    source = raw.get("source")
    if source is not None and (not isinstance(source, str) or not source.strip()):
        raise ValueError("physical_device.source must be a nonempty string when supplied.")
    return {
        "role": "physical_device_reference",
        "node_semantics": "physical_qubit",
        "qubit_count": count,
        "coupling_map": edges,
        "source": source,
    }


def _node_positions(target: FTarget) -> dict[int, tuple[float, float]]:
    if target.type in {"heavy_hex", "heavy_square"} and hasattr(target, "pos"):
        return {
            int(node): (float(pos[0]), float(pos[1]))
            for node, pos in target.pos.items()
        }

    if target.type == "tiled_k_nearest":
        positions = {}
        for qubit_id in range(target.total_qubits):
            block_id = qubit_id // target.n_block
            block_row = block_id // target.n_blocks_col
            block_col = block_id % target.n_blocks_col
            local_id = qubit_id % target.n_block
            row = local_id // target.m
            col = local_id % target.m
            positions[qubit_id] = (
                float((block_col * (target.m + 3)) + col),
                float(-((block_row * (target.n + 3)) + row)),
            )
        return positions

    return {}


def preview_target(config: dict[str, Any]) -> dict:
    target = build_target(config)
    topology = export_target_topology(target)

    return {
        "topology_type": topology["topology_type"],
        "total_qubits": topology["total_qubits"],
        "total_edges": topology["total_edges"],
        "n_block": topology["n_block"],
        "n_blocks_row": topology["n_blocks_row"],
        "n_blocks_col": topology["n_blocks_col"],
        "qubits_per_block": topology["qubits_per_block"],
        "qubit_count_formula": topology["qubit_count_formula"],
        "k_intra": topology["k_intra"],
        "k_intra_semantics": topology["k_intra_semantics"],
        "compiler_node_semantics": topology["compiler_node_semantics"],
        "compiler_node_count": topology["compiler_node_count"],
        "physical_qubit_count": topology["physical_qubit_count"],
        "topology_layers": topology["topology_layers"],
        "architecture_limitations": topology["architecture_limitations"],
        "operation_names": topology["operation_names"],
        "nodes": topology["nodes"],
        "edges": topology["edges"],
    }


def export_target_topology(target: FTarget) -> dict[str, Any]:
    positions = _node_positions(target)
    payload = build_pandora_topology_payload(target)
    is_tiled = target.type == "tiled_k_nearest"
    block_rows = int(getattr(target, "n_blocks_row", 1))
    block_columns = int(getattr(target, "n_blocks_col", 1))
    qubits_per_block = int(target.n_block)
    architecture_metadata = target.config.get("architecture_metadata", {})
    if not isinstance(architecture_metadata, dict):
        architecture_metadata = {}
    topology_layers = architecture_metadata.get("topology_layers", {})
    if not isinstance(topology_layers, dict):
        topology_layers = {}
    compiler_layer = topology_layers.get("compiler", {})
    if not isinstance(compiler_layer, dict):
        compiler_layer = {}
    physical_layer = architecture_metadata.get("physical_layer", {})
    if not isinstance(physical_layer, dict):
        physical_layer = {}
    compiler_node_semantics = compiler_layer.get("node_semantics", "logical_qubit")
    compiler_node_count = int(target.total_qubits)
    topology_layers = {
        **topology_layers,
        "compiler": {
            **compiler_layer,
            "role": "placement_and_routing",
            "node_semantics": compiler_node_semantics,
            "node_count": compiler_node_count,
            "topology_type": payload["topology_type"],
        },
    }

    return {
        "architecture_id": payload["architecture_id"],
        "topology_type": payload["topology_type"],
        "total_qubits": payload["number_of_qubits"],
        "number_of_qubits": payload["number_of_qubits"],
        "total_edges": len(payload["allowed_coupling_edges"]),
        "n_block": payload["n_block"],
        "n_blocks_row": block_rows,
        "n_blocks_col": block_columns,
        "qubits_per_block": qubits_per_block,
        "qubit_count_formula": (
            f"{block_rows} block rows × {block_columns} block columns × "
            f"{int(target.n)} qubit rows × {int(target.m)} qubit columns = {int(target.total_qubits)} qubits"
            if is_tiled
            else f"Coupling map contains {int(target.total_qubits)} qubits"
        ),
        "k_intra": int(target.k_intra) if is_tiled else None,
        "k_intra_semantics": (
            "Maximum Manhattan distance |row difference| + |column difference| inside each tile; not a neighbor count."
            if is_tiled
            else None
        ),
        "compiler_node_semantics": compiler_node_semantics,
        "compiler_node_count": compiler_node_count,
        "physical_qubit_count": physical_layer.get("physical_qubit_count"),
        "topology_layers": topology_layers,
        "operation_names": payload["native_gate_set"],
        "native_gate_set": payload["native_gate_set"],
        "allowed_coupling_edges": payload["allowed_coupling_edges"],
        "allowed_coupling_edges_undirected": payload["allowed_coupling_edges_undirected"],
        "qubit_to_node_mapping": payload["qubit_to_node_mapping"],
        "local_edges": payload["local_edges"],
        "remote_inter_node_edges": payload["remote_inter_node_edges"],
        "directed_edge_policy": payload["directed_edge_policy"],
        "architecture_limitations": payload["architecture_limitations"],
        "nodes": [
            {
                "id": qubit_id,
                "block": qubit_id // target.n_block,
                "slot_in_block": qubit_id % target.n_block,
                "node": payload["qubit_to_node_mapping"][qubit_id],
                "x": positions.get(qubit_id, (None, None))[0],
                "y": positions.get(qubit_id, (None, None))[1],
            }
            for qubit_id in range(target.total_qubits)
        ],
        "edges": [
            {
                "source": int(edge["source"]),
                "target": int(edge["target"]),
                "local": bool(target._is_local_edge(edge["source"], edge["target"])),
            }
            for edge in payload["allowed_coupling_edges"]
        ],
    }
