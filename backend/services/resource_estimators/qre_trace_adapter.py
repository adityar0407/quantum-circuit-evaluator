from __future__ import annotations

import ast
import math
import operator
from collections import Counter
from dataclasses import dataclass
from typing import Any

from backend.IR.models.logical_ir import LogicalIR
from backend.services.resource_estimators.base import ResourceEstimatorError
from backend.services.resource_estimators.base import ResourceEstimatorUnavailable


SUPPORTED_QRE_OPERATIONS = {
    "BARRIER",
    "CX",
    "CZ",
    "DELAY",
    "H",
    "MEASURE",
    "P",
    "PHASE",
    "RESET",
    "RX",
    "RXX",
    "RY",
    "RYY",
    "RZ",
    "RZZ",
    "S",
    "SDG",
    "SWAP",
    "SX",
    "T",
    "TDG",
    "X",
    "Y",
    "Z",
}


@dataclass(frozen=True)
class QreTraceAdapterResult:
    trace: Any
    summary: dict[str, Any]


def logical_ir_to_qdk_trace(logical_ir: LogicalIR) -> QreTraceAdapterResult:
    """Build a real ``qdk.qre.Trace`` from LogicalIR and compact idle wires.

    Compaction is deliberately local to the estimator input. The compiled
    circuit and LogicalIR remain unchanged and the complete qubit remapping is
    returned for reproducibility.
    """

    try:
        from qdk.qre import Trace
        from qdk.qre import instruction_ids
    except (ImportError, ModuleNotFoundError) as exc:
        raise ResourceEstimatorUnavailable(
            "Microsoft QRE is unavailable. Install the pinned qdk[qre] dependency; "
            "QCE will not substitute heuristic estimates."
        ) from exc

    remote_operations = [operation for operation in logical_ir.operations if operation.op_kind == "two_qubit_remote"]
    if remote_operations:
        first = remote_operations[0]
        raise ResourceEstimatorError(
            "Microsoft QRE estimation stopped because the compiled circuit contains "
            f"{len(remote_operations)} remote operation(s), beginning with {first.operation} at {first.op_id}. "
            "Remote-link resource costs are not implemented, so QCE will not report an incomplete estimate."
        )

    skipped_operations: list[dict[str, Any]] = []
    estimable_operations = []
    active_qubits: set[int] = set()
    for operation in logical_ir.operations:
        base_operation = operation.base_operation.upper()
        if base_operation in {"BARRIER", "DELAY"}:
            skipped_operations.append(
                {"op_id": operation.op_id, "operation": base_operation, "reason": "non-computational scheduling operation"}
            )
            continue
        estimable_operations.append(operation)
        active_qubits.update(operation.qargs)

    if not estimable_operations or not active_qubits:
        raise ResourceEstimatorError("Microsoft QRE requires at least one operation on an active qubit.")

    invalid_qubits = sorted(qubit for qubit in active_qubits if qubit < 0 or qubit >= logical_ir.logical_qubit_count)
    if invalid_qubits:
        raise ResourceEstimatorError(
            "LogicalIR contains qubit indices outside its declared width: " + ", ".join(str(qubit) for qubit in invalid_qubits)
        )

    ordered_active_qubits = sorted(active_qubits)
    qubit_mapping = {source: compact for compact, source in enumerate(ordered_active_qubits)}
    trace = Trace(len(ordered_active_qubits))
    mapped_operations: list[dict[str, Any]] = []

    single_qubit_ids = {
        "H": instruction_ids.H,
        "X": instruction_ids.PAULI_X,
        "Y": instruction_ids.PAULI_Y,
        "Z": instruction_ids.PAULI_Z,
        "SX": instruction_ids.SQRT_X,
        "S": instruction_ids.S,
        "SDG": instruction_ids.S_DAG,
        "T": instruction_ids.T,
        "TDG": instruction_ids.T_DAG,
    }
    rotation_ids = {
        "P": instruction_ids.RZ,
        "PHASE": instruction_ids.RZ,
        "RX": instruction_ids.RX,
        "RY": instruction_ids.RY,
        "RZ": instruction_ids.RZ,
        "RXX": instruction_ids.RXX,
        "RYY": instruction_ids.RYY,
        "RZZ": instruction_ids.RZZ,
    }

    for operation in estimable_operations:
        base_operation = operation.base_operation.upper()
        compact_qargs = [qubit_mapping[qubit] for qubit in operation.qargs]
        qre_parameters: list[float] = []
        qre_instruction_names: list[str]

        if base_operation in single_qubit_ids and operation.op_kind == "single_qubit":
            trace.add_operation(single_qubit_ids[base_operation], compact_qargs, [])
            qre_instruction_names = [base_operation]
        elif base_operation in rotation_ids and operation.op_kind in {"single_qubit", "two_qubit_local"}:
            qre_parameters = [_rotation_parameter(operation.parameters, operation.operation, operation.op_id)]
            trace.add_operation(rotation_ids[base_operation], compact_qargs, qre_parameters)
            qre_instruction_names = ["RZ" if base_operation in {"P", "PHASE"} else base_operation]
        elif base_operation == "CX" and operation.op_kind == "two_qubit_local":
            trace.add_operation(instruction_ids.CNOT, compact_qargs, [])
            qre_instruction_names = ["CNOT"]
        elif base_operation == "CZ" and operation.op_kind == "two_qubit_local":
            trace.add_operation(instruction_ids.CZ, compact_qargs, [])
            qre_instruction_names = ["CZ"]
        elif base_operation == "SWAP" and operation.op_kind == "two_qubit_local":
            control, target = compact_qargs
            for qargs in ([control, target], [target, control], [control, target]):
                trace.add_operation(instruction_ids.CNOT, qargs, [])
            qre_instruction_names = ["CNOT", "CNOT", "CNOT"]
        elif base_operation == "MEASURE" and operation.op_kind == "measure":
            trace.add_operation(instruction_ids.MEAS_Z, compact_qargs, [])
            qre_instruction_names = ["MEAS_Z"]
        elif base_operation == "RESET" and operation.op_kind == "reset":
            trace.add_operation(instruction_ids.MEAS_RESET_Z, compact_qargs, [])
            qre_instruction_names = ["MEAS_RESET_Z"]
        else:
            supported = ", ".join(sorted(SUPPORTED_QRE_OPERATIONS))
            raise ResourceEstimatorError(
                f"Microsoft QRE does not support operation {base_operation} ({operation.op_kind}) at {operation.op_id}. "
                f"Supported operations: {supported}."
            )

        mapped_operations.append(
            {
                "op_id": operation.op_id,
                "operation": base_operation,
                "source_qargs": list(operation.qargs),
                "qre_qargs": compact_qargs,
                "qre_parameters": qre_parameters,
                "qre_instructions": qre_instruction_names,
            }
        )

    return QreTraceAdapterResult(
        trace=trace,
        summary={
            "source": "LogicalIR v1",
            "input_representation": "qdk.qre.Trace",
            "source_qubit_count": logical_ir.logical_qubit_count,
            "active_qubit_count": len(ordered_active_qubits),
            "removed_inactive_qubit_count": logical_ir.logical_qubit_count - len(ordered_active_qubits),
            "active_source_qubits": ordered_active_qubits,
            "qubit_mapping": {str(source): compact for source, compact in qubit_mapping.items()},
            "mapped_operation_count": len(mapped_operations),
            "skipped_operation_count": len(skipped_operations),
            "mapped_operations": mapped_operations,
            "instruction_counts": dict(Counter(
                instruction
                for operation in mapped_operations
                for instruction in operation["qre_instructions"]
            )),
            "skipped_operations": skipped_operations,
            "trace_json": trace.to_json(),
            "compaction_policy": "Remove only qubit wires untouched by every non-barrier, non-delay operation immediately before QRE.",
        },
    )


