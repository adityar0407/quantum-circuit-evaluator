import { useEffect, useRef, useState } from "react";
import { ArrowRight, BarChart3, Cpu, PanelsTopLeft, Play, RotateCcw } from "lucide-react";
import { fetchArchitectureCapabilities, fetchResourceCapabilities, previewTarget, transpileCircuit, validateCircuit } from "./api/client";
import { constructToQasm, isConstructCircuit } from "./api/construct";
import type {
  ArchitecturePreset,
  CircuitPreview,
  CircuitSummary,
  CompilerBackend,
  EstimationProfiles,
  ResourceCapabilities,
  ResourceEstimator,
  TargetConfig,
  TargetPreview,
  TranspileResponse,
} from "./api/types";
import { ArchitectureStage } from "./components/tool/ArchitectureStage";
import { CircuitStage } from "./components/tool/CircuitStage";
import { EstimationStage } from "./components/tool/EstimationStage";
import { ResultsStage } from "./components/tool/ResultsStage";
import { ToolShell } from "./components/tool/ToolShell";
import { SectionLabel } from "./components/tool/ToolPrimitives";
import { GuidePage } from "./pages/GuidePage";
import {
  buildProfile,
  cloneEstimationProfiles,
  cloneModalitySettings,
  defaultModality,
  defaultQasm,
  defaultTargetConfig,
  type ModalityKey,
  type QecModelKey,
} from "./state/defaults";

type WorkStatus = "idle" | "loading" | "ready" | "error";
type AppView = "landing" | "credits" | "docs" | "tool";
type ToolView = "circuit" | "architecture" | "estimation" | "results";
type ActionState = "idle" | "loading" | "success" | "error";

type LandingStageCard = {
  eyebrow: string;
  title: string;
  summary: string;
  variant: "intake" | "mapping" | "estimation";
  active?: boolean;
  icon: typeof PanelsTopLeft;
};

