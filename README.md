# Quantum Circuit Evaluator

Quantum Circuit Evaluator (QCE) is a local research workspace for evaluating quantum circuits under configurable architecture, compilation, and resource-estimation assumptions.

QCE is designed to make the full evaluation path inspectable:

1. Import an OpenQASM circuit.
2. Configure the target architecture.
3. Compile and route the circuit.
4. Convert the compiled circuit into a logical intermediate representation.
5. Run a selected resource estimator.
6. Inspect results and export the complete run record.

The application uses a React/Vite frontend and a Python/FastAPI backend. Qiskit is the common circuit representation for intake and compilation; Logical IR is the boundary sent to Microsoft QRE.

## Quick Start

Clone the repository:

```bash
git clone https://github.com/adityar0407/quantum-circuit-evaluator.git
cd quantum-circuit-evaluator
```

Create and activate `venv` with Python 3.11. The pinned `qdk[qre]` release
requires [Cirq Core 1.6.1](https://pypi.org/project/cirq-core/1.6.1/), which
requires at least Python 3.11.

```bash
python3.11 -m venv venv
source venv/bin/activate
```

Install Python dependencies and the local package:

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
```

Install frontend dependencies:

```bash
npm --prefix frontend ci
```

Launch the local app:

```bash
npm run dev
```

This starts:

- FastAPI backend: `http://127.0.0.1:8000`
- Vite frontend: `http://127.0.0.1:4173`

Open the frontend URL in your browser:

```text
http://127.0.0.1:4173
```

If either port is already in use, the launcher stops and tells you which process to clear first.
The frontend forwards `/api` to the local backend. Set `VITE_API_BASE` when
building for a deployment where the API is hosted separately.

## Repository Layout

| Directory | Contents |
| --- | --- |
| `backend/` | FastAPI routes, architecture presets, compilers, logical IR, resource estimation, and tests |
| `frontend/` | React interface for circuit input, architecture configuration, and results |
| `docs/` | [Backend guide](docs/backend_function_glossary.md) and error-correction notes |
| `examples/` | Example target configuration |
| `research/` | [Architecture references](research/papers/README.md), [project report](research/archive/project-report.pdf), benchmark figures, and an archived QEC compiler prototype |
| `scripts/` | Local development launcher |

The QEC compiler prototype is preserved for reference. The app and test suite
use the implementation in `backend/`. The optional
[pyLIQTR research requirements](research/requirements-pyliqtr.txt) use a
separate environment only if you run that research workflow.

## Evaluation Pipeline

```text
Circuit input
    ↓
Circuit parsing
    ↓
FTarget construction
    ↓
Compiler selection
    ↓
Placement and routing
    ↓
Compiled circuit
    ↓
Logical IR
    ↓
Resource estimator
    ↓
Results and reproducible export
```

Each stage records metadata so the final estimate can be traced back to the circuit, target, compiler, topology, estimation profile, and estimator assumptions used to produce it.

## Architecture and FTarget

QCE uses FTarget to describe the architecture presented to the compiler.

An FTarget configuration includes:

- Topology, such as heavy hex, heavy square, tiled nearest-neighbor layouts, or custom coupling maps.
- Single-qubit operations with logical weights and preferences.
- Two-qubit operations with logical weights and routing preferences.
- Optional inter-device operations for modular or networked architectures.

For `tiled_k_nearest`, `n` and `m` are the row and column counts inside each
block. The target width is `n_blocks_row × n_blocks_col × n × m`; therefore
`n=5, m=5` creates 25 qubits, not five. `k_intra` is a Manhattan-distance
radius inside a block, not a request for complete connectivity. The architecture
screen and target-preview API expose this multiplication before compilation.

The square-grid surface-code preset uses two distinct topology layers. Its
compiler-facing 7 × 7 graph contains 49 encoded logical patches. Each logical
patch is then assigned the paper-backed distance-5 footprint of 25 data and 24
syndrome qubits. The resulting 2,401 physical qubits are a derived data-patch
floor, not a claim that the cited experiment built a 49-logical-qubit device.
The physical lattice is retained as provenance metadata and is never passed to
Qiskit or Pandora as 49 independently reliable qubits.

Compiler weights influence compilation decisions. They are not physical gate times or physical error rates. For example, increasing an `SX` compiler weight discourages `SX` during compilation, but estimator support and pricing are controlled separately by the resource-estimation profile.

## Compiler Backends

### Qiskit FTarget

The Qiskit FTarget compiler performs architecture-aware transpilation against the selected target. The target defines supported operations, available qubits, coupling constraints, topology, logical gate weights, and routing preferences.

### Pandora

The compiler selector in **Architecture** defaults to Auto, which selects
Qiskit FTarget. Install Pandora in the same `venv` as the backend to enable
the optional Pandora compiler on supported layouts. This Pandora revision pins Qiskit
1.4.4, the same version as QCE.

```bash
python -m pip install --src "$PWD/venv/src" -r requirements.txt \
  'qualtran==0.7.0' \
  -e 'git+https://github.com/ioanamoflic/pandora.git@db514c7a106f91f77d4b60215cf5de9a4201f7e9#egg=pandora'
```

Pandora imports Qualtran during startup. Qualtran 0.7.0 works with the Cirq
version pinned by Microsoft QRE.
Install Pandora in editable mode so it can read the SQL procedures from the
source checkout. The wheel for this revision omits those files.

Database-backed rewrites require PostgreSQL on `127.0.0.1:55432` and a dedicated
database named `pandora`. The database is scratch space: Pandora recreates its
working tables for each optimization. For an existing project-local PostgreSQL
cluster, start it from the repo root:

```bash
pg_ctl -D .pandora-postgres -l .pandora-postgres/postgres.log -o "-p 55432 -h 127.0.0.1" -w start
psql -X -h 127.0.0.1 -p 55432 -d pandora -c "select current_database()"
```

Use the PostgreSQL major version recorded in `.pandora-postgres/PG_VERSION`.
`npm run dev` tries to start an existing project-local cluster when the
matching `pg_ctl` is available. Results shows whether the run used database
rewrites or translation only. Terminal measurements are preserved across
rewrites. Circuits with mid-circuit measurements on reused wires use
translation only.

Run exports record:

- Whether Pandora was attempted.
- Why it was selected.
- Why it failed, if it failed.
- Which compiler ultimately produced the compiled circuit.

QCE normalizes Pandora input before routing by translating circuits to the target basis and stripping barriers. If Pandora database-backed rewrites are unavailable or unsafe for a circuit, QCE keeps the topology-legalized translation path rather than discarding the run.

## Logical IR

After compilation, QCE serializes the compiled circuit into a Logical IR.

The Logical IR records:

- Operations and operation parameters.
- Logical and classical operands.
- Dependencies.
- Placement and node assignments.
- Local versus remote operation classification.
- Operation counts.
- DAG and critical-path metadata.
- Compiler artifacts relevant to the run.

The Logical IR preserves the compiler output. Estimator-specific lowering happens later in the estimator layer.

## Resource Estimation

QCE has one production estimator: `microsoft_qre`. It converts the compiled
Logical IR to a real `qdk.qre.Trace`, applies QDK's `PSSPC` and
`LatticeSurgery` transforms, and calls `Trace.estimate` with QDK physical,
QEC, and magic-state factory models. The old handwritten estimator and the
deprecated `qdk.qiskit` compatibility wrapper are not selectable.

The estimator removes circuit wires unused by every compiled operation from
the QRE input only. It exports the exact original-to-compact qubit mapping, so
the compiler output remains unchanged and the estimate is auditable. For
example, each local `SWAP` is translated to three `CX` operations:

```text
SWAP(a, b)
    ↓
CX(a, b)
CX(b, a)
CX(a, b)
```

Unsupported operations and remote-link operations fail closed. Missing QDK
also fails closed: QCE never substitutes handwritten numbers while reporting
a Microsoft estimator identity. Every successful result and export records the
QDK package version, API, execution status, and `fallback_used: false`.

The current `qdk.qre` API does not return rQOPS, so QCE reports that field as
unavailable instead of reconstructing or fabricating it.

## Estimation Profiles

The estimation context combines physical hardware, QEC, and optional network assumptions.

Physical hardware fields include:

- One-qubit error rate.
- Two-qubit error rate.
- Measurement error rate.
- One-qubit gate time.
- Two-qubit gate time.
- SX gate time.
- SX error rate.
- Measurement time.

Only values consumed by the selected QDK hardware model are shown in the
frontend. Model-specific QEC parameters, including a fixed code distance when
requested, are passed to QDK and exported.

QEC fields include:

- QEC scheme.
- Logical failure budget.
- QEC model source.
- QEC model name.
- Model-specific parameters.

Network fields record modular topology and remote-link assumptions. Because
remote-link resource costing is not implemented, a compiled run containing a
remote operation is rejected rather than returned with incomplete totals.

## Reproducible Run Export

Each run can export a JSON record containing:

- Original QASM.
- Requested compiler.
- Selected compiler.
- Compiler version and configuration.
- FTarget configuration.
- Original and compiled circuit summaries.
- Compiled QASM.
- Placement and routing metadata.
- Logical IR.
- Estimation profiles.
- Estimator output.
- QDK execution identity and version.
- Active-qubit compaction mapping.
- Warnings and explicit failure limitations.

The goal is to provide not just final numbers, but also the assumptions and transformations that produced them.

## Validation

Run the backend test suite:

```bash
python -m pytest -q
```

Test and build the frontend:

```bash
npm --prefix frontend test
npm --prefix frontend run build
```

Check the backend capability endpoint after launching:

```bash
curl http://127.0.0.1:8000/api/capabilities/resource-estimation
```

## Notes

- QCE is local-first. The frontend calls the local FastAPI backend.
- The backend source of truth is under `backend/`.
- Pandora is treated as a compiler backend; FTarget remains the architecture/topology model.
- Microsoft QRE is mandatory for resource estimates; there is no heuristic fallback.
- Resource-estimation assumptions and exact execution status are exported with each run.
