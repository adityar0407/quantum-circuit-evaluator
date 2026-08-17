import { useState } from "react";

const architectureSteps = [
  "Frontend",
  "FastAPI routes",
  "QCE backend services",
  "Compiler backends",
  "Logical IR",
  "Microsoft QRE",
  "Results and export",
];

const docTopics = [
  ["docs-top", "Overview"],
  ["docs-integrations", "Open-source integrations"],
  ["docs-estimator-assumptions", "Estimator assumptions"],
  ["docs-backend", "Backend reference"],
  ["docs-research", "Research basis"],
  ["docs-glossary", "Glossary"],
];

type DocTopic = (typeof docTopics)[number][0];

const integrations = [
  {
    name: "Qiskit",
    tool: "Circuit parsing, transpilation, basis translation, and target-aware compilation.",
    sends: "OpenQASM circuits, basis gates, optimization settings, coupling data, and FTarget-derived target information.",
    receives: "Validated circuits, transpiled circuits, layouts, gate counts, routing metadata, and Qiskit text previews.",
    adapter: "backend/services/circuit_service.py, backend/services/transpilation_service.py, backend/services/compilers/qiskit_ftarget.py",
  },
  {
    name: "Pandora",
    tool: "Optional compiler backend used when the selected path can be translated and validated cleanly.",
    sends: "A topology-legalized circuit and architecture connectivity exported from the selected FTarget.",
    receives: "Optimized circuit output when Pandora succeeds, or a structured fallback warning when it cannot safely compile.",
    adapter: "backend/services/compilers/pandora_compiler.py, backend/services/compilers/pandora_runner.py, backend/services/compilers/pandora_topology.py",
  },
  {
    name: "FTarget model",
    tool: "The logical architecture object that defines supported gates, topology, and routing preferences for compilation.",
    sends: "Architecture presets, connectivity settings, and compiler operation weights.",
    receives: "A validated target object plus exported topology data used by compilers, validation, and run export.",
    adapter: "backend/target_creation/target.py, backend/services/target_service.py",
  },
  {
    name: "Microsoft Quantum Resource Estimator",
    tool: "Direct fault-tolerant estimation through the installed Microsoft qdk.qre API. QCE has no heuristic estimator fallback.",
    sends: "A real qdk.qre.Trace, explicit physical hardware values, surface-code settings, rotation-synthesis settings, and the target failure probability.",
    receives: "Physical qubits, runtime, estimated error, selected code distance, magic-state factory costs, and Pareto candidates.",
    adapter: "backend/services/resource_estimators/microsoft_qre.py, backend/services/resource_estimators/qre_trace_adapter.py",
  },
];

const routeFlows = [
  {
    route: "/api/circuits/validate",
    service: "preview_qasm(...)",
    data: "Frontend sends source QASM and receives parsed metadata plus a Qiskit text preview.",
  },
  {
    route: "/api/targets/preview",
    service: "preview_target(...)",
    data: "Frontend sends architecture configuration and receives supported gates, topology, and profile summaries.",
  },
  {
    route: "/api/runs/compile",
    service: "compile_qasm(...)",
    data: "Frontend sends the full run request and receives compiler artifacts, Logical IR, estimator metrics, warnings, and export payloads.",
  },
  {
    route: "/api/capabilities/*",
    service: "capability route handlers",
    data: "Frontend receives available architectures, compiler options, and estimator capability metadata for local form controls.",
  },
];

