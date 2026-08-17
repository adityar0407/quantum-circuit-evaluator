import { FileUp, Play } from "lucide-react";
import type { CircuitPreview, CompilerBackend, TranspileResponse } from "../../api/types";
import { PanelCard, SectionLabel, SurfaceMetric } from "./ToolPrimitives";

function formatNumber(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Unavailable";
  if (typeof value !== "number") return typeof value === "boolean" ? (value ? "Yes" : "No") : String(value);
  if (value === 0) return "0";
  if (Math.abs(value) < 0.001 || Math.abs(value) >= 10000) return value.toExponential(3);
  return value.toLocaleString(undefined, { maximumSignificantDigits: 6 });
}

function formatDuration(value: unknown): string {
  if (typeof value !== "number") return formatNumber(value);
  if (value >= 1e9) return `${(value / 1e9).toFixed(2)} s`;
  if (value >= 1e6) return `${(value / 1e6).toFixed(2)} ms`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(2)} us`;
  return `${formatNumber(value)} ns`;
}

function formatRuntime(metrics: Record<string, unknown>): string {
  return metrics.estimated_runtime_seconds !== undefined
    ? `${formatNumber(metrics.estimated_runtime_seconds)} s`
    : formatDuration(metrics.runtime);
}

function OperationList({ counts }: { counts?: Record<string, number> }) {
  const entries = Object.entries(counts ?? {});
  if (!entries.length) return <div className="chip-list-empty">No operations available</div>;
  return (
    <div className="chip-list">
      {entries.map(([name, count]) => <span key={name}>{name}<strong>{count}</strong></span>)}
    </div>
  );
}

const compilerLabels: Record<CompilerBackend, string> = {
  auto: "Automatic",
  qiskit_ftarget: "Qiskit",
  pandora: "Pandora",
};

export function ResultsStage({
  runResult,
  metrics,
  qreExecution,
  reproducibleExport,
  interpretation,
  status,
  compiledCircuitPreview,
  onRun,
  onDownloadRunExport,
}: {
  runResult?: TranspileResponse;
  metrics: Record<string, unknown>;
  qreExecution: Record<string, unknown>;
  reproducibleExport: Record<string, unknown>;
  interpretation: {
    headline: string;
    summary: string;
    bottleneck: string;
    nextStep: string;
    assumption: string;
  };
  status: "idle" | "loading" | "ready" | "error";
  compiledCircuitPreview?: CircuitPreview;
  onRun: () => void;
  onDownloadRunExport: () => void;
}) {
  if (!runResult) {
    return (
      <section id="results" className="workspace-section">
        <div className="section-header">
          <div>
            <SectionLabel>Stage 4</SectionLabel>
            <h2>Results</h2>
            <p className="section-copy">Run the evaluation to see the hardware required and estimated runtime.</p>
          </div>
          <div className="section-actions">
            <button type="button" onClick={onRun} disabled={status === "loading"}><Play aria-hidden="true" /> Run evaluation</button>
          </div>
        </div>
      </section>
    );
  }

  const compilerName = compilerLabels[runResult.compiler as CompilerBackend] ?? runResult.compiler;
  const estimatorSucceeded = qreExecution.status === "succeeded";

  return (
    <section id="results" className="workspace-section results-stage">
      <div className="section-header">
        <div>
          <SectionLabel>Stage 4</SectionLabel>
          <h2>Evaluation results</h2>
          <p className="section-copy">The estimated quantum hardware needed to run this circuit.</p>
        </div>
        <div className="section-actions">
          <button type="button" className="secondary" onClick={onDownloadRunExport} disabled={Object.keys(reproducibleExport).length === 0}>
            <FileUp aria-hidden="true" /> Export run data
          </button>
          <button type="button" onClick={onRun} disabled={status === "loading"}><Play aria-hidden="true" /> Run again</button>
        </div>
      </div>

      <div className="summary-strip metric-board results-metrics">
        <SurfaceMetric label="Physical qubits required" value={formatNumber(metrics.physical_qubits ?? metrics.total_physical_qubits)} tone="emphasis" />
        <SurfaceMetric label="Estimated quantum runtime" value={formatRuntime(metrics)} tone="emphasis" />
        <SurfaceMetric label="Error-correction distance" value={formatNumber(metrics.selected_code_distance)} />
        <SurfaceMetric label="Compiler used" value={compilerName} tone="signal" />
      </div>

      <div className={estimatorSucceeded ? "estimator-status" : "estimator-status estimator-status-neutral"}>
        <strong>{estimatorSucceeded ? "Estimate completed" : "Estimate returned"}</strong>
        <span>Microsoft QRE calculated these quantum-computer requirements locally. It did not consume quantum hardware to perform the calculation.</span>
      </div>

      <PanelCard label="What this means" title={interpretation.headline} description={interpretation.summary} className="results-interpretation">
        <div className="results-guidance">
          <div><h4>Largest constraint</h4><p>{interpretation.bottleneck}</p></div>
          <div><h4>What to try next</h4><p>{interpretation.nextStep}</p></div>
          <div><h4>Most sensitive assumption</h4><p>{interpretation.assumption}</p></div>
        </div>
      </PanelCard>

      <details className="results-details">
        <summary>Inspect compiled circuit</summary>
        <div className="results-details-content">
          <div className="summary-strip compact-summary">
            <SurfaceMetric label="Original depth" value={formatNumber(runResult.original.depth)} />
            <SurfaceMetric label="Compiled depth" value={formatNumber(runResult.transpiled.depth)} />
            <SurfaceMetric label="Compiled operations" value={formatNumber(runResult.transpiled.gate_count)} />
          </div>
          {compiledCircuitPreview?.diagram ? <pre className="circuit-preview">{compiledCircuitPreview.diagram}</pre> : null}
          <div className="subsection-block"><h4>Operation counts</h4><OperationList counts={runResult.transpiled.operation_counts} /></div>
        </div>
      </details>

      <p className="results-export-note">
        Need implementation details for reproducibility? The exported run data includes the full compiler, architecture, and estimator record without crowding this page.
      </p>
    </section>
  );
}
