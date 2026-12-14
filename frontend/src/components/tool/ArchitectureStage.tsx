import { ArrowRight, RefreshCw, Settings2 } from "lucide-react";
import { useState } from "react";
import type { ArchitecturePreset, CompilerBackend, CouplingMapInput, TargetConfig, TargetPreview } from "../../api/types";
import type { ModalityKey, ModalitySettings } from "../../state/defaults";
import { modalityPresets } from "../../state/defaults";
import { PanelCard, SectionLabel, SurfaceMetric } from "./ToolPrimitives";
import { DocumentedSelect } from "./DocumentedSelect";

type GateGroup = "sq_gates" | "two_q_gates" | "inter_device_gates";

function NumericField({
  label,
  value,
  min = 1,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min?: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type="number" min={min} step={step} value={value} onChange={(event) => onChange(Number(event.target.value) || min)} />
    </label>
  );
}

function AssumptionField({
  label,
  value,
  step = "any",
  min,
  onChange,
}: {
  label: string;
  value: unknown;
  step?: string;
  min?: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type="number" min={min} step={step} value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function SupportStatusChip({ status }: { status: string }) {
  const tone = status === "unsupported" ? "unsupported" : status === "approximate" ? "approximate" : "supported";
  return <span className={`support-status-chip status-${tone}`}>{status.replace(/_/g, " ")}</span>;
}

function OperationList({ items }: { items: string[] }) {
  if (!items.length) {
    return <div className="chip-list-empty">No operation metadata loaded</div>;
  }

  return (
    <div className="chip-list">
      {items.map((name) => (
        <span key={name}>{name}</span>
      ))}
    </div>
  );
}

function formatNumber(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "Unavailable";
  }
  if (typeof value !== "number") {
    return String(value);
  }
  if (value === 0) {
    return "0";
  }
  if (Math.abs(value) < 0.001 || Math.abs(value) >= 10000) {
    return value.toExponential(3);
  }
  return value.toLocaleString(undefined, { maximumSignificantDigits: 6 });
}

function asNumber(value: unknown, fallback = 0): number {
  const next = Number(value);
  return Number.isFinite(next) ? next : fallback;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

function parseCouplingMap(text: string, label: string): CouplingMapInput {
  const { qubit_count, coupling_map, source } = asRecord(JSON.parse(text));
  if (typeof qubit_count !== "number" || !Number.isSafeInteger(qubit_count) || qubit_count < 1) {
    throw new Error(`${label} needs a positive integer qubit_count.`);
  }
  if (!Array.isArray(coupling_map) || coupling_map.some((edge) =>
    !Array.isArray(edge) || edge.length !== 2 || edge[0] === edge[1]
    || edge.some((node) => !Number.isSafeInteger(node) || node < 0 || node >= qubit_count)
  )) {
    throw new Error(`${label} needs directed pairs of distinct qubit indices within qubit_count.`);
  }
  if (source !== undefined && (typeof source !== "string" || !source.trim())) {
    throw new Error(`${label} source must be a nonempty string.`);
  }
  return { qubit_count, coupling_map, source };
}

function CouplingMapInputs({ config, onApply }: {
  config: TargetConfig;
  onApply: (config: TargetConfig) => void;
}) {
  const [logicalText, setLogicalText] = useState(() => config.topology.type === "custom_coupling_map"
    ? JSON.stringify({ qubit_count: config.topology.num_qubits, coupling_map: config.topology.coupling_map }, null, 2)
    : "");
  const [physicalText, setPhysicalText] = useState(() => config.physical_device
    ? JSON.stringify(config.physical_device, null, 2)
    : "");
  const [error, setError] = useState("");

  function applyMaps() {
    try {
      const logical = logicalText.trim() ? parseCouplingMap(logicalText, "Logical map") : undefined;
      const physical = physicalText.trim() ? parseCouplingMap(physicalText, "Physical map") : undefined;
      onApply({
        ...config,
        topology: logical ? {
          type: "custom_coupling_map",
          num_qubits: logical.qubit_count,
          coupling_map: logical.coupling_map,
        } : config.topology,
        topology_metadata: logical ? undefined : config.topology_metadata,
        physical_device: physical,
      });
      setError("");
    } catch (error) {
      setError(error instanceof SyntaxError ? "Enter valid JSON for each map." : (error as Error).message);
    }
  }

  return (
    <div className="subsection-block">
      <h4>Custom coupling maps</h4>
      <p className="field-hint">
        Enter JSON with a qubit_count and a coupling_map of directed pairs. Include both directions if needed.
      </p>
      <div className="form-grid">
        <label className="field">
          <span>Logical patch adjacency</span>
          <textarea rows={4} value={logicalText} onChange={(event) => setLogicalText(event.target.value)}
            placeholder={'{"qubit_count": 2, "coupling_map": [[0, 1], [1, 0]]}'} />
        </label>
        <label className="field">
          <span>Physical device map (reference)</span>
          <textarea rows={4} value={physicalText} onChange={(event) => setPhysicalText(event.target.value)}
            placeholder={'{"qubit_count": 4, "coupling_map": [[0, 1]], "source": "Device specification"}'} />
        </label>
      </div>
      <p className="field-hint">Only the logical map controls routing. A blank logical field keeps the current layout.</p>
      <button type="button" className="secondary" onClick={applyMaps}>Apply coupling maps</button>
      {error ? <p className="field-hint" role="alert">{error}</p> : null}
    </div>
  );
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : [];
}

function humanizeKey(key: string): string {
  return key
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function friendlyImplementedAs(value: string): string {
  const labels: Record<string, string> = {
    tiled_k_nearest: "Nearest-neighbor tile layout",
    heavy_hex: "Heavy-hex coupling graph",
    heavy_square: "Heavy-square coupling graph",
    custom_coupling_map: "Custom logical coupling map",
    unsupported: "Reference only",
  };
  return labels[value] ?? humanizeKey(value);
}

function friendlyHardwareModel(key: string): string {
  return key === "neutral_atom" ? "Neutral-atom hardware model" : "Gate-based hardware model";
}

function getProfileGroup(config: TargetConfig, group: GateGroup): Record<string, Record<string, number>> {
  return (config.profile[group] ?? {}) as Record<string, Record<string, number>>;
}

function cloneConfig(config: TargetConfig): TargetConfig {
  return JSON.parse(JSON.stringify(config)) as TargetConfig;
}

function GateTable({
  title,
  group,
  config,
  onChange,
}: {
  title: string;
  group: GateGroup;
  config: TargetConfig;
  onChange: (config: TargetConfig) => void;
}) {
  const gates = getProfileGroup(config, group);
  const entries = Object.entries(gates);
  const fields = group === "sq_gates" ? ["logical_weight", "logical_preference"] : ["logical_weight", "routing_preference"];
  const fieldLabels: Record<string, string> = {
    logical_weight: "Relative cost",
    logical_preference: "Selection priority",
    routing_preference: "Routing priority",
  };

  function updateGate(gateName: string, field: string, value: number) {
    const next = cloneConfig(config);
    const nextGroup = getProfileGroup(next, group);
    nextGroup[gateName][field] = value;
    next.profile[group] = nextGroup;
    onChange(next);
  }

  return (
    <section className="gate-card">
      <SectionLabel>{title}</SectionLabel>
      <div className="gate-table">
        <div className="gate-row header">
          <span>Gate</span>
          {fields.map((field) => (
            <span key={field}>{fieldLabels[field] ?? humanizeKey(field)}</span>
          ))}
        </div>
        {entries.map(([gateName, values]) => (
          <div className="gate-row" key={gateName}>
            <span className="gate-name">{gateName}</span>
            {fields.map((field) => (
              <input
                key={field}
                aria-label={`${gateName} ${field}`}
                type="number"
                step="any"
                min="0"
                value={asNumber(values[field])}
                onChange={(event) => updateGate(gateName, field, Number(event.target.value) || 0)}
              />
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}

function TargetGraph({ preview }: { preview?: TargetPreview }) {
  if (!preview || !preview.nodes.length) {
    return <div className="graph-empty">Preview the target to inspect the coupling graph.</div>;
  }

  const fallbackRadius = 120;
  const nodes = preview.nodes.map((node, index) => {
    if (typeof node.x === "number" && typeof node.y === "number") {
      return { ...node, x: node.x, y: node.y };
    }
    const angle = (index / preview.nodes.length) * Math.PI * 2;
    return { ...node, x: Math.cos(angle) * fallbackRadius, y: Math.sin(angle) * fallbackRadius };
  });
  const xs = nodes.map((node) => node.x);
  const ys = nodes.map((node) => node.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const width = Math.max(maxX - minX, 1);
  const height = Math.max(maxY - minY, 1);
  const padding = Math.max(width, height) * 0.12 + 2;
  const nodeById = new Map(nodes.map((node) => [node.id, node]));
  const viewBox = `${minX - padding} ${minY - padding} ${width + padding * 2} ${height + padding * 2}`;

  return (
    <svg className="target-graph" viewBox={viewBox} role="img" aria-label="Target coupling graph">
      {preview.edges.map((edge, index) => {
        const source = nodeById.get(edge.source);
        const target = nodeById.get(edge.target);
        if (!source || !target) {
          return null;
        }
        return (
          <line
            key={`${edge.source}-${edge.target}-${index}`}
            x1={source.x}
            y1={source.y}
            x2={target.x}
            y2={target.y}
            className={edge.local ? "edge-local" : "edge-network"}
          />
        );
      })}
      {nodes.map((node) => (
        <circle key={node.id} cx={node.x} cy={node.y} r="0.95" className={`node block-${node.block % 6}`} />
      ))}
    </svg>
  );
}

export function ArchitectureStage(props: {
  architecturePresets: ArchitecturePreset[];
  selectedArchitectureId: string;
  selectedArchitecture?: ArchitecturePreset;
  selectedModality: ModalityKey;
  inferredModality: ModalityKey;
  modalitySettings: ModalitySettings;
  targetConfig: TargetConfig;
  targetPreview?: TargetPreview;
  circuitQubitCount?: number;
  showAdvancedArchitecture: boolean;
  architectureIsUnsupported: boolean;
  architectureLimitations: string[];
  status: "idle" | "loading" | "ready" | "error";
  compilerBackend: CompilerBackend;
  onSelectCompiler: (compiler: CompilerBackend) => void;
  onApplyArchitecturePreset: (value: string) => void;
  onToggleAdvanced: () => void;
  onHandlePreview: () => void;
  onRun: () => void;
  onUpdateTopology: (key: string, value: string | number) => void;
  onUpdateModalitySetting: (key: string, value: number) => void;
  onSetTargetConfig: (config: TargetConfig) => void;
  onProceed: () => void;
  referenceUrl: (reference: string) => string | null;
  formatReferenceLabel: (reference: string) => string;
}) {
  const {
    architecturePresets,
    selectedArchitectureId,
    selectedArchitecture,
    selectedModality,
    inferredModality,
    modalitySettings,
    targetConfig,
    targetPreview,
    circuitQubitCount,
    showAdvancedArchitecture,
    architectureIsUnsupported,
    architectureLimitations,
    status,
    compilerBackend,
    onSelectCompiler,
    onApplyArchitecturePreset,
    onToggleAdvanced,
    onHandlePreview,
    onRun,
    onUpdateTopology,
    onUpdateModalitySetting,
    onSetTargetConfig,
    onProceed,
    referenceUrl,
    formatReferenceLabel,
  } = props;
  const topology = targetConfig.topology;
  const layoutOverridden = selectedArchitecture && topology.type !== selectedArchitecture.target_config.topology.type;
  const topologyMetadata = asRecord(targetConfig.topology_metadata);
  const topologyLayers = asRecord(targetPreview?.topology_layers);
  const compilerTopologyLayer = asRecord(topologyLayers.compiler);
  const physicalDevice = asRecord(topologyLayers.physical_device);
  const tileRows = asNumber(topology.n_blocks_row, 1);
  const tileColumns = asNumber(topology.n_blocks_col, 1);
  const qubitRows = asNumber(topology.n, 1);
  const qubitColumns = asNumber(topology.m, 1);
  const derivedTiledQubitCount = tileRows * tileColumns * qubitRows * qubitColumns;
  const targetQubitCount = targetPreview?.total_qubits ?? (topology.type === "tiled_k_nearest" ? derivedTiledQubitCount : undefined);
  const compilerNodeSemantics = String(targetPreview?.compiler_node_semantics ?? topologyMetadata.node_semantics ?? "logical_qubit");
  const compilerUsesLogicalPatches = compilerNodeSemantics === "logical_surface_code_patch";
  const targetCountLabel = compilerUsesLogicalPatches ? "Logical patches" : "Logical routing nodes";
  const physicalQubitCount = targetPreview?.physical_qubit_count;
  const physicalFloorUnmodeled = targetPreview !== undefined && physicalQubitCount == null;
  const topologyExplanation = String(compilerTopologyLayer.explanation ?? topologyMetadata.explanation ?? "");

  return (
    <section id="architecture" className="workspace-section">
      <div className="section-header">
        <div>
          <SectionLabel>Stage 2</SectionLabel>
          <h2>Architecture &amp; compiler</h2>
          <p className="section-copy">Select your target hardware topology and compiler-facing logical basis, then preview the architecture graph before moving on.</p>
        </div>
        <div className="section-actions">
          <button type="button" className="secondary" onClick={onHandlePreview} disabled={status === "loading"}>
            <RefreshCw aria-hidden="true" /> Preview target
          </button>
          <button type="button" onClick={onProceed} disabled={architectureIsUnsupported}>
            Proceed to Estimation <ArrowRight aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="tool-grid tool-grid-architecture">
        <div className="stack-column">
          <PanelCard label="Hardware target" title="Architecture preset" className="architecture-preset-card">
            <div className="form-grid architecture-form-grid">
              <label className="field field-span-full">
                <span>Hardware architecture</span>
                <div className="field-select-shell">
                  <select
                    value={selectedArchitectureId}
                    title={selectedArchitecture?.display_name ?? selectedArchitectureId}
                    onChange={(event) => onApplyArchitecturePreset(event.target.value)}
                  >
                    {architecturePresets.map((preset) => (
                      <option key={preset.id} value={preset.id}>
                        {preset.display_name}
                      </option>
                    ))}
                  </select>
                </div>
              </label>
              <div className="field static-field architecture-span-wide">
                <span>Hardware family</span>
                <strong title={selectedArchitecture ? humanizeKey(selectedArchitecture.category) : "Loading"}>
                  {selectedArchitecture ? humanizeKey(selectedArchitecture.category) : "Loading"}
                </strong>
              </div>
              <div className="field static-field architecture-span-compact">
                <span>Model status</span>
                <strong>{selectedArchitecture ? <SupportStatusChip status={selectedArchitecture.support_status} /> : "Loading"}</strong>
              </div>
              <div className="field static-field architecture-span-wide">
                <span>Connectivity model</span>
                <strong>{friendlyImplementedAs(String(topology.type))}</strong>
              </div>
              <div className="field static-field architecture-span-compact">
                <span>Compiler basis</span>
                <strong title={modalityPresets[inferredModality].label}>{modalityPresets[inferredModality].label}</strong>
              </div>
            </div>
            <DocumentedSelect
              label="Compiler"
              value={compilerBackend}
              onChange={onSelectCompiler}
              choices={[
                { value: "auto", label: "Auto (Qiskit FTarget)", docsHref: "#docs/compiler-selection" },
                { value: "qiskit_ftarget", label: "Qiskit FTarget", docsHref: "#docs/qiskit-ftarget" },
                {
                  value: "pandora",
                  label: "Pandora",
                  docsHref: "#docs/pandora",
                  disabled: topology.type === "custom_coupling_map",
                },
              ]}
            />
            {topology.type === "custom_coupling_map" && compilerBackend === "pandora" ? (
              <p className="field-hint">Select Qiskit FTarget or Auto for this custom logical map.</p>
            ) : null}

            {selectedArchitecture ? (
              <div className="subsection-block">
                <h4>{selectedArchitecture.display_name}</h4>
                {layoutOverridden ? null : <p className="body-copy">{selectedArchitecture.limitations[0] ?? "No architecture notes available."}</p>}
                <div className="detail-list architecture-reference-list">
                  {selectedArchitecture.references.map((reference) => (
                    <div key={reference}>
                      <dt>Paper</dt>
                      <dd>
                        {referenceUrl(reference) ? (
                          <a href={referenceUrl(reference) ?? "#"} target="_blank" rel="noreferrer">
                            {formatReferenceLabel(reference)}
                          </a>
                        ) : (
                          formatReferenceLabel(reference)
                        )}
                      </dd>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="insight-strip">
              <div className="inline-note">
                <p>
                  The compiler uses this architecture to determine which qubits can interact, which operations are available,
                  and when it must reroute the circuit.
                </p>
              </div>
            </div>

            <div className="subsection-block">
              <button type="button" className="secondary" onClick={onToggleAdvanced}>
                <Settings2 aria-hidden="true" /> {showAdvancedArchitecture ? "Hide graph generator settings" : "Show graph generator settings"}
              </button>
              {showAdvancedArchitecture ? (
                <div className="advanced-block">
                  <p className="field-hint">Generate the logical graph used for circuit routing.</p>
                  <div className="form-grid">
                    <label className="field">
                      <span>Layout pattern</span>
                      <select value={String(topology.type ?? "tiled_k_nearest")} onChange={(event) => onUpdateTopology("type", event.target.value)}>
                        <option value="tiled_k_nearest">Nearest-neighbor tile layout</option>
                        <option value="heavy_hex">Heavy-hex graph</option>
                        <option value="heavy_square">Heavy-square graph</option>
                        {topology.type === "custom_coupling_map" ? <option value="custom_coupling_map">Custom logical map</option> : null}
                      </select>
                    </label>
                    {topology.type !== "custom_coupling_map" ? (
                      <>
                        <NumericField label="Tile rows" value={asNumber(topology.n_blocks_row, 1)} onChange={(value) => onUpdateTopology("n_blocks_row", value)} />
                        <NumericField label="Tile columns" value={asNumber(topology.n_blocks_col, 1)} onChange={(value) => onUpdateTopology("n_blocks_col", value)} />
                      </>
                    ) : null}
                    {topology.type === "tiled_k_nearest" ? (
                      <>
                        <NumericField label={compilerUsesLogicalPatches ? "Logical patches per tile row" : "Qubits per tile row"} value={asNumber(topology.n, 1)} onChange={(value) => onUpdateTopology("n", value)} />
                        <NumericField label={compilerUsesLogicalPatches ? "Logical patches per tile column" : "Qubits per tile column"} value={asNumber(topology.m, 1)} onChange={(value) => onUpdateTopology("m", value)} />
                        <NumericField label="Neighbor reach inside tile" value={asNumber(topology.k_intra, 1)} onChange={(value) => onUpdateTopology("k_intra", value)} />
                        <NumericField label="Neighbor reach between tiles" value={asNumber(topology.k_inter, 1)} onChange={(value) => onUpdateTopology("k_inter", value)} />
                        <NumericField label="Inter-tile connectors" value={asNumber(topology.connector_local, 1)} onChange={(value) => onUpdateTopology("connector_local", value)} />
                      </>
                    ) : topology.type !== "custom_coupling_map" ? (
                      <>
                        <NumericField label="Graph generator distance" value={asNumber(topology.d, 3)} onChange={(value) => onUpdateTopology("d", value)} />
                        <NumericField label="Inter-block coupling count" value={asNumber(topology.k_inter, 1)} onChange={(value) => onUpdateTopology("k_inter", value)} />
                      </>
                    ) : null}
                  </div>
                  {topology.type === "tiled_k_nearest" ? (
                    <div className="topology-definition" aria-label="Derived tile layout">
                      <div><span>{compilerUsesLogicalPatches ? "Logical patches in each tile" : "Qubits in each tile"}</span><strong>{qubitRows} × {qubitColumns} = {qubitRows * qubitColumns}</strong></div>
                      <div><span>{compilerUsesLogicalPatches ? "Total logical patches" : "Total target qubits"}</span><strong>{tileRows} × {tileColumns} × {qubitRows * qubitColumns} = {derivedTiledQubitCount}</strong></div>
                      <p><strong>Neighbor reach</strong> is Manhattan distance on the tile grid. A value of {asNumber(topology.k_intra, 1)} does not guarantee exactly that many neighbors per qubit.</p>
                    </div>
                  ) : null}
                  <CouplingMapInputs key={selectedArchitectureId} config={targetConfig} onApply={onSetTargetConfig} />
                </div>
              ) : null}
            </div>
          </PanelCard>

          <PanelCard label="Operation costs" title={modalityPresets[selectedModality].label} description={modalityPresets[selectedModality].description}>
            <p className="field-hint">Lower costs make the compiler favor an operation when more than one valid choice exists.</p>
            <div className="form-grid">
              {modalityPresets[selectedModality].fields.map((field) => (
                <NumericField
                  key={field.key}
                  label={field.label}
                  value={asNumber(modalitySettings[field.key], field.min ?? 0)}
                  min={field.min ?? 0}
                  step={field.step}
                  onChange={(value) => onUpdateModalitySetting(field.key, value)}
                />
              ))}
            </div>
          </PanelCard>
        </div>

        <div className="stack-column">
          <PanelCard
            label="Topology preview"
            title={layoutOverridden ? friendlyImplementedAs(String(topology.type)) : (selectedArchitecture?.display_name ?? "Architecture graph")}
            className="topology-preview-card"
          >
            <div className="summary-strip architecture-preview-strip">
              <SurfaceMetric label="Circuit logical qubits" value={circuitQubitCount ?? "-"} />
              <SurfaceMetric label={targetCountLabel} value={targetQubitCount ?? "-"} />
              <SurfaceMetric
                label="Physical data-patch floor"
                value={physicalQubitCount ?? (physicalFloorUnmodeled ? "Not modeled" : "-")}
              />
              <SurfaceMetric label="Connections" value={targetPreview?.total_edges ?? "-"} />
            </div>
            {topology.type === "heavy_hex" || topology.type === "heavy_square" ? (
              <p className="field-hint">
                This generated graph is used for logical routing. Enter explicit patch adjacency to model a particular device.
              </p>
            ) : null}
            {typeof physicalDevice.qubit_count === "number" ? (
              <p className="field-hint">
                Physical device reference · {physicalDevice.qubit_count.toLocaleString()} qubits
                {typeof physicalDevice.source === "string" ? ` · ${physicalDevice.source}` : ""}
              </p>
            ) : null}
            {physicalFloorUnmodeled ? (
              <p className="field-hint">
                This target has no physical patch model. Run an estimate to see how many physical qubits the circuit requires.
              </p>
            ) : null}
            {topologyExplanation ? (
              <div className="inline-note topology-width-note">
                <p>{topologyExplanation}</p>
              </div>
            ) : null}
            {circuitQubitCount !== undefined && targetQubitCount !== undefined && circuitQubitCount !== targetQubitCount ? (
              <div className="inline-note topology-width-note">
                <p>
                  This compiler graph has {targetQubitCount} {compilerUsesLogicalPatches ? "logical patches" : "qubits"} while the circuit starts with {circuitQubitCount} logical qubits. The full graph is used for routing;
                  Microsoft QRE receives only qubits touched by compiled operations, with the mapping recorded in the run export.
                </p>
              </div>
            ) : null}
            <TargetGraph preview={targetPreview} />
            <div className="subsection-block">
              <h4>Supported interactions</h4>
              <OperationList items={targetPreview?.operation_names ?? []} />
            </div>
            <div className="subsection-block">
              <h4>Architecture limitations</h4>
              {architectureLimitations.length ? (
                <ul className="translation-note-list">
                  {architectureLimitations.map((note) => (
                    <li key={note}>
                      <span>{note}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="detail-empty">Preview the target to inspect the architecture notes.</p>
              )}
            </div>
          </PanelCard>

          <PanelCard label="Next: resource estimation" title="Hardware and error-correction values">
            <p className="body-copy">The next stage adds hardware performance and error-correction values after the circuit has been compiled for this architecture.</p>
            <div className="inline-note">
              <p>Continue when the architecture layout and operation costs look correct.</p>
            </div>
          </PanelCard>
        </div>
      </div>

      <div className="gate-grid">
        <GateTable title="Single-qubit gates" group="sq_gates" config={targetConfig} onChange={onSetTargetConfig} />
        <GateTable title="Two-qubit gates" group="two_q_gates" config={targetConfig} onChange={onSetTargetConfig} />
        <GateTable title="Inter-device gates" group="inter_device_gates" config={targetConfig} onChange={onSetTargetConfig} />
      </div>
    </section>
  );
}