const functionGroups = [
  {
    module: "Circuit intake and preview",
    functions: [
      {
        name: "circuit_from_qasm(...)",
        purpose: "Parses user-provided OpenQASM into the common Qiskit circuit layer.",
        inputs: "OpenQASM source text.",
        output: "QuantumCircuit or validation error.",
        usedBy: "preview_qasm(...), compile_qasm(...).",
        assumptions: "The intake layer treats Qiskit as the canonical in-memory circuit representation.",
      },
      {
        name: "circuit_preview(...)",
        purpose: "Builds the small-circuit text preview used by the UI before and after compilation.",
        inputs: "QuantumCircuit.",
        output: "Preview diagram and circuit metadata.",
        usedBy: "Circuit validation routes and compilation artifacts.",
        assumptions: "Large circuits are summarized rather than drawn inline.",
      },
    ],
  },
  {
    module: "Target and architecture services",
    functions: [
      {
        name: "build_target(...)",
        purpose: "Constructs the selected compiler target from its architecture configuration.",
        inputs: "Architecture preset, logical gate set, connectivity, and compiler weights.",
        output: "Validated FTarget.",
        usedBy: "Target preview and compiler services.",
        assumptions: "FTarget owns architecture data; compiler backends consume it but do not replace it.",
      },
      {
        name: "export_target_topology(...)",
        purpose: "Normalizes architecture connectivity into a graph-like shape that compilers and validators can share.",
        inputs: "FTarget.",
        output: "Topology metadata with coupling edges and architecture labels.",
        usedBy: "Pandora routing, topology validation, Logical IR metadata, and run export.",
        assumptions: "Topology validation is structural, not pulse-level calibration.",
      },
    ],
  },
  {
    module: "Compiler selection and routing",
    functions: [
      {
        name: "compile_qasm(...)",
        purpose: "Coordinates the backend run: parse circuit, build target, select compiler, build Logical IR, estimate resources, and prepare artifacts.",
        inputs: "Run request with QASM, compiler settings, architecture configuration, and estimator settings.",
        output: "Compiled circuit artifacts, Logical IR, estimator metrics, warnings, and export data.",
        usedBy: "Run evaluation route.",
        assumptions: "Fallbacks must be explicit so the UI can report which compiler path actually produced results.",
      },
      {
        name: "QiskitFTargetCompiler.compile(...)",
        purpose: "Compiles and routes a circuit against the selected FTarget using Qiskit.",
        inputs: "QuantumCircuit, FTarget, optimization level, and compiler options.",
        output: "Compiled circuit, layout information, routing metadata, and warnings.",
        usedBy: "Compiler fallback and automatic compiler selection.",
        assumptions: "Qiskit remains the reliable baseline when an optional compiler cannot complete safely.",
      },
      {
        name: "PandoraCompiler.compile(...)",
        purpose: "Attempts the Pandora path, then validates the result against the selected architecture topology.",
        inputs: "QuantumCircuit, FTarget, topology export, and Pandora execution payload.",
        output: "Pandora compilation result or structured failure information.",
        usedBy: "Automatic and Pandora-selected compiler paths.",
        assumptions: "Unsupported gates, translation failures, or invalid topology results must not be hidden.",
      },
      {
        name: "route_circuit_with_target(...)",
        purpose: "Legalizes circuit operations against the target connectivity before Pandora translation.",
        inputs: "QuantumCircuit, FTarget, and exported topology.",
        output: "Topology-aware routing result and metadata.",
        usedBy: "Pandora compiler adapter.",
        assumptions: "Routing metadata is part of the evidence trail for architecture comparisons.",
      },
    ],
  },
  {
    module: "Logical IR and estimation",
    functions: [
      {
        name: "build_logical_ir(...)",
        purpose: "Turns the compiled circuit and target context into QCE's backend-neutral Logical IR.",
        inputs: "Compiled QuantumCircuit, FTarget, compiler name, and compiler artifacts.",
        output: "Logical IR with operations, counts, architecture metadata, and validation.",
        usedBy: "Microsoft QRE and run export.",
        assumptions: "The IR is the boundary between compilation and estimation.",
      },
      {
        name: "MicrosoftQreEstimator.estimate(...)",
        purpose: "Builds and executes a real Microsoft QDK resource estimate from the compacted active circuit.",
        inputs: "Compilation result with Logical IR, target profile, and QEC parameters.",
        output: "Physical qubits, runtime, estimated error, code distance, factory costs, execution identity, and QDK version.",
        usedBy: "Estimator registry during run evaluation.",
        assumptions: "Missing QDK support, unsupported operations, remote operations, and infeasible model combinations fail without substituted numbers.",
      },
    ],
  },
];

