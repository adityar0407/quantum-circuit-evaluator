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
