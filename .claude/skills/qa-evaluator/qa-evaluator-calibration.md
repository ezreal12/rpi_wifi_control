# Design 4-Criterion Calibration (12 Few-Shot Examples)

Per v2 §12.3 / Appendix Q.2. Four criteria × three anchor scores (1 bad, 3 middle, 5 excellent) = 12 calibration cases. Each evaluator loads this file on every run to anchor subjective judgment against concrete references.

All scoring is on a 1.0~5.0 scale in 0.5 increments. The three anchors below pin the extrema and midpoint; intermediate scores interpolate.

---

## Design Quality

### Example DQ-1: Score = 1/5 — Typographic hierarchy collapse

Screenshot shows a marketing landing where H1, H2, body, and CTA button share the same 16px size and identical gray color; the reader cannot distinguish primary message from supporting copy. Gutters vary between 8px and 37px with no rhythm. Background is flat #FFFFFF with no supporting color; buttons sit on the same plane as text. A museum curator would not stop to read. The page reads as an un-styled HTML export rather than a designed artifact.

**Representative failure**: no visual entry point; user eye has no path.
**Reasoning**: Hierarchy, rhythm, and contrast — the three primitives of design — are all absent. Score 1 is the floor reserved for fundamentally broken visual communication.

### Example DQ-2: Score = 3/5 — Clean but generic SaaS landing

Screenshot shows a coherent three-color palette (primary blue, neutral gray, white), consistent 4-level typography hierarchy, and a predictable hero-features-testimonials-CTA layout. Spacing follows an 8px grid. Nothing breaks, but nothing surprises: the page could be any of fifty Stripe-adjacent B2B landings. A curator would file it under "competent vernacular". Originality is weak but the execution respects its own template.

**Representative strength**: consistent system, no visual bugs.
**Reasoning**: Score 3 is "professionally competent, creatively inert". Moves to 4 require at least one intentional design risk (asymmetric layout, custom illustration, opinionated type pairing).

### Example DQ-3: Score = 5/5 — Cohesive editorial grid with intent

Screenshot shows an asymmetric 12-column editorial grid with a custom display serif paired against a mono caption face, five-level typographic hierarchy with optical kerning adjustments, and a restrained 4-color palette where accent color appears only on interactive affordances. White space is load-bearing; negative shapes echo the headline letterforms. A museum curator would ask who designed it. Every element justifies its position.

**Representative strength**: every design decision is legible and intentional.
**Reasoning**: Score 5 is reserved for work that communicates design intent at every level. The curator test passes without hesitation.

---

## Originality

### Example OG-1: Score = 1/5 — AI slop pattern (all five markers)

Screenshot shows white rounded cards floating on a purple-to-blue gradient, centered landing with oversized title and small subtitle, three-column feature row with left icon/center title/right description, default shadcn/ui Button and Card components, and dark-mode toggle yielding purple accent. Every element maps directly to the five canonical AI slop markers in v2 §12.4. No custom visual decisions are visible anywhere on the page.

**Representative failure**: full slop bingo — template reliance absolute.
**Reasoning**: Score 1 triggers automatically when three or more v2 §12.4 slop markers are present. Here all five are visible.

### Example OG-2: Score = 3/5 — Partial customization on shadcn defaults

Screenshot shows shadcn/ui Card and Button components with a custom accent color (amber replacing default blue) and a slightly tighter border radius (6px replacing 8px). Layout, typography, and component composition remain default. The designer clearly opened the config file but did not reach for a sketchbook. Output is recognizable as "shadcn with a tint".

**Representative mix**: token-level customization present, composition-level absent.
**Reasoning**: Score 3 is "template with tweaks". Moves to 4 require composition-level divergence (custom component built from primitives, not restyled defaults).

### Example OG-3: Score = 5/5 — Distinctive voice, outside training distribution

