---
target: frontend/src/App.tsx
total_score: 24
p0_count: 0
p1_count: 2
timestamp: 2026-07-04T05-24-12Z
slug: frontend-src-app-tsx
---
Method: dual-agent (A: 019f2b8d-7ae8-7eb0-bf67-acd53063a1ec · B: 019f2b8d-7b7b-7052-b2d8-dddc4530a8d0)

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 3 | Tool status and footer status are useful, but disabled progression still needs adjacent unlock guidance. |
| 2 | Match System / Real World | 3 | Research terminology fits the audience, but the homepage still abstracts away the concrete artifacts researchers trust. |
| 3 | User Control and Freedom | 3 | Reset and hash navigation are simple; stage backtracking is possible but not clearly explained. |
| 4 | Consistency and Standards | 2 | The Terra direction is coherent live, but source still contains older dark/glass styling and some copy feels from another product era. |
| 5 | Error Prevention | 2 | Validation gating helps, but the first screen does not make the validate-to-proceed dependency explicit enough. |
| 6 | Recognition Rather Than Recall | 3 | Stage labels are explicit; docs are too thin to support recall once users leave the tool. |
| 7 | Flexibility and Efficiency | 2 | Expert users get direct stage links but no sample circuit, preset fast path, or visible shortcut into an inspectable run. |
| 8 | Aesthetic and Minimalist Design | 3 | Calm and readable overall, but the overview cards use decorative diagrams where real evaluation evidence would carry more weight. |
| 9 | Error Recovery | 2 | Error handling exists, but parser/recovery details are not consistently surfaced at the point of action. |
| 10 | Help and Documentation | 1 | Docs currently contain one short introductory section, not operational documentation. |
| **Total** | | **24/40** | **Acceptable foundation; not yet research-grade confidence.** |

## Anti-Patterns Verdict

**LLM assessment**: The app does not immediately read as generic AI slop. The warm Terra palette, clear stage navigation, and local research framing are credible. The residue is in the composition: hero, pill label, three overview cards, abstract diagrams, and CTA blocks are safe product-page grammar. For QCE, the strongest design language should come from real artifacts: circuit summaries, topology constraints, compiler choices, QRE assumptions, and exported run records.

**Deterministic scan**: The detector returned `[]` for `frontend/src/App.tsx`. Finding count: 0. No rule names, no locations, and no false positives.

**Visual overlays**: No reliable user-visible overlay is available. The evidence agent confirmed the app serves `HTTP 200` at `http://127.0.0.1:4173`, but browser overlay injection could not run because no dedicated browser navigation/evaluate/screenshot API was exposed and local `playwright` / `puppeteer` packages were unavailable.

## Overall Impression

QCE has a workable visual base and a coherent tool shell. The homepage and docs lag behind the actual product: they explain the workflow in broad terms, but they do not yet prove the scientific boundaries or show the inspectable artifacts that would make a skeptical researcher trust it quickly.

## What's Working

- The Terra palette is a strong fit for this product. It avoids neon "quantum" visual tropes and gives the app a calmer research-workspace tone.
- The tool shell has the clearest UX in the app: explicit stages, boxed readable surfaces, and one gated primary run action.
- The homepage hero is directionally right. It talks about hardware assumptions and evaluation rather than vague productivity claims.

## Priority Issues

**[P1] Docs CTA overpromises**
Why it matters: A researcher clicking Docs expects input formats, architecture presets, compiler routing, estimator boundaries, unsupported paths, and reproducible exports. They currently get a short intro.
Fix: Build Docs into a task manual with sections for Inputs, Architecture presets, Compiler routing, QRE assumptions, Known unsupported paths, and Reproducible exports. Add one small end-to-end example.
Suggested command: `$impeccable harden`

**[P1] Homepage overview is too generic for a research-grade tool**
Why it matters: The three cards describe stages, but they do not demonstrate rigor. Compiler engineers need to see what is inspectable.
Fix: Replace or supplement abstract diagrams with real UI/data fragments: sample QASM summary, topology preview, QRE assumption record, compiled-depth delta, or export snippet.
Suggested command: `$impeccable bolder`

**[P2] Homepage stage model does not match the tool model**
Why it matters: Homepage presents three stages; the tool has four, including Results. That makes results/export feel like an afterthought.
Fix: Either make the homepage overview a four-step flow or label the first three as configuration stages followed by results/export.
Suggested command: `$impeccable clarify`

**[P2] Visual system still has stale dark/glass residue**
Why it matters: The product brief avoids flashy tech tropes. Old dark/glass classes in CSS can resurface and make credits, docs, or future sections feel inconsistent.
Fix: Normalize cards, chips, docs, and credits surfaces onto Terra tokens. Reserve dark surfaces only for functional code/QASM preview.
Suggested command: `$impeccable colorize`

**[P3] First tool screen should explain its dependency gate**
Why it matters: "Proceed to Architecture" is disabled until validation, but the user has to infer that dependency.
Fix: Add a small inline note near the disabled action: "Validate circuit to continue." Surface parser messages locally when validation fails.
Suggested command: `$impeccable clarify`

## Persona Red Flags

**Alex, compiler engineer / power user**: Wants to jump into architecture mapping with a known example. Red flags: no sample circuit fast path, no keyboard-oriented shortcut, and no visible compiler/backend boundary from the homepage.

**Jordan, first-time researcher**: Understands the domain but not this tool. Red flags: Docs are too short to explain what happens after launch, and the disabled proceed state relies on inference.

**Sam, hardware/team evaluator**: Needs confidence that architecture claims are inspectable. Red flags: homepage says "hardware assumptions you specify" but does not preview topology constraints, support status, routing artifacts, or exportable run records.

**Domain-specific researcher**: Needs scientific humility and exact boundaries. Red flag: some older source copy around credits/frameworks risks overstating real provider datasets or calibration support if surfaced unchanged.

## Minor Observations

- The sticky footer/status bar is useful in the tool, but on home/docs it makes the sparse docs page feel unfinished.
- `TECHNICAL DOCS` should behave like a compact label, not a wide form-like pill.
- `Initialize pipeline` is colder than `Launch evaluator`; command vocabulary should be consistent.
- The homepage overview cards start below the first fold at some common laptop heights, delaying the research-specific content.

## Questions to Consider

- What would the homepage look like if it showed one real run artifact instead of three illustrative cards?
- Should Docs be a trust manual rather than an explainer page?
- Is QCE's signature visual language topology and assumption records rather than cards and icons?
- What would make a skeptical compiler engineer believe the tool is honest within 15 seconds?