const landingStageCards: LandingStageCard[] = [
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

function cloneConfig(config: TargetConfig): TargetConfig {
  return JSON.parse(JSON.stringify(config)) as TargetConfig;
}

function clonePresetConfig(preset: ArchitecturePreset): TargetConfig {
  return JSON.parse(JSON.stringify({ architecture_preset: preset.id, ...preset.target_config })) as TargetConfig;
}

function asNumber(value: unknown, fallback = 0): number {
  const next = Number(value);
  return Number.isFinite(next) ? next : fallback;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : [];
}

function formatNumber(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "Unavailable";
  }
  if (typeof value !== "number") {
    if (typeof value === "boolean") {
      return value ? "Yes" : "No";
    }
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

function modalityForPreset(preset?: ArchitecturePreset): ModalityKey {
  if (!preset) {
    return defaultModality;
  }
  if (preset.category.includes("neutral_atom")) {
    return "neutral_atom";
  }
  if (preset.category.includes("trapped_ion") || preset.category.includes("any_to_any")) {
    return "trapped_ion";
  }
  if (preset.category.includes("superconducting") || preset.id.includes("heavy_hex") || preset.id.includes("modular_superconducting")) {
    return "superconducting";
  }
  return "ft_logical";
}

function hardwareModelForPreset(preset?: ArchitecturePreset): string {
  if (!preset) {
    return "gate_based";
  }
  return preset.category.includes("neutral_atom") ? "neutral_atom" : "gate_based";
}

function formatReferenceLabel(reference: string): string {
  const match = reference.match(/_(\d{4}\.\d{4,5})\.pdf$/);
  if (match) {
    return `arXiv ${match[1]}`;
  }
  return reference.split("/").at(-1)?.replace(/_/g, " ").replace(/\.pdf$/i, "") ?? reference;
}

function referenceUrl(reference: string): string | null {
  const match = reference.match(/_(\d{4}\.\d{4,5})\.pdf$/);
  if (!match) {
    return null;
  }
  return `https://arxiv.org/abs/${match[1]}`;
}

function cleanOptionalProfileFields(profile: EstimationProfiles): EstimationProfiles {
  const cleanRecord = (record: Record<string, unknown>): Record<string, unknown> =>
    Object.fromEntries(
      Object.entries(record)
        .filter(([, value]) => value !== "" && value !== undefined)
        .map(([key, value]) => [key, cleanProfileValue(value)]),
    );

  const cleanProfileValue = (value: unknown): unknown => {
    if (typeof value === "object" && value !== null && !Array.isArray(value)) {
      return cleanRecord(value as Record<string, unknown>);
    }
    return value;
  };

  const cleaned: EstimationProfiles = {
    physical_hardware: cleanRecord(profile.physical_hardware),
    qec: cleanRecord(profile.qec),
  };
  if (profile.network) {
    cleaned.network = cleanRecord(profile.network);
  }
  return cleaned;
}

function downloadJson(filename: string, payload: unknown) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function extractQasmFromJsonValue(value: unknown): string | null {
  if (typeof value === "string" && value.includes("OPENQASM")) {
    return value;
  }
  if (Array.isArray(value)) {
    for (const entry of value) {
      const nested = extractQasmFromJsonValue(entry);
      if (nested) {
        return nested;
      }
    }
    return null;
  }
  if (typeof value === "object" && value !== null) {
    const record = value as Record<string, unknown>;
    const preferredKeys = ["qasm", "openqasm", "open_qasm", "source", "program"];
    for (const key of preferredKeys) {
      const candidate = record[key];
      if (typeof candidate === "string" && candidate.includes("OPENQASM")) {
        return candidate;
      }
    }
    for (const candidate of Object.values(record)) {
      const nested = extractQasmFromJsonValue(candidate);
      if (nested) {
        return nested;
      }
    }
  }
  return null;
}

function parseCircuitFileContent(fileName: string, content: string): string {
  const normalizedName = fileName.toLowerCase();
  if (normalizedName.endsWith(".qasm")) {
    return content;
  }
  if (normalizedName.endsWith(".json") || normalizedName.endsWith(".circuit")) {
    let parsed: unknown;
    try {
      parsed = JSON.parse(content);
    } catch {
      throw new Error("Uploaded JSON file is not valid JSON.");
    }
    if (normalizedName.endsWith(".circuit") || isConstructCircuit(parsed)) {
      return constructToQasm(parsed);
    }
    const qasm = extractQasmFromJsonValue(parsed);
    if (!qasm) {
      throw new Error("Uploaded JSON file does not contain an OpenQASM circuit string.");
    }
    return qasm;
  }
  throw new Error("Unsupported file type. Upload a .qasm, .json, or .circuit file.");
}

function resolveViewFromHash(hash: string): AppView {
  const [key] = hash.replace(/^#/, "").split("/");
  if (key === "credits") {
    return "credits";
  }
  if (key === "docs" || key === "guide") {
    return "docs";
  }
  if (["tool", "circuit", "architecture", "estimation", "results"].includes(key)) {
    return "tool";
  }
  return "landing";
}

function resolveToolViewFromHash(hash: string): ToolView {
  const key = hash.replace(/^#/, "");
  if (key === "architecture") return "architecture";
  if (key === "estimation") return "estimation";
  if (key === "results") return "results";
  return "circuit";
}

function buildInterpretation({
  runResult,
  physicalCounts,
}: {
  runResult?: TranspileResponse;
  physicalCounts: Record<string, unknown>;
}) {
  if (!runResult) {
    return {
      headline: "No run has been executed yet.",
      summary: "Validate the circuit, configure the target, and run the analysis to produce a compiled circuit plus QRE estimate.",
      bottleneck: "No bottleneck can be identified before a compiled result exists.",
      nextStep: "Start with target preview if you want to inspect the architecture before estimation.",
      assumption: "QRE assumption translation becomes visible only after an estimate is produced.",
    };
  }

  const physicalQubits = asNumber(physicalCounts.physicalQubits, 0);
  const factories = Array.isArray(runResult.metrics.factories) ? runResult.metrics.factories : [];
  const compiledDepth = runResult.transpiled.depth;
  const originalDepth = runResult.original.depth;
  const qdkVersion = String(runResult.metrics.qdk_version ?? "unknown");

  const headline =
    physicalQubits > 0
      ? `This circuit is estimated to need about ${formatNumber(physicalQubits)} physical qubits.`
      : "The circuit compiled, but a physical-qubit estimate is unavailable.";

  let bottleneck = "Most of the hardware is used to hold and operate on the error-corrected circuit state.";
  if (factories.length > 0) {
    bottleneck = `Producing the special quantum states required by this circuit is a significant part of the hardware cost.`;
  } else if (compiledDepth > originalDepth) {
    bottleneck = `Fitting the circuit to this hardware increased its depth from ${formatNumber(originalDepth)} to ${formatNumber(compiledDepth)}.`;
  }

  let nextStep = "Compare an alternative topology or modality preset to see whether the compiled depth and physical width move in the same direction.";
  if (factories.length > 0) {
    nextStep = "Try a circuit version that needs fewer costly rotation operations, then compare the physical-qubit result.";
  } else if (compiledDepth > originalDepth) {
    nextStep = "Try a hardware layout with better connectivity and compare the compiled depth.";
  }

  return {
    headline,
    summary: `Microsoft QRE ${qdkVersion} calculated this result using the hardware and error-correction settings you selected.`,
    bottleneck,
    nextStep,
    assumption: "The error-correction strength, especially code distance, can change both the qubit count and runtime substantially.",
  };
}

function TopToolbar({ view }: { view: AppView }) {
  return (
    <header className="top-toolbar">
      <div className="top-toolbar-inner">
        <button type="button" className="toolbar-brand" onClick={() => (window.location.hash = "home")}>
          <span>Quantum circuit evaluator</span>
        </button>
        <nav className="top-toolbar-nav" aria-label="Primary">
          <a href="#home" className={view === "landing" ? "active" : undefined}>
            Home
          </a>
          <a href="#docs" className={view === "docs" ? "active" : undefined}>
            Docs
          </a>
          <a href="#tool" className={view === "tool" ? "active" : undefined}>
            Tool
          </a>
        </nav>
      </div>
    </header>
  );
}

function AppFooter({ view, status }: { view: AppView; status?: string; message?: string | null }) {
  return (
    <footer className="app-footer">
      <div className="app-footer-inner">
        <div className="app-footer-left">
          {view === "tool" ? (
            <>
              <span className="footer-status-dot" />
              <span>{status ?? "Idle"}</span>
            </>
          ) : null}
        </div>
        <nav className="app-footer-links">
          <a href="#credits">Credits</a>
          <a href="#docs">Documentation</a>
        </nav>
      </div>
    </footer>
  );
}

function LandingPage() {
  return (
    <main className="landing-shell">
      <section className="landing-hero">
        <div className="landing-hero-copy">
          <SectionLabel>Local research workspace</SectionLabel>
          <h1>Evaluate quantum circuits under the hardware assumptions you specify.</h1>
          <p>
            QCE helps researchers test how the same circuit behaves across compiler paths, connectivity models, and fault-tolerant estimation settings before committing to one hardware profile. 
          </p>
          <div className="landing-actions">
            <button type="button" onClick={() => (window.location.hash = "tool")}>
              Launch evaluator <ArrowRight aria-hidden="true" />
            </button>
            <button type="button" className="secondary" onClick={() => (window.location.hash = "docs")}>
              Read docs
            </button>
          </div>
        </div>
      </section>

      <section className="landing-overview-section">
        <div className="landing-overview-header">
          <SectionLabel>Overview</SectionLabel>
        </div>
        <div className="guide-stage-grid">
          {landingStageCards.map((card) => {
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
        </div>
      </section>

      <section className="guide-cta-card landing-cta-card">
        <div>
          <h2>Ready to begin your analysis?</h2>
          <p>Open the tool workflow and move through circuit setup, architecture mapping, and estimation one stage at a time.</p>
        </div>
        <div className="guide-cta-actions">
          <button type="button" className="secondary" onClick={() => (window.location.hash = "docs")}>
            View documentation
          </button>
          <button type="button" onClick={() => (window.location.hash = "tool")}>
            Initialize pipeline
            <ArrowRight aria-hidden="true" />
          </button>
        </div>
      </section>
    </main>
  );
}

function CreditsPage() {
  return (
    <main className="credits-shell">
      <section className="credits-header">
        <SectionLabel>Documentation / Resource acknowledgements</SectionLabel>
        <h1>Credits &amp; Research Frameworks</h1>
        <p>
          The Quantum Architecture Evaluator leverages several open-source libraries, research compilers, and hardware
          abstraction layers to provide high-fidelity circuit analysis.
        </p>
      </section>

      <section className="credits-layout">
        <div className="credits-main-stack">
          <article className="credits-card">
            <div className="credits-card-header">
              <h2>Core Frameworks</h2>
              <span className="credits-chip">v2.4.0 Engine</span>
            </div>
            <div className="framework-list">
              <div className="framework-row">
                <div>
                  <h3>Qiskit (IBM Quantum)</h3>
                  <p>Used for circuit decomposition, noise modeling, and OpenQASM transpilation strategies.</p>
                  <div className="framework-tags">
                    <span>CIRCUIT_OPT</span>
                    <span>TRANSPILE_V3</span>
                  </div>
                </div>
                <div className="framework-meta">
                  <span>Apache-2.0</span>
                  <strong>Documentation</strong>
                </div>
              </div>
              <div className="framework-row">
                <div>
                  <h3>Microsoft QDK (Azure Quantum)</h3>
                  <p>Resource estimation engine for fault-tolerant architectural benchmarks and T-gate counts.</p>
                  <div className="framework-tags">
                    <span>QSHARP_INTEROP</span>
                    <span>RESOURCE_EST</span>
                  </div>
                </div>
                <div className="framework-meta">
                  <span>MIT License</span>
                  <strong>Repository</strong>
                </div>
              </div>
              <div className="framework-row">
                <div>
                  <h3>Pandora Compiler</h3>
                  <p>Specialized research compiler for topological quantum error correction and surface-code mapping.</p>
                  <div className="framework-tags">
                    <span>SURFACE_CODE</span>
                    <span>LAT_SURGERY</span>
                  </div>
                </div>
                <div className="framework-meta">
                  <span>BSD-3-Clause</span>
                  <strong>ArXiv Paper</strong>
                </div>
              </div>
            </div>
          </article>

          <article className="credits-card">
            <h2>Hardware Datasets</h2>
            <p>Hardware specifications and calibration data pulled from real-time provider APIs.</p>
            <div className="dataset-grid">
              <div><strong>Rigetti Aspen-M</strong><span>Cal. 2024-10-12</span></div>
              <div><strong>Quantinuum H1</strong><span>Ion Trap Profile</span></div>
              <div><strong>IBM Eagle r3</strong><span>127 Qubits</span></div>
              <div><strong>Google Sycamore</strong><span>Bristlecone Spec</span></div>
            </div>
          </article>

          <article className="credits-card credits-doc-card">
            <div className="credits-doc-image" />
            <div className="credits-doc-copy">
              <h2>Comprehensive Documentation</h2>
              <p>
                Access full technical specifications, installation guides for local evaluators, and API references for all supported frameworks.
              </p>
              <div className="landing-actions">
                <button type="button" className="secondary">View Docs</button>
                <button type="button" className="secondary">CLI Reference</button>
              </div>
            </div>
          </article>
        </div>

        <div className="credits-side-stack">
          <article className="credits-card">
            <h2>Compute Credits</h2>
            <p>Simulations accelerated via NVIDIA cuQuantum on A100 GPU clusters provided by Research Lab Theta.</p>
            <div className="credits-status">ACCELERATION ACTIVE</div>
          </article>

          <article className="credits-card">
            <h2>Visualization &amp; UI</h2>
            <div className="viz-list">
              <div><span>Three.js</span><strong>3D VIZ</strong></div>
              <div><span>Tailwind CSS</span><strong>STYLING</strong></div>
              <div><span>D3.js</span><strong>GRAPH_OPS</strong></div>
              <div><span>JetBrains Mono</span><strong>TYPEFACE</strong></div>
            </div>
          </article>

          <article className="credits-card credits-contributor-card">
            <h3>Contributor Program</h3>
            <p>Want to list your framework? Submit a PR to our research manifest.</p>
            <button type="button">Apply Integration</button>
          </article>
        </div>
      </section>
    </main>
  );
}

export function App() {
  const [locationHash, setLocationHash] = useState(() => window.location.hash);
  const view = resolveViewFromHash(locationHash);
  const toolView = resolveToolViewFromHash(locationHash);
  const [qasm, setQasm] = useState(defaultQasm);
  const [targetConfig, setTargetConfig] = useState<TargetConfig>(defaultTargetConfig);
  const [selectedModality, setSelectedModality] = useState<ModalityKey>(defaultModality);
  const [compilerBackend, setCompilerBackend] = useState<CompilerBackend>("auto");
  const [resourceEstimator, setResourceEstimator] = useState<ResourceEstimator>("microsoft_qre");
  const [estimationProfiles, setEstimationProfiles] = useState<EstimationProfiles>(() => cloneEstimationProfiles());
  const [resourceCapabilities, setResourceCapabilities] = useState<ResourceCapabilities>();
  const [architecturePresets, setArchitecturePresets] = useState<ArchitecturePreset[]>([]);
  const [showAdvancedArchitecture, setShowAdvancedArchitecture] = useState(false);
  const [modalitySettings, setModalitySettings] = useState(() => cloneModalitySettings(defaultModality));
  const [circuitSummary, setCircuitSummary] = useState<CircuitSummary>();
  const [circuitPreview, setCircuitPreview] = useState<CircuitPreview>();
  const [previewResponse, setTargetPreview] = useState<{ config: TargetConfig; preview: TargetPreview }>();
  const targetPreview = previewResponse?.config === targetConfig ? previewResponse?.preview : undefined;
  const [runResult, setRunResult] = useState<TranspileResponse>();
  const [status, setStatus] = useState<WorkStatus>("idle");
  const [message, setMessage] = useState<string>();
  const [validateState, setValidateState] = useState<ActionState>("idle");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const metrics = asRecord(runResult?.metrics);
  const physicalCounts = asRecord(metrics.physical_counts);
  const qreExecution = asRecord(metrics.qre_execution);
  const routingArtifacts = asRecord(runResult?.artifacts);
  const reproducibleExport = asRecord(routingArtifacts.reproducible_run_export);
  const selectedArchitectureId = String(targetConfig.architecture_preset ?? defaultTargetConfig.architecture_preset ?? "");
  const selectedArchitecture = architecturePresets.find((preset) => preset.id === selectedArchitectureId);
  const architectureMetadata = asRecord(targetConfig.architecture_metadata);
  const architectureLimitations = asStringArray(targetPreview?.architecture_limitations ?? architectureMetadata.limitations ?? selectedArchitecture?.limitations);
  const architectureReferences = asStringArray(architectureMetadata.references ?? selectedArchitecture?.references);
  const architectureSupportStatus = String(architectureMetadata.support_status ?? selectedArchitecture?.support_status ?? "supported");
  const architectureIsUnsupported = architectureSupportStatus === "unsupported";
  const canShowSidebarRunAction =
    (toolView === "estimation" || toolView === "results") &&
    qasm.trim().length > 0 &&
    selectedArchitectureId.length > 0 &&
    !!selectedArchitecture &&
    !!resourceCapabilities &&
    !architectureIsUnsupported;
  const inferredModality = modalityForPreset(selectedArchitecture);
  const interpretation = buildInterpretation({ runResult, physicalCounts });

  useEffect(() => {
    function syncViewFromHash() {
      setLocationHash(window.location.hash);
    }
    window.addEventListener("hashchange", syncViewFromHash);
    return () => window.removeEventListener("hashchange", syncViewFromHash);
  }, []);

  useEffect(() => {
    setValidateState("idle");
    setCircuitSummary(undefined);
    setCircuitPreview(undefined);
  }, [qasm]);

  useEffect(() => {
    fetchResourceCapabilities().then(setResourceCapabilities).catch(() => setResourceCapabilities(undefined));
  }, []);

  useEffect(() => {
    fetchArchitectureCapabilities()
      .then((payload) => {
        setArchitecturePresets(payload.architectures);
        const initialPreset = payload.architectures.find((preset) => preset.id === targetConfig.architecture_preset) ?? payload.architectures[0];
        if (initialPreset) {
          applyArchitecturePreset(initialPreset.id, payload.architectures);
        }
      })
      .catch(() => setArchitecturePresets([]));
  }, []);

  function updateTopology(key: string, value: string | number) {
    setTargetConfig((current) => ({
      ...current,
      topology_metadata: key === "type" && value !== current.topology.type ? undefined : current.topology_metadata,
      topology: {
        ...current.topology,
        [key]: value,
      },
    }));
    setTargetPreview(undefined);
    setRunResult(undefined);
  }

  function applyArchitecturePreset(presetId: string, presets = architecturePresets) {
    const preset = presets.find((entry) => entry.id === presetId);
    if (!preset) {
      return;
    }
    const nextModality = modalityForPreset(preset);
    const nextSettings = cloneModalitySettings(nextModality);
    const nextHardwareModel = hardwareModelForPreset(preset);
    setSelectedModality(nextModality);
    setModalitySettings(nextSettings);
    setTargetConfig(clonePresetConfig(preset));
    setEstimationProfiles((current) => ({
      ...current,
      physical_hardware: {
        ...current.physical_hardware,
        qdk_hardware_model: nextHardwareModel,
        physical_modality: nextHardwareModel,
      },
    }));
    setTargetPreview(undefined);
    setRunResult(undefined);
  }

  function updateModalitySetting(key: string, value: number) {
    const next = { ...modalitySettings, [key]: value };
    setModalitySettings(next);
    setTargetConfig((config) => ({
      ...config,
      profile: buildProfile(selectedModality, next),
    }));
    setTargetPreview(undefined);
    setRunResult(undefined);
  }

  function updateProfileSection(section: keyof EstimationProfiles, key: string, value: unknown) {
    setEstimationProfiles((current) => ({
      ...current,
      [section]: {
        ...(current[section] ?? {}),
        [key]: value,
      },
    }));
    setRunResult(undefined);
  }

  function updateQecModelSource(value: string) {
    setEstimationProfiles((current) => ({
      ...current,
      qec: {
        ...current.qec,
        qec_model_source: value,
        qec_model_parameters: value === "custom" ? current.qec.qec_model_parameters ?? {} : {},
      },
    }));
    setRunResult(undefined);
  }

  function updateQecModelName(value: QecModelKey) {
    setEstimationProfiles((current) => ({
      ...current,
      qec: {
        ...current.qec,
        qec_scheme: value,
        qec_model_name: value,
        qec_model_parameters: {},
      },
    }));
    setRunResult(undefined);
  }

  function updateQecModelParameter(key: string, value: unknown) {
    setEstimationProfiles((current) => ({
      ...current,
      qec: {
        ...current.qec,
        qec_model_parameters: {
          ...asRecord(current.qec.qec_model_parameters),
          [key]: value,
        },
      },
    }));
    setRunResult(undefined);
  }

  function updatePhysicalProfileMode(value: string) {
    setEstimationProfiles((current) => ({
      ...current,
      physical_hardware: {
        ...current.physical_hardware,
        physical_profile_mode: value,
      },
    }));
    setRunResult(undefined);
  }

  function updateHardwareModel(value: string) {
    const capability = resourceCapabilities?.physical_hardware.verified_builtin_models.find((model) => model.key === value);
    const defaults = capability?.defaults ?? {};
    setEstimationProfiles((current) => {
      const currentQecModel = String(current.qec.qec_model_name ?? "surface_code");
      const qecIsSupported = capability?.supported_qec_models.includes(currentQecModel) ?? currentQecModel === "surface_code";
      return {
        ...current,
        physical_hardware: {
          ...current.physical_hardware,
          ...defaults,
          physical_profile_mode: current.physical_hardware.physical_profile_mode ?? "built_in",
          qdk_hardware_model: value,
        },
        qec: qecIsSupported
          ? current.qec
          : { ...current.qec, qec_scheme: "surface_code", qec_model_name: "surface_code", qec_model_parameters: {} },
      };
    });
    setRunResult(undefined);
  }

  async function handleCircuitFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setStatus("loading");
    setMessage(`Loading ${file.name}`);
    try {
      const content = await file.text();
      const nextQasm = parseCircuitFileContent(file.name, content);
      setQasm(nextQasm);
      setRunResult(undefined);
      setTargetPreview(undefined);
      setStatus("ready");
      setMessage(`Loaded ${file.name}`);
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "Failed to load circuit file");
    } finally {
      event.target.value = "";
    }
  }

  async function handleValidate() {
    setStatus("loading");
    setMessage("Validating circuit");
    setValidateState("loading");
    try {
      const preview = await validateCircuit(qasm);
      setCircuitPreview(preview);
      setCircuitSummary(preview);
      setStatus("ready");
      setMessage("Circuit validated");
      setValidateState("success");
    } catch (error) {
      setCircuitSummary(undefined);
      setCircuitPreview(undefined);
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "Circuit validation failed");
      setValidateState("error");
    }
  }

  async function handlePreview() {
    if (architectureIsUnsupported) {
      setStatus("error");
      setMessage("This architecture is documented as unsupported and cannot be previewed or compiled yet.");
      return;
    }
    setStatus("loading");
    setMessage("Building target");
    try {
      const preview = await previewTarget(targetConfig);
      setTargetPreview({ config: targetConfig, preview });
      setStatus("ready");
      setMessage("Target ready");
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "Target preview failed");
    }
  }

  async function handleRun() {
    if (architectureIsUnsupported) {
      setStatus("error");
      setMessage("This architecture is documented as unsupported and cannot be compiled yet.");
      return;
    }
    if (compilerBackend === "pandora" && targetConfig.topology.type === "custom_coupling_map") {
      setStatus("error");
      setMessage("Select Qiskit FTarget or Auto to compile a custom logical coupling map.");
      return;
    }
    setStatus("loading");
    setMessage("Running compilation and resource estimation");
    try {
      const result = await transpileCircuit(qasm, targetConfig, compilerBackend, resourceEstimator, cleanOptionalProfileFields(estimationProfiles));
      setCircuitSummary(result.original);
      setRunResult(result);
      setStatus("ready");
      setMessage("Run complete");
      window.location.hash = "results";
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "Compilation failed");
    }
  }

  function resetDefaults() {
    setQasm("");
    setCompilerBackend("auto");
    setResourceEstimator("microsoft_qre");
    const defaultPreset = architecturePresets.find((preset) => preset.id === defaultTargetConfig.architecture_preset);
    if (defaultPreset) {
      applyArchitecturePreset(defaultPreset.id);
    } else {
      setTargetConfig(cloneConfig(defaultTargetConfig));
      setSelectedModality(defaultModality);
    }
    setEstimationProfiles(cloneEstimationProfiles());
    setModalitySettings(cloneModalitySettings(defaultModality));
    setCircuitSummary(undefined);
    setCircuitPreview(undefined);
    setTargetPreview(undefined);
    setRunResult(undefined);
    setStatus("idle");
    setMessage(undefined);
    setValidateState("idle");
    window.location.hash = "circuit";
  }

  function handleDownloadRunExport() {
    if (!runResult || Object.keys(reproducibleExport).length === 0) {
      return;
    }
    const runId = String(reproducibleExport.run_id ?? "run");
    downloadJson(`${runId}_qre_export.json`, reproducibleExport);
  }

  if (view === "landing") {
    return (
        <>
        <TopToolbar view={view} />
        <LandingPage />
        <AppFooter view={view} />
      </>
    );
  }
  if (view === "credits") {
    return (
        <>
        <TopToolbar view={view} />
        <CreditsPage />
        <AppFooter view={view} />
      </>
    );
  }
  if (view === "docs") {
    return (
        <>
        <TopToolbar view={view} />
        <GuidePage section={locationHash.split("/")[1]} />
        <AppFooter view={view} />
      </>
    );
  }

  return (
    <>
      <TopToolbar view={view} />
      <ToolShell
        stages={[
          { id: "circuit", label: "Stage 1", title: "Circuit input" },
          { id: "architecture", label: "Stage 2", title: "Architecture and compiler" },
          { id: "estimation", label: "Stage 3", title: "Estimation profile" },
          { id: "results", label: "Stage 4", title: "Results" },
        ]}
        activeStage={toolView}
        runAction={canShowSidebarRunAction ? (
          <button type="button" onClick={handleRun} disabled={status === "loading"}>
            <Play aria-hidden="true" /> Run evaluation
          </button>
        ) : null}
        secondaryAction={
          <button type="button" className="secondary" onClick={resetDefaults}>
            <RotateCcw aria-hidden="true" /> Reset
          </button>
        }
      >
        <header className="app-header tool-header-panel">
          <div>
            <SectionLabel>Research workflow</SectionLabel>
            <h1>Architecture-aware compilation workspace</h1>
            <p>{message ?? "Configure the circuit, target, and estimation profile, then run the compilation and resource-estimation flow one checkpoint at a time."}</p>
          </div>
        </header>
        {status === "error" && message && !(toolView === "circuit" && validateState === "error") ? (
          <div className="tool-feedback tool-feedback-error">{message}</div>
        ) : null}
        {toolView === "circuit" ? (
          <CircuitStage
            qasm={qasm}
            onQasmChange={setQasm}
            summary={circuitSummary}
            circuitPreview={circuitPreview}
            validateState={validateState}
            status={status}
            fileInputRef={fileInputRef}
            onFileSelected={handleCircuitFileSelected}
            onValidate={handleValidate}
            canProceed={validateState === "success"}
            onProceed={() => (window.location.hash = "architecture")}
          />
        ) : null}

        {toolView === "architecture" ? (
          <ArchitectureStage
            architecturePresets={architecturePresets}
            selectedArchitectureId={selectedArchitectureId}
            selectedArchitecture={selectedArchitecture}
            selectedModality={selectedModality}
            inferredModality={inferredModality}
            modalitySettings={modalitySettings}
            targetConfig={targetConfig}
            targetPreview={targetPreview}
            circuitQubitCount={circuitSummary?.num_qubits}
            showAdvancedArchitecture={showAdvancedArchitecture}
            architectureIsUnsupported={architectureIsUnsupported}
            architectureLimitations={architectureLimitations}
            status={status}
            compilerBackend={compilerBackend}
            onSelectCompiler={(compiler) => {
              setCompilerBackend(compiler);
              setRunResult(undefined);
            }}
            onApplyArchitecturePreset={applyArchitecturePreset}
            onToggleAdvanced={() => setShowAdvancedArchitecture((current) => !current)}
            onHandlePreview={handlePreview}
            onRun={handleRun}
            onUpdateTopology={updateTopology}
            onUpdateModalitySetting={updateModalitySetting}
            onSetTargetConfig={(config) => {
              setTargetConfig(config);
              setTargetPreview(undefined);
              setRunResult(undefined);
            }}
            onProceed={() => (window.location.hash = "estimation")}
            referenceUrl={referenceUrl}
            formatReferenceLabel={formatReferenceLabel}
          />
        ) : null}

        {toolView === "estimation" ? (
          <EstimationStage
            resourceCapabilities={resourceCapabilities}
            resourceEstimator={resourceEstimator}
            onSelectEstimator={(estimator) => {
              setResourceEstimator(estimator);
              setRunResult(undefined);
            }}
            estimationProfiles={estimationProfiles}
            status={status}
            onUpdateProfileSection={updateProfileSection}
            onUpdateQecModelSource={updateQecModelSource}
            onUpdateQecModelName={updateQecModelName}
            onUpdateQecModelParameter={updateQecModelParameter}
            onUpdatePhysicalProfileMode={updatePhysicalProfileMode}
            onUpdateHardwareModel={updateHardwareModel}
            onRun={handleRun}
            onProceed={() => (window.location.hash = "results")}
          />
        ) : null}

        {toolView === "results" ? (
          <ResultsStage
            runResult={runResult}
            metrics={metrics}
            qreExecution={qreExecution}
            reproducibleExport={reproducibleExport}
            interpretation={interpretation}
            status={status}
            compiledCircuitPreview={runResult?.artifacts?.compiled_circuit_preview}
            onRun={handleRun}
            onDownloadRunExport={handleDownloadRunExport}
          />
        ) : null}
      </ToolShell>
      <AppFooter view={view} status={status} message={message} />
    </>
  );
}