Screenshot shows a 3D perspective gallery with cursor-tracked parallax, a custom marquee ticker using variable-width glyphs, and a navigation model that abandons the top-bar paradigm entirely for a radial selector anchored to pointer. Visual language does not map to any recognizable 2024–2025 template. Could plausibly appear on Awwwards Site of the Day.

**Representative strength**: breaks the model's default visual distribution.
**Reasoning**: Score 5 requires evidence that the designer reached outside the training corpus — novel interaction paradigm or a visual identity that does not reduce to known templates.

---

## Craft

### Example CR-1: Score = 1/5 — Broken animation and alignment chaos

Screenshot shows hover transitions at mismatched durations (50ms, 400ms, 1.2s on neighboring elements), shadows with different blur/spread ratios on cards in the same row, rounded corners varying between 4px, 8px, and 12px without system, and text baselines misaligned by 2–5px across adjacent columns. Interaction feels jittery; the page reads as assembled from mismatched parts.

**Representative failure**: no token system, no motion system.
**Reasoning**: Score 1 indicates absence of the mechanical discipline — tokens, grids, timing — that distinguishes craft from improvisation.

### Example CR-2: Score = 3/5 — Decent but generic execution

Screenshot shows consistent 8px spacing grid, uniform 200ms ease-out transitions, and shadow tokens applied from a two-level system. Typography tracking is acceptable at body sizes but display sizes lack optical adjustment. Color harmony holds within the palette but accent intensity fluctuates. Overall execution is competent vernacular — nothing breaks, nothing delights.

**Representative mix**: system present, refinement absent.
**Reasoning**: Score 3 is "passes code review, fails ship review". Moves to 4 require per-size optical adjustments and motion that reinforces hierarchy.

### Example CR-3: Score = 5/5 — Awwwards-level timing and polish

Screenshot (with motion capture) shows a cascading 60ms stagger on list reveals, cubic-bezier(.2,.8,.2,1) timing that echoes across all transitions, optical kerning tuned per display size, color temperature coherent across the full palette (warm neutrals, cool accents), and micro-interactions on every interactive surface. Apple Ship Review would pass this without notes.

**Representative strength**: every mechanical detail reinforces the design intent.
**Reasoning**: Score 5 is the Apple/Awwwards ceiling — craft is the medium of design, not an afterthought.

---

## Functionality

### Example FN-1: Score = 1/5 — Crash on edge case, no recovery

Evaluator enters an empty email into the signup field and clicks submit. The page throws an uncaught TypeError in the console (`Cannot read properties of undefined (reading 'trim')`), the form freezes, and no error message appears in the UI. Refresh is the only recovery. `axe-core` scan reports 7 serious accessibility violations including missing form labels and keyboard traps.

**Representative failure**: unrecoverable crash on routine input.
**Reasoning**: Score 1 is reserved for behavior that blocks the primary user flow. Always scored as `severity=hard_failure`.

### Example FN-2: Score = 3/5 — Core works, edges fail silently

Happy-path signup succeeds and lands the user on dashboard. However: submitting with a mistyped email shows no error (server returns 400 but UI stays idle), pressing Enter in the password field does not submit the form, and three accessibility violations are present (low-contrast placeholder, missing aria-live on error region, tab order skips the consent checkbox). No crashes, but trust is eroded.

**Representative mix**: primary path clean, edges degraded.
**Reasoning**: Score 3 is "shippable to beta, not to GA". Moves to 4 require all edge cases handled gracefully and accessibility clean.

### Example FN-3: Score = 5/5 — Full axe clean and graceful degradation

All 12 acceptance_criteria testable_behaviors pass on Playwright MCP replay. `axe-core` scan is clean (zero violations). Offline mode shows a cached banner and queues mutations. Invalid inputs produce inline, aria-live-announced errors within 150ms. Keyboard navigation reaches every affordance in logical order. Error boundaries catch unexpected throws and offer recovery.

**Representative strength**: failure modes are designed, not accidental.
**Reasoning**: Score 5 requires not just "works" but "recovers gracefully from everything the evaluator can throw at it". This is the functionality ceiling the Sprint Contract targets.
