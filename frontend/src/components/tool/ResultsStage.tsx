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

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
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
  const physicalLayerAssessment = asRecord(metrics.physical_layer_assessment);
  const physicalDevice = asRecord(physicalLayerAssessment.device);
  const physicalProgram = asRecord(physicalLayerAssessment.program);
  const physicalEstimator = asRecord(physicalLayerAssessment.estimator);
  const hasPhysicalLayerAssessment = Object.keys(physicalLayerAssessment).length > 0;
  const physicalLayerFits = physicalLayerAssessment.status === "fits";
  const physicalLayerDistanceMismatch = physicalLayerAssessment.status === "distance_mismatch";
  const physicalCountIsFloor = physicalDevice.count_scope === "data_patch_floor";
  const deviceDistance = physicalDevice.code_distance;
  const estimatorDistanceMatches = physicalEstimator.matches_device_code_distance;
  const compilation = asRecord(reproducibleExport.compilation);
  const placement = asRecord(compilation.placement_routing);
  const routingStage = asRecord(placement.routing_stage);
  const traceInput = asRecord(reproducibleExport.qre_input);
  const traceSummary = asRecord(traceInput.trace_operation_summary);
  const qdkGateCounts = traceSummary.instruction_counts as Record<string, number> | undefined;
  const pandoraArtifacts = asRecord(runResult.artifacts);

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
        <span>
          Microsoft QRE calculated the resource requirements for this circuit.
          {!hasPhysicalLayerAssessment && estimatorSucceeded
            ? " This target has no modeled physical capacity for a fit check."
            : ""}
        </span>
      </div>

      {runResult.compiler === "pandora" ? (
        <div className={`estimator-status${pandoraArtifacts.database_enabled ? "" : " estimator-status-neutral"}`}>
          <strong>{pandoraArtifacts.database_enabled ? "Pandora database rewrites ran" : "Pandora translation only"}</strong>
          {!pandoraArtifacts.database_enabled ? (
            <span>{String(pandoraArtifacts.database_error ?? pandoraArtifacts.database_skipped_reason ?? "PostgreSQL rewrites were unavailable for this run.")}</span>
          ) : null}
        </div>
      ) : null}

      {hasPhysicalLayerAssessment ? (
        <PanelCard
          title={
            physicalCountIsFloor
              ? "Estimate and preset data-patch floor"
              : physicalLayerDistanceMismatch
              ? "Capacity is available, but the code distances do not match"
              : physicalLayerFits
                ? "The selected machine has enough physical capacity"
                : "The selected machine does not have enough physical capacity"
          }
          description={String(physicalLayerAssessment.verdict ?? "Physical-layer capacity was evaluated for this run.")}
          actions={(
            physicalCountIsFloor ? null : <span className={`support-status-chip ${physicalLayerDistanceMismatch ? "status-approximate" : physicalLayerFits ? "" : "status-unsupported"}`.trim()}>
              {physicalLayerDistanceMismatch ? "Distance mismatch" : physicalLayerFits ? "Fits" : "Does not fit"}
            </span>
          )}
          className="physical-capacity-card"
        >
          <dl className="physical-accounting-grid">
            <div>
              <dt>{physicalCountIsFloor ? "Physical data-patch floor" : "Physical qubits available"}</dt>
              <dd>{formatNumber(physicalDevice.physical_qubit_count)}</dd>
            </div>
            <div>
              <dt>{physicalCountIsFloor ? "Modeled logical patches" : "Logical capacity"} at d={formatNumber(deviceDistance)}</dt>
              <dd>{formatNumber(physicalDevice.logical_qubits_available)}</dd>
            </div>
            <div>
              <dt>Program logical width</dt>
              <dd>{formatNumber(physicalProgram.logical_qubits_required)}</dd>
            </div>
            <div>
              <dt>Full QRE requirement</dt>
              <dd>{formatNumber(physicalEstimator.physical_qubits_required)}</dd>
            </div>
          </dl>
          <p className="physical-accounting-note">
            The logical-capacity value prices data patches with the preset&apos;s cited {formatNumber(physicalDevice.physical_qubits_per_logical)}-physical-qubit footprint.
            The QRE total is broader and may include routing space, ancillas, and magic-state factories.
          </p>
          {estimatorDistanceMatches === false ? (
            <p className="physical-accounting-distance-note">
              Distance check: this device preset is documented at d={formatNumber(deviceDistance)}, while QRE selected d={formatNumber(physicalEstimator.selected_code_distance)}.
            </p>
          ) : null}
        </PanelCard>
      ) : null}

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
            {typeof routingStage.explicit_swap_count === "number" ? (
              <SurfaceMetric label="SWAPs after SABRE" value={formatNumber(routingStage.explicit_swap_count)} />
            ) : null}
            {typeof placement.router_inserted_swaps === "number" ? (
              <SurfaceMetric label="SWAPs inserted by Pandora" value={formatNumber(placement.router_inserted_swaps)} />
            ) : null}
          </div>
          {compiledCircuitPreview?.diagram ? <pre className="circuit-preview">{compiledCircuitPreview.diagram}</pre> : null}
          <div className="subsection-block"><h4>Original operations</h4><OperationList counts={runResult.original.operation_counts} /></div>
          <div className="subsection-block"><h4>Compiled operations</h4><OperationList counts={runResult.transpiled.operation_counts} /></div>
          {qdkGateCounts ? (
            <div className="subsection-block">
              <h4>QDK input operations</h4>
              <OperationList counts={qdkGateCounts} />
            </div>
          ) : null}
        </div>
      </details>

      <p className="results-export-note">
        Need implementation details for reproducibility? The exported run data includes the full compiler, architecture, and estimator record without crowding this page.
      </p>
    </section>
  );
}
