import { ArrowRight, BarChart3, Cpu, PanelsTopLeft, Shield, TerminalSquare } from "lucide-react";
import { useEffect } from "react";
import { SectionLabel } from "../components/tool/ToolPrimitives";

type StageCard = {
  eyebrow: string;
  title: string;
  summary: string;
  variant: "intake" | "mapping" | "estimation";
  active?: boolean;
  icon: typeof PanelsTopLeft;
};

const stageCards: StageCard[] = [
  {
    eyebrow: "Stage one",
    title: "Circuit Intake",
    summary: "Import the circuit, inspect the instruction mix, and establish a clean baseline before hardware mapping begins.",
    variant: "intake",
    icon: PanelsTopLeft,
  },
  {
    eyebrow: "Current focus",
    title: "Architecture Mapping",
    summary: "Map the circuit onto the selected hardware topology and compiler path while enforcing connectivity, routing, and modality constraints.",
    variant: "mapping",
    active: true,
    icon: Cpu,
  },
  {
    eyebrow: "Stage three",
    title: "Resource Estimation",
    summary: "Translate the compiled result into fault-tolerant overhead, logical-qubit counts, runtime, and QEC-driven cost signals.",
    variant: "estimation",
    icon: BarChart3,
  },
];

export function GuidePage({ section }: { section?: string }) {
  useEffect(() => {
    if (!section) return;
    const heading = document.getElementById(section);
    heading?.focus({ preventScroll: true });
    heading?.scrollIntoView();
  }, [section]);

  return (
    <main className="guide-shell">
      <section className="guide-overview-header">
        <SectionLabel>Quick Start Guide</SectionLabel>
        <h1>A Brief Overview</h1>
        <p>
          Understand the three main stages in the workflow before configuring architectures, compilers, and estimation profiles.
        </p>
      </section>

      <section className="guide-stage-grid">
        {stageCards.map((card) => {
          const Icon = card.icon;
          return (
            <article
              key={card.title}
              className={`guide-stage-card ${card.active ? "is-active" : ""}`}
            >
              <div className="guide-stage-card-header">
                <div className={`guide-stage-icon ${card.active ? "is-active" : ""}`}>
                  <Icon aria-hidden="true" />
                </div>
                <span>{card.eyebrow}</span>
              </div>
              <h2>{card.title}</h2>
              <p>{card.summary}</p>
              <div className={`guide-stage-diagram ${card.variant}`}>
                {card.variant === "intake" ? (
                  <div className="guide-diagram-lines" aria-hidden="true">
                    <div><span /><i /></div>
                    <div><span /><i className="is-bright" /></div>
                    <div><span /><i /></div>
                  </div>
                ) : null}
                {card.variant === "mapping" ? (
                  <div className="guide-diagram-nodes" aria-hidden="true">
                    <div className="node small"><span /></div>
                    <i />
                    <div className="node large"><span /></div>
                    <i />
                    <div className="node small muted"><span /></div>
                  </div>
                ) : null}
                {card.variant === "estimation" ? (
                  <div className="guide-diagram-bars" aria-hidden="true">
                    <span />
                    <span />
                    <span className="highlight" />
                    <span />
                    <span />
                  </div>
                ) : null}
              </div>
            </article>
          );
        })}
      </section>

      <section className="guide-tool-reference" aria-labelledby="compiler-selection">
        <h2 id="compiler-selection" tabIndex={-1}>Compilers</h2>
        <p>In Architecture, choose the compiler and the logical graph it routes on. Auto currently selects Qiskit FTarget.</p>
        <article className="guide-stage-card">
          <h3 id="qiskit-ftarget" tabIndex={-1}>Qiskit FTarget</h3>
          <p>
            QCE builds a Qiskit Target from your allowed gates and coupling map, then runs Qiskit’s preset pass manager
            at optimization level 3. The compiled gates and their qubit assignments are the input to resource estimation.
            Results distinguishes SWAPs observed during routing from the gates that remain after optimization.
          </p>
          <a href="https://quantum.cloud.ibm.com/docs/en/qiskit/transpiler-stages">IBM Qiskit transpiler documentation</a>
        </article>
        <article className="guide-stage-card">
          <h3 id="pandora" tabIndex={-1}>Pandora</h3>
          <p>
            QCE normalizes the circuit to the target gate basis and routes it on supported tiled, heavy-hex, and heavy-square layouts.
            It then uses Pandora for circuit translation and optional database-backed rewrites. PostgreSQL enables the rewrites.
            Use Qiskit FTarget for custom logical coupling maps.
          </p>
          <a href="https://github.com/ioanamoflic/pandora">Pandora source and setup</a>
        </article>
        <a href="#architecture">Back to Architecture</a>
      </section>

      <section className="guide-tool-reference" aria-labelledby="microsoft-qre">
        <h2 id="microsoft-qre" tabIndex={-1}>Microsoft Quantum Resource Estimator</h2>
        <p>
          QCE converts the compiled circuit to a QDK trace and removes idle wires from the estimator input.
          It runs QDK’s PSSPC and lattice-surgery transforms, then estimates physical qubits and runtime for the
          chosen hardware and error-correction profiles. The coupling map affects the estimate through the compiled
          gates. Estimates requiring remote links are currently unavailable.
        </p>
        <a href="https://learn.microsoft.com/en-us/azure/quantum/qre-estimation-results">Microsoft QDK resource estimation documentation</a>
        <a href="#estimation">Back to Estimation</a>
      </section>

      <section className="guide-tool-reference" aria-labelledby="hardware-profiles">
        <h2 id="hardware-profiles" tabIndex={-1}>Hardware profiles</h2>
        <p>Hardware profiles supply physical error rates and operation times to QDK. Start with the recommended values or enter your own measurements.</p>
        <article className="guide-stage-card">
          <h3 id="hardware-profiles-gate-based" tabIndex={-1}>Gate-based</h3>
          <p>Uses QDK’s GateBased model with surface-code error correction. QCE takes the largest of the configured operation error rates for the model’s combined error parameter.</p>
        </article>
        <article className="guide-stage-card">
          <h3 id="hardware-profiles-neutral-atom" tabIndex={-1}>Neutral atom</h3>
          <p>Uses QDK’s NeutralAtom model with separate gate and measurement values. It supports the standard surface-code model and the low-movement variant.</p>
        </article>
        <a href="https://learn.microsoft.com/en-us/azure/quantum/qre-estimation-results#build-a-hardware-architecture-model">Microsoft’s hardware model example</a>
        <a href="#estimation">Back to Estimation</a>
      </section>

      <section className="guide-cta-card">
        <div>
          <h2>Ready to begin your analysis?</h2>
          <p>Open the tool workflow and move through circuit setup, architecture mapping, and estimation one stage at a time.</p>
        </div>
        <div className="guide-cta-actions">
          <button type="button" onClick={() => (window.location.hash = "tool")}>
            Initialize pipeline
            <ArrowRight aria-hidden="true" />
          </button>
        </div>
      </section>

      <section className="guide-signal-row">
        <article className="guide-signal-card">
          <TerminalSquare aria-hidden="true" />
          <div>
            <h3>CLI integration</h3>
            <p>Use the same staged evaluator flow in local automation and reproducible research runs.</p>
          </div>
        </article>
        <article className="guide-signal-card">
          <Shield aria-hidden="true" />
          <div>
            <h3>Separated run artifacts</h3>
            <p>Compiled artifacts and estimation payloads stay distinct from the presentation layer so runs remain traceable.</p>
          </div>
        </article>
      </section>
    </main>
  );
}