def _rotation_parameter(parameters: list[float | str], operation: str, op_id: str) -> float:
    if not parameters:
        raise ResourceEstimatorError(f"Microsoft QRE rotation {operation} at {op_id} requires an angle parameter.")
    value = parameters[0]
    if isinstance(value, (int, float)):
        angle = float(value)
        if not math.isfinite(angle):
            raise ResourceEstimatorError(f"Microsoft QRE rotation {operation} at {op_id} requires a finite angle.")
        return angle
    text = str(value).strip()
    if len(text) > 128:
        raise ResourceEstimatorError(f"Microsoft QRE rotation {operation} at {op_id} has an invalid angle expression.")
    try:
        angle = float(_evaluate_angle(ast.parse(text, mode="eval")))
        if not math.isfinite(angle):
            raise ValueError("angle is not finite")
        return angle
    except (SyntaxError, TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ResourceEstimatorError(f"Microsoft QRE rotation {operation} at {op_id} has invalid angle: {text}.") from exc


_BINARY_ANGLE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_UNARY_ANGLE_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _evaluate_angle(node: ast.AST) -> float:
    """Evaluate the numeric subset used by QASM angles without executing code."""

    if isinstance(node, ast.Expression):
        return _evaluate_angle(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id == "pi":
        return math.pi
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_ANGLE_OPERATORS:
        left = _evaluate_angle(node.left)
        right = _evaluate_angle(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 16:
            raise ValueError("angle exponent is too large")
        return _BINARY_ANGLE_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_ANGLE_OPERATORS:
        return _UNARY_ANGLE_OPERATORS[type(node.op)](_evaluate_angle(node.operand))
    raise ValueError(f"Unsupported angle expression node: {type(node).__name__}")
