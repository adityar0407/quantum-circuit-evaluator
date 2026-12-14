# Backend Guide

## End-to-end flow

1. `backend.services.circuit_service` parses and summarizes OpenQASM.
2. `backend.services.target_service` builds or previews the compiler target.
3. `backend.services.transpilation_service` selects a compiler and creates the
   compiled circuit plus Logical IR.
4. `backend.services.resource_estimators.microsoft_qre` converts that Logical
   IR to Microsoft QDK QRE and returns the estimate.
5. `backend.services.run_export` creates the reproducible JSON record.

## Architecture and topology

`backend.services.target_service.build_target(config)` constructs the FTarget
used for compilation. `preview_target(config)` returns its qubit count, edge
count, layout coordinates, and topology semantics before a run.

For `tiled_k_nearest`:

- `n` and `m` are rows and columns **inside one block**.
- `n_blocks_row` and `n_blocks_col` are the block-grid dimensions.
- Total target qubits are
  `n_blocks_row × n_blocks_col × n × m`.
- `k_intra` is the maximum Manhattan distance for an intra-block connection.
  It is not a promise of complete connectivity.

Consequently, one block with `n=5` and `m=5` contains 25 target qubits. A
five-qubit complete target must instead use a five-node custom coupling map
with all required directed edges.

FTarget is a compiler model. Its gate weights guide translation and routing;
they are not physical error rates, timings, or QEC costs.

The Square Grid Surface Code preset supplies a distance-5 data-patch floor.
For the other buildable presets, the preview returns `physical_qubit_count: null`
because their compiler graphs have no declared physical patch model. Successful
estimation runs still report the circuit's physical qubit requirement in
`metrics.physical_qubits`, using the selected hardware and QEC profiles.

In **Architecture → Show graph generator settings**, use **Custom coupling maps**
to supply logical patch adjacency and, optionally, the physical device map.
Both editors accept JSON with `qubit_count` and `coupling_map`. A pair `[0, 1]`
allows a directed interaction and `[1, 0]` allows the opposite direction.
The physical map also accepts a `source` string.

The API stores the logical map as `topology.type: "custom_coupling_map"`
with `topology.num_qubits` and `topology.coupling_map`. It stores the physical
map in `physical_device`. Only the logical map controls routing. The physical
map is recorded for reference and does not derive valid lattice-surgery
connections or replace the QDK hardware profile. A preset's data-patch
floor is a planning estimate for the patches rather than a full device budget.

## Compiler and estimator choices

`POST /api/runs/compile` accepts separate `compiler_backend` and
`resource_estimator` fields. Select a compiler in **Architecture**. The
estimator is Microsoft QRE.

| Option | Behavior |
| --- | --- |
| `auto` or `qiskit_ftarget` | Qiskit runs its preset pass manager against FTarget. |
| `pandora` | QCE normalizes and routes the circuit against the target before running Pandora. PostgreSQL enables optional rewrites. An explicit Pandora compile error is returned to the caller. |
| `microsoft_qre` | QCE lowers the compiled circuit's Logical IR to a Microsoft QDK trace and estimates physical resources. This is the only registered estimator. |

Both compilers use `build_target(...)`. Qiskit consumes the FTarget object
directly, while Pandora's routing code consumes the exported topology. The run
export includes the requested and selected compiler, the compiled circuit, and
the estimator used.

To compare routing overhead, compile the same circuit with the same gate basis
and estimation profiles on a fully connected target and on the target under
study. In **Export run data**, compare `compilation.compiled_summary` and
`qre_input.logical_ir_to_qre_mapping`. QDK sees the final routed operations.
QCE lowers each remaining local SWAP to three CNOTs for QDK. The Qiskit
`routing_swaps` field counts the net explicit SWAPs in the optimized output.
It can be zero even when the routing work appears as extra gates in the QDK
trace.

**Results → Inspect compiled circuit** shows the original and compiled gate
counts and the QDK input instruction counts. Qiskit also reports explicit
SWAPs observed after its SABRE pass when one ran. Pandora reports its router's
inserted SWAPs. These are compiler diagnostics and add no separate cost to QDK.