const researchAreas = [
  {
    area: "Architecture-aware compilation",
    reference: "Qiskit Target abstractions and QCE's FTarget model.",
    contribution: "Keeps gate availability, coupling, compiler weights, and architecture labels in one inspectable object.",
    influence: "target_service.py, target_creation/target.py, qiskit_ftarget.py.",
  },
  {
    area: "Routing and topology",
    reference: "Heavy-hex, heavy-square, grid, and modular architecture references used by the preset library.",
    contribution: "Shapes the coupling maps and the topology-validation checks used before comparing compiler output.",
    influence: "hardware/architecture_presets.py, pandora_router.py, pandora_topology.py.",
  },
  {
    area: "Fault-tolerant resource estimation",
    reference: "Surface-code overhead models and resource-estimation methodology.",
    contribution: "Connects logical operations to distance, cycles, physical-qubit overhead, and runtime estimates.",
    influence: "microsoft_qre.py, qre_trace_adapter.py, physical_qdk_adapter.py, estimation_context.py, run_export.py.",
  },
  {
    area: "Intermediate representations",
    reference: "Compiler-to-estimator separation patterns used in quantum toolchains.",
    contribution: "Prevents the estimator from depending directly on one compiler's private circuit object shape.",
    influence: "IR/logical_ir.py and estimator adapters.",
  },
  {
    area: "Benchmarking methodology",
    reference: "Circuit-benchmark workflows for comparing architecture-dependent compilation and estimation assumptions.",
    contribution: "Keeps source circuit, compiler path, target profile, warnings, and export metadata together for reproducible runs.",
    influence: "transpilation_service.py, run_export.py, frontend results views.",
  },
];

const glossaryGroups = [
  {
    group: "Circuit terms",
    terms: [
      ["OpenQASM", "The text circuit format accepted by the intake stage."],
      ["Qiskit circuit", "The common in-memory circuit representation used between intake, compilation, and preview."],
      ["Barrier", "A scheduling marker from the source circuit; it should not be treated as a physical multi-qubit operation during routing."],
    ],
  },
  {
    group: "Compiler terms",
    terms: [
      ["Compiler backend", "The service that transforms the input circuit into a target-compatible compiled circuit."],
      ["Fallback", "A deliberate switch to Qiskit when an optional compiler cannot complete or validate safely."],
      ["Compiler weight", "A relative preference or cost value used when judging gate choices in a target profile."],
    ],
  },
  {
    group: "Architecture terms",
    terms: [
      ["FTarget", "QCE's target object for supported gates, physical profile, coupling map, and architecture metadata."],
      ["Physical profile", "The gate timing and error-rate assumptions sent to Microsoft QRE after compilation."],
      ["Routing preference", "A target-level hint used to describe which gates or paths are preferred during compilation."],
    ],
  },
  {
    group: "Routing terms",
    terms: [
      ["Coupling map", "The graph of physical qubit connections that two-qubit operations must respect."],
      ["Manhattan radius", "For tiled layouts, the maximum row-plus-column distance used to connect qubits inside a tile. It is not a guaranteed neighbor count."],
      ["SWAP legalization", "The process of replacing or routing non-adjacent interactions so the circuit respects topology."],
      ["Topology validation", "A structural check that compiled two-qubit operations match the selected architecture graph."],
    ],
  },
  {
    group: "Fault-tolerance terms",
    terms: [
      ["Surface code", "The QEC model used to translate logical operations into physical-resource overhead."],
      ["Logical failure probability", "The target failure budget used by the estimator when sizing or evaluating QEC assumptions."],
      ["Code distance", "The surface-code distance parameter controlling protection level and overhead."],
    ],
  },
  {
    group: "Estimator outputs",
    terms: [
      ["rQOPS", "A metric from the deprecated estimator interface. The current qdk.qre API does not provide it, so QCE reports it as unavailable."],
      ["Logical IR", "QCE's compiler-neutral operation list passed into resource-estimation services."],
      ["Physical qubits", "The estimated physical-qubit footprint after applying the selected QEC model."],
    ],
  },
];

