# Architecture Reference Archive

These papers inform the architecture presets and planned topologies. Local PDF copies are optional.

## Layout and hardware sources

- QCE's Heavy Square graph comes from Qiskit's
  [`CouplingMap.from_heavy_square(d)`](https://qiskit.qotlabs.org/docs/api/qiskit/qiskit.transpiler.CouplingMap#from_heavy_square).
  One block has `3d² − 2d` graph nodes. For the underlying error-correction
  layout and data and ancilla assignments, see
  [Chamberland et al.](https://doi.org/10.1103/PhysRevX.10.011022).
- For a specific IBM device, use its Qiskit `backend.target` for the supported
  operations, gate-specific edges, durations, and errors. See
  [IBM's backend details guide](https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/qpu-information).

## Implemented or approximated now

### `square_grid_surface_code`
- Papers:
  - [`square_grid_surface_code/quantum_error_correction_below_surface_code_threshold_2408.13687.pdf`](https://arxiv.org/abs/2408.13687)
  - [`square_grid_surface_code/suppressing_quantum_errors_by_scaling_surface_code_2207.06431.pdf`](https://arxiv.org/abs/2207.06431)
- Mapping:
  - The compiler-facing topology is a `tiled_k_nearest` 7 × 7 graph whose nodes are encoded logical patches.
  - Each compiler node expands to the cited distance-5 footprint of 25 data and 24 syndrome qubits, producing a 2,401-physical-qubit data-patch floor for the 49-node logical graph.
  - The paper's measured 49-qubit lattice is retained as the reference layout for one logical patch; it is not exposed to the compiler as 49 logical qubits.

### `superconducting_topology_suite`
- Paper:
  - [`superconducting_topology_comparison/comparison_of_superconducting_nisq_architectures_2409.02063.pdf`](https://arxiv.org/abs/2409.02063)
- Mapping:
  - Added as a paper-backed comparison baseline over `tiled_k_nearest`.
  - Rationale: the paper compares several superconducting coupling graphs; this repo now exposes a buildable baseline architecture and leaves room to add more named presets from the comparison family.

### `heavy_hex`
- Papers:
  - [`heavy_hex_sparse_superconducting/creating_entangled_logical_qubits_heavy_hex_2404.15989.pdf`](https://arxiv.org/abs/2404.15989)
  - [`heavy_hex_sparse_superconducting/linear_depth_qft_ibm_heavy_hex_2402.09705.pdf`](https://arxiv.org/abs/2402.09705)
- Mapping:
  - Uses the existing `heavy_hex` generator.
  - Rationale: the heavy-hex graph is already a first-class topology in the repo.

### `modular_superconducting`
- Papers:
  - [`modular_superconducting/codesigned_superconducting_architecture_lattice_surgery_2312.01246.pdf`](https://arxiv.org/abs/2312.01246)
  - [`modular_superconducting/modular_superconducting_qubit_architecture_multichip_tunable_coupler_2308.09240.pdf`](https://arxiv.org/abs/2308.09240)
- Mapping:
  - Implemented as a tiled modular graph using `tiled_k_nearest`.
  - Rationale: the current block/grid model can express multiple superconducting tiles linked by a limited number of inter-module connections.

### `modular_distributed_surface_code`
- Papers:
  - [`modular_distributed_surface_code/modular_architectures_and_entanglement_schemes_2408.02837.pdf`](https://arxiv.org/abs/2408.02837)
  - [`modular_distributed_surface_code/large_scale_modular_quantum_computer_architecture_1208.0391.pdf`](https://arxiv.org/abs/1208.0391)
- Mapping:
  - Implemented as `tiled_k_nearest` with multiple modules and explicit inter-device links.
  - Rationale: the existing modular graph layer can represent distributed modules, while entanglement-generation performance remains a higher-level limitation outside topology.

### `neutral_atom_reconfigurable`
- Papers:
  - [`neutral_atom_reconfigurable/atomique_quantum_compiler_reconfigurable_neutral_atom_arrays_2311.15123.pdf`](https://arxiv.org/abs/2311.15123)
  - [`neutral_atom_reconfigurable/compiling_quantum_circuits_dynamic_field_programmable_neutral_atoms_2306.03487.pdf`](https://arxiv.org/abs/2306.03487)
  - [`neutral_atom_reconfigurable/logical_quantum_processor_reconfigurable_atom_arrays_2312.03982.pdf`](https://arxiv.org/abs/2312.03982)
- Mapping:
  - Implemented as an approximate dense tiled neutral-atom preset using `tiled_k_nearest`.
  - Rationale: these papers depend on reconfiguration and movement; this repo currently captures the connectivity envelope but not atom transport as a first-class operation.

### `trapped_ion_qccd`
- Papers:
  - [`trapped_ion_qccd/backend_compiler_phases_trapped_ion_2206.00544.pdf`](https://arxiv.org/abs/2206.00544)
  - [`trapped_ion_qccd/scaling_and_assigning_resources_ion_trap_qccd_2408.00225.pdf`](https://arxiv.org/abs/2408.00225)
  - [`trapped_ion_qccd/orchestrating_multi_zone_shuttling_2505.07928.pdf`](https://arxiv.org/abs/2505.07928)
- Mapping:
  - Implemented as an approximate modular line of traps via `tiled_k_nearest`.
  - Rationale: the current topology layer can represent zones and movement links, but not full trap-capacity and shuttling orchestration semantics.

### `cavity_mediated_any_to_any`
- Paper:
  - [`cavity_mediated_any_to_any/any_to_any_connected_cavity_mediated_architecture_2109.11551.pdf`](https://arxiv.org/abs/2109.11551)
- Mapping:
  - Implemented as an approximate all-to-all preset over `tiled_k_nearest`.
  - Rationale: this architecture’s essential topological claim is any-to-any connectivity.

## Future / unsupported now

### `photonic_fusion_future`
- Papers:
  - [`photonic_fusion_future/tailoring_fusion_based_photonic_qc_2410.06784.pdf`](https://arxiv.org/abs/2410.06784)
  - [`photonic_fusion_future/end_to_end_switchless_photonic_architecture_2412.12680.pdf`](https://arxiv.org/abs/2412.12680)
  - [`photonic_fusion_future/photonic_fusion_resource_states_quantum_emitter_2312.09070.pdf`](https://arxiv.org/abs/2312.09070)
- Mapping:
  - Explicitly documented as unsupported.
  - Rationale: fusion-based photonic architectures do not map cleanly onto the repo’s present gate-connectivity target model.