## Construct

The current Construct support imports supported Circuit Designer JSON and
converts it to OpenQASM before compilation. The app then runs its usual
compiler and Microsoft QRE pipeline.

For the Construct integration, first check what PsiQDK Workbench, Bartiq, and
QREF actually exchange and
report. Any Construct adapter needs to state which FTarget constraints it
honors. Compare estimates at the same level, with logical counts and
hardware-dependent physical costs labeled separately. [PsiQuantum Construct documentation](https://docs.construct.psiquantum.com/)

## Logical IR

`backend.IR.logical_ir.build_logical_ir(...)` serializes the compiled circuit,
including operations, dependencies, placement, and local/remote
classification. `validate_logical_ir(...)` checks the result and
`serialize_logical_ir(...)` prepares it for export.

The Logical IR preserves the compiler output. Estimator-specific lowering does
not rewrite the compiled circuit.

## Microsoft QRE estimator

`backend.services.resource_estimators.microsoft_qre.MicrosoftQreEstimator` is
the only registered production estimator. It uses the installed
`qdk.qre` package directly:

```text
compiled Logical IR
  → qdk.qre.Trace
  → qdk.qre.PSSPC
  → qdk.qre.LatticeSurgery
  → qdk.qre.Trace.estimate
```

`backend.services.resource_estimators.qre_trace_adapter.logical_ir_to_qdk_trace(...)`
performs the operation translation. It removes wires unused by every compiled
operation from the estimator input only and returns the exact
original-to-compact mapping. A 25-wire target with operations touching five
wires is therefore estimated as a five-wire trace while the original compiler
artifacts remain intact.

The adapter translates supported gates explicitly. For example, `SWAP` becomes
three `CX` instructions. Barriers and delays are recorded as skipped
non-computational operations. Unsupported gates and remote operations stop the
estimate with an error.

`backend.services.resource_estimators.physical_qdk_adapter` constructs real QDK
hardware models. Surface-code models and `Litinski19Factory` magic-state costs
are evaluated by QDK. QCE searches the supported odd code distances and exports
the selected result plus the Pareto candidates.

There is no handwritten estimator and no silent QRE fallback. If QDK is missing
or rejects the selected combination, the request fails. A successful result
contains a top-level `qre_execution` object with package version, API, status,
and `fallback_used: false`.

The current `qdk.qre` API does not expose rQOPS. QCE returns `rqops: null` with
an explicit unavailable status rather than deriving an unrelated number.

## Physical and QEC profiles

`backend.services.estimation_context.build_estimation_context(...)` separates:

- Logical architecture: the target used by the compiler.
- Physical hardware: QDK-consumed errors and operation times.
- QEC: code model, failure budget, and model parameters.
- Network: modular placement and remote-link assumptions.

Only parameters consumed by the selected QDK model affect a QRE result. Remote
links are recorded but not costed; any compiled remote operation fails closed.

## API boundaries

- `POST /api/circuits/validate` validates and summarizes OpenQASM.
- `POST /api/targets/preview` exposes target size and connectivity semantics.
- `POST /api/runs/compile` compiles and estimates a run.
- `GET /api/capabilities/resource-estimation` reports whether the pinned QDK
  estimator is importable, its version, supported models, and fallback policy.

The request estimator value is `microsoft_qre` (or `auto`, which resolves to the
same estimator). Retired estimator names are rejected.

## Reproducibility fields

`backend.services.run_export.build_run_export(...)` records the original and
compiled circuits, target configuration, compiler and routing artifacts,
Logical IR, physical and QEC profiles, QDK version/API/status, active-qubit
mapping, QRE transforms, factory choice, estimate, and known limitations.

Golden tests in `backend/tests/test_microsoft_qre.py` cover direct QDK equality,
QFT-5 on an actual five-node complete coupling map, active-wire compaction,
missing-QDK failure, remote-operation failure, and retired-estimator rejection.
