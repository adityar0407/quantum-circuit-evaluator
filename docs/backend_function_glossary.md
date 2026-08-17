# Backend Guide

This page documents the production path and the terms that are easy to
misread. It intentionally covers public boundaries and research-critical
transformations instead of listing every private helper and test method.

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

## Compilers

`backend.services.transpilation_service.select_compiler_backend(...)` selects
Qiskit FTarget or Pandora. `compile_qasm(...)` records the requested backend,
selected backend, compiler artifacts, target, compiled circuit, and Logical IR.

Pandora may fall back to Qiskit when Pandora cannot compile a supported input.
That is a **compiler fallback** and is exported explicitly. It is unrelated to
resource estimation, where heuristic fallback is prohibited.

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
