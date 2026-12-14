import importlib.util
import unittest

from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator


@unittest.skipUnless(importlib.util.find_spec("pandora"), "Pandora is optional")
class TestPandoraReconstruction(unittest.TestCase):
    def test_restores_first_use_order_and_retains_idle_wires(self) -> None:
        from pandora.translation.circuit_to_dag import PandoraWindowedBuilder

        from backend.services.compilers.pandora_runner import restore_physical_wires

        circuit = QuantumCircuit(4)
        circuit.h(2)
        circuit.cx(2, 1)
        circuit.rz(0.25, 1)
        builder = PandoraWindowedBuilder(window_size=100)
        rows = [gate for batch in builder.consume(circuit) for gate in batch]
        rows.extend(builder.finalize())
        restored = restore_physical_wires(circuit, list(reversed(rows)))

        self.assertEqual(restored.num_qubits, 4)
        self.assertTrue(Operator(restored).equiv(Operator(circuit)))

    def test_terminal_measurements_restore_the_original_wire_and_bit_assignments(self) -> None:
        from backend.services.compilers.pandora_runner import restore_measurements

        original = QuantumCircuit(4, 2)
        original.h(2)
        original.measure(2, 1)
        original.x(3)
        original.measure(3, 0)
        optimized = original.copy_empty_like()
        optimized.h(2)
        optimized.x(3)
        restore_measurements(original, optimized)

        self.assertEqual(
            [(optimized.find_bit(op.qubits[0]).index, optimized.find_bit(op.clbits[0]).index)
             for op in optimized.data[-2:]],
            [(2, 1), (3, 0)],
        )
