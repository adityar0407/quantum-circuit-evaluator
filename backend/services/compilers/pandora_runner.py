from __future__ import annotations

import json
import sys
import traceback
from collections import Counter
from contextlib import redirect_stdout
from contextlib import suppress

from qiskit import QuantumCircuit
from qiskit import qasm2

from pandora.db.core import PandoraDB
from pandora.db.repository import GateRepository
from pandora.db.service import PandoraService
from pandora.optimisation.optimiser import PandoraOptimiser
from pandora.translation.dag_to_circuit import pandora_to_circuit
from pandora.translation.qiskit_translator import QiskitToPandoraTranslator
from pandora.translation.translator import PandoraGateTranslator, QISKIT_TO_PANDORA
from pandora.util.circuit_util import remove_io_gates


def circuit_summary(circuit: QuantumCircuit) -> dict:
    return {
        "num_qubits": circuit.num_qubits,
        "num_clbits": circuit.num_clbits,
        "depth": circuit.depth(),
        "gate_count": circuit.size(),
        "operation_counts": dict(circuit.count_ops()),
    }


async def run_database_mode(payload: dict, circuit: QuantumCircuit) -> dict:
    db_config = payload["db_config"]
    # One connection holds the lock while the optimizer uses the rest of the pool.
    db = PandoraDB(db_config, min_size=1, max_size=max(2, payload.get("max_pool_size", 4)))
    await db.connect()

    try:
        async with db.acquire() as connection, connection.transaction():
            # Pandora recreates shared scratch tables for each circuit.
            if not await connection.fetchval("SELECT pg_try_advisory_xact_lock($1)", 47514485):
                raise RuntimeError("The Pandora scratch database is already running an optimization.")
            return await optimize_circuit(payload, circuit, db)
    finally:
        with suppress(Exception):
            await db.close()


async def optimize_circuit(payload: dict, circuit: QuantumCircuit, db: PandoraDB) -> dict:
    db_config = payload["db_config"]
    rewrite_input = circuit.copy_empty_like()
    rewrite_input.data = [
        instruction for instruction in circuit.data if instruction.operation.name != "measure"
    ]
    repo = GateRepository(db)
    service = PandoraService(
        db,
        repo,
        decomposition_window_size=payload.get("window_size", 10_000),
    )
    await service.build_circuit(rewrite_input)

    before = await repo.fetch_all()
    optimiser = PandoraOptimiser(
        db,
        timeout=payload.get("rewrite_timeout", 10),
        pass_count=payload.get("rewrite_pass_count", 1),
        max_concurrency=payload.get("max_concurrency", 1),
    )
    optimiser.cancel_single_qubit_gates(
        (PandoraGateTranslator.HPowGate, PandoraGateTranslator.HPowGate),
        dedicated_nproc=1,
    )
    optimiser.cancel_two_qubit_gates(
        (PandoraGateTranslator.CXPowGate, PandoraGateTranslator.CXPowGate),
        dedicated_nproc=1,
    )
    await optimiser.start()

    after = await repo.fetch_all()
    optimized_circuit = restore_physical_wires(rewrite_input, after)
    restore_measurements(circuit, optimized_circuit)

    return {
        "database_enabled": True,
        "translation_only": False,
        "database_config": {
            "host": db_config.get("host", "localhost"),
            "port": db_config.get("port", 5432),
            "database": db_config.get("database", "postgres"),
            "user": db_config.get("user"),
        },
        "db_gate_rows_before": len(before),
        "db_gate_rows_after": len(after),
        "db_gate_type_counts_before": dict(Counter(str(gate.type) for gate in before)),
        "db_gate_type_counts_after": dict(Counter(str(gate.type) for gate in after)),
        "optimized_summary": circuit_summary(optimized_circuit),
        "optimized_qasm": qasm2.dumps(optimized_circuit),
        "optimization_passes": [
            "cancel_adjacent_h_pairs",
            "cancel_adjacent_cx_pairs",
        ],
    }


def restore_physical_wires(circuit: QuantumCircuit, gates: list) -> QuantumCircuit:
    # Pandora numbers reconstructed inputs in row order. The builder creates
    # input IDs in first-use order, which can differ from physical wire order.
    ordered_gates = sorted(gates, key=lambda gate: gate.id)
    reconstructed = pandora_to_circuit(ordered_gates, "qiskit")
    reconstructed = remove_io_gates(reconstructed, type="qiskit")
    first_use = list(dict.fromkeys(qubit for instruction in circuit.data for qubit in instruction.qubits))
    if reconstructed.num_qubits != len(first_use):
        raise ValueError("Pandora reconstruction changed the number of active input wires.")
    width_preserving = circuit.copy_empty_like()
    width_preserving.global_phase = 0
    width_preserving.compose(
        reconstructed, qubits=[circuit.find_bit(qubit).index for qubit in first_use], inplace=True,
    )
    return width_preserving


def restore_measurements(original: QuantumCircuit, optimized: QuantumCircuit) -> None:
    for instruction in original.data:
        if instruction.operation.name == "measure":
            optimized.measure(
                original.find_bit(instruction.qubits[0]).index,
                original.find_bit(instruction.clbits[0]).index,
            )


def run_translation_mode(circuit: QuantumCircuit) -> dict:
    support_scan = run_support_scan_mode(circuit)
    if support_scan["unsupported_operations"]:
        return {"support_scan": support_scan, "unsupported_operations": support_scan["unsupported_operations"]}
    translator = QiskitToPandoraTranslator()
    pandora_gate_codes = []

    for instruction in circuit.data:
        pandora_gate = translator.translate(instruction)
        pandora_gate_codes.append(pandora_gate.type)

    return {
        "summary": circuit_summary(circuit),
        "support_scan": support_scan,
        "supported_qiskit_gates": support_scan["supported_qiskit_gates"],
        "unsupported_operations": [],
        "pandora_gate_code_counts": dict(Counter(pandora_gate_codes)),
        "translation_only": True,
    }


def run_support_scan_mode(circuit: QuantumCircuit) -> dict:
    operations = sorted({instruction.operation.name for instruction in circuit.data})
    unsupported_operations = sorted(
        operation_name
        for operation_name in operations
        if operation_name not in QISKIT_TO_PANDORA
    )

    return {
        "operations": operations,
        "supported_qiskit_gates": sorted(QISKIT_TO_PANDORA.keys()),
        "unsupported_operations": unsupported_operations,
    }


def main() -> int:
    import asyncio

    payload = json.load(sys.stdin)
    mode = payload.get("mode", "translate")
    circuit = QuantumCircuit.from_qasm_str(payload["qasm"])
    if mode == "support_scan":
        result = run_support_scan_mode(circuit)
    else:
        result = run_translation_mode(circuit)
    if mode == "translate" and payload.get("use_database") and not result["unsupported_operations"]:
        try:
            with redirect_stdout(sys.stderr):
                result.update(asyncio.run(run_database_mode(payload, circuit)))
        except Exception as exc:
            result.update(
                {
                    "database_enabled": False,
                    "database_mode": False,
                    "database_error": f"{type(exc).__name__}: {exc}",
                    "database_traceback": traceback.format_exc(),
                    "translation_only": True,
                    "optimization_passes": [],
                }
            )

    json.dump(result, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