export function DocsPage() {
  const [activeTopic, setActiveTopic] = useState<DocTopic>("docs-top");

  function showTopic(topic: DocTopic) {
    setActiveTopic(topic);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <main className="guide-shell docs-shell">
      <div className="docs-layout">
        <aside className="docs-sidebar" aria-label="Documentation topics">
          <strong>Docs topics</strong>
          <nav>
            {docTopics.map(([id, label]) => (
              <button
                type="button"
                className={activeTopic === id ? "is-active" : undefined}
                aria-current={activeTopic === id ? "page" : undefined}
                onClick={() => showTopic(id)}
                key={id}
              >
                {label}
              </button>
            ))}
          </nav>
        </aside>

        <div className="docs-content">
          <section className={`docs-section-card docs-hero-card ${activeTopic === "docs-top" ? "is-active" : ""}`} id="docs-top">
            <h1>QCE architecture overview</h1>
            <div className="docs-prose">
              <p>
                QCE connects multiple open-source quantum tools through one backend workflow.
                Qiskit is the common circuit layer for intake and compilation. Logical IR then forms the explicit boundary between the compiler and Microsoft QRE.
              </p>
            </div>
            <div className="docs-overview-block">
              <h2>From circuit input to export</h2>
              <div className="docs-architecture-flow" aria-label="QCE backend workflow">
                {architectureSteps.map((step, index) => (
                  <div className="docs-flow-item" key={step}>
                    <span>{step}</span>
                    {index < architectureSteps.length - 1 ? <i aria-hidden="true" /> : null}
                  </div>
                ))}
              </div>
              <p className="docs-muted">
                The interface collects the circuit and run settings. Backend services compile the circuit into Logical IR, estimate its resources, and prepare the results for export.
              </p>
            </div>
            <div className="docs-actions">
              <a
                className="docs-link-button"
                href="https://github.com/adityar0407/quantum-circuit-evaluator"
                target="_blank"
                rel="noreferrer"
              >
                View GitHub repository
              </a>
              <button type="button" className="secondary" onClick={() => showTopic("docs-glossary")}>
                Browse glossary
              </button>
            </div>
          </section>

          <section className={`docs-section-card ${activeTopic === "docs-integrations" ? "is-active" : ""}`} id="docs-integrations">
            <h2>How external tools connect</h2>
            <div className="docs-grid two-column">
              {integrations.map((integration) => (
                <article className="docs-detail-card" key={integration.name}>
                  <h3>{integration.name}</h3>
                  <dl>
                    <div>
                      <dt>Used for</dt>
                      <dd>{integration.tool}</dd>
                    </div>
                    <div>
                      <dt>QCE sends</dt>
                      <dd>{integration.sends}</dd>
                    </div>
                    <div>
                      <dt>QCE receives</dt>
                      <dd>{integration.receives}</dd>
                    </div>
                    <div>
                      <dt>Adapter</dt>
                      <dd>{integration.adapter}</dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
          </section>

          <section className={`docs-section-card ${activeTopic === "docs-estimator-assumptions" ? "is-active" : ""}`} id="docs-estimator-assumptions">
            <h2>Why Stage 2 and Stage 3 both ask about hardware</h2>
            <div className="docs-prose">
              <p>
                Stage 2 defines where gates can run and how the compiler routes them. Stage 3 supplies the error rates and operation times used to estimate the compiled circuit's cost. These settings are separate because two devices can share a layout while having different performance.
              </p>
              <p>
                <strong>Example:</strong> In Stage 2, you can select a heavy-hex layout so the compiler respects its allowed qubit connections. In Stage 3, you can enter a two-qubit error rate and gate time measured from a particular device. The layout controls compilation; the measured values control the estimate.
              </p>
              <p>
                <strong>Hardware type</strong> selects the Microsoft QRE physical gate, error, and timing model. It does not change the architecture selected in Stage 2.
              </p>
              <p>
                <strong>Recommended values</strong> are QCE's included starting values. They are useful for exploration, not a claim about a specific physical device. Choose custom values when reproducing a paper, using calibration data, or testing a specific assumption.
              </p>
              <p>
                <strong>Recommended error correction does not fix the code distance.</strong> QCE asks QDK to evaluate its supported odd distances and selects the smallest physical-qubit result that satisfies the target failure probability. The model-specific fields appear only in advanced mode.
              </p>
              <p>
                <strong>Code-cycle time override</strong> replaces the QDK surface-code model's calculated syndrome-cycle duration with a value in nanoseconds. Leave it blank unless a controlled experiment requires that override.
              </p>
              <p>
                <strong>Tiled-layout dimensions multiply.</strong> A layout with one tile, <code>n=5</code>, and <code>m=5</code> contains 25 target qubits. It is not a five-qubit target. The <code>k_intra</code> value is a Manhattan-distance radius, not a promise that each qubit has that many neighbors.
              </p>
              <p>
                <strong>Target width and estimator width can differ.</strong> The compiler may route a small circuit on a larger target. Before estimation, QCE removes only qubit wires untouched by every compiled operation and records the complete old-to-new mapping in the run export. Operated, reset, and measured ancillas are retained.
              </p>
              <p>
                <strong>Estimation fails closed.</strong> If QDK is missing, a remote operation has unimplemented link costs, or the selected QEC/factory combination is infeasible, QCE returns an error instead of a local approximation. Successful results show the QDK version, API, and “no fallback” execution status.
              </p>
            </div>
            <h3>Frontend-to-backend values</h3>
            <div className="docs-term-table" aria-label="Frontend labels and backend values">
              <div><strong>Frontend label</strong><strong>Backend value</strong></div>
              <div><span>Recommended values</span><code>built_in</code></div>
              <div><span>Enter my own values</span><code>custom</code></div>
              <div><span>Standard quantum hardware</span><code>gate_based</code></div>
              <div><span>Neutral-atom hardware</span><code>neutral_atom</code></div>
              <div><span>Code-cycle time override (ns)</span><code>code_cycle_override</code></div>
            </div>
          </section>

          <section className={`docs-section-card ${activeTopic === "docs-backend" ? "is-active" : ""}`} id="docs-backend">
            <h2>Backend reference</h2>
            <div className="docs-section-intro">
              <h3>API routes</h3>
              <p className="docs-muted">The frontend uses these routes to validate circuits, preview architectures, run compilation, and load supported options.</p>
            </div>
            <div className="docs-route-list">
              {routeFlows.map((flow) => (
                <article className="docs-route-card" key={flow.route}>
                  <code>{flow.route}</code>
                  <strong>{flow.service}</strong>
                  <p>{flow.data}</p>
                </article>
              ))}
            </div>
            <div className="docs-section-intro docs-section-divider">
              <h3>Internal services</h3>
              <p className="docs-muted">These functions carry a run from circuit parsing through compilation and resource estimation.</p>
            </div>
            <div className="docs-function-list">
              {functionGroups.map((group) => (
                <article className="docs-function-group" key={group.module}>
                  <h3>{group.module}</h3>
                  {group.functions.map((fn) => (
                    <div className="docs-function-card" key={fn.name}>
                      <code>{fn.name}</code>
                      <p>{fn.purpose}</p>
                      <dl>
                        <div>
                          <dt>Inputs</dt>
                          <dd>{fn.inputs}</dd>
                        </div>
                        <div>
                          <dt>Output</dt>
                          <dd>{fn.output}</dd>
                        </div>
                        <div>
                          <dt>Used by</dt>
                          <dd>{fn.usedBy}</dd>
                        </div>
                        <div>
                          <dt>Assumption</dt>
                          <dd>{fn.assumptions}</dd>
                        </div>
                      </dl>
                    </div>
                  ))}
                </article>
              ))}
            </div>
          </section>

          <section className={`docs-section-card ${activeTopic === "docs-research" ? "is-active" : ""}`} id="docs-research">
            <h2>What influenced the implementation</h2>
            <div className="docs-grid two-column">
              {researchAreas.map((item) => (
                <article className="docs-detail-card" key={item.area}>
                  <h3>{item.area}</h3>
                  <p><strong>Reference:</strong> {item.reference}</p>
                  <p><strong>What it contributes:</strong> {item.contribution}</p>
                  <p><strong>How it influenced QCE:</strong> {item.influence}</p>
                </article>
              ))}
            </div>
          </section>

          <section className={`docs-section-card ${activeTopic === "docs-glossary" ? "is-active" : ""}`} id="docs-glossary">
            <h2>Terms used across QCE</h2>
            <div className="docs-grid two-column">
              {glossaryGroups.map((group) => (
                <article className="docs-glossary-card" key={group.group}>
                  <h3>{group.group}</h3>
                  <dl>
                    {group.terms.map(([term, definition]) => (
                      <div key={term}>
                        <dt>{term}</dt>
                        <dd>{definition}</dd>
                      </div>
                    ))}
                  </dl>
                </article>
              ))}
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
