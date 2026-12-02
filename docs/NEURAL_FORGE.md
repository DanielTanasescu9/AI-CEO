# AI-CEO — Neural Forge interface design

Neural Forge is the AI-CEO interface and design system. See [Architecture](ARCHITECTURE.md) for application structure.

## Design tokens

| Purpose | Hex | Role |
|---|---|---|
| Obsidian | `#080D14` | Main canvas / low-glare background |
| Graphite | `#15222F` | Cards / navigation surfaces |
| Titanium | `#294052` | Crisp structural dividers |
| Platinum | `#E8F4F7` | Primary readable text |
| Steel | `#A1B8C6` | Accessible secondary text |
| Ion Cyan | `#55E5E0` | Focus, selected routes, current activity |
| Electric Blue | `#638FFF` | System/AI action accent |
| Synth Violet | `#A991FF` | Intelligence and auxiliary accent |
| Signal Green | `#46D8B8` | Healthy/completed states |
| Signal Amber | `#FFC77A` | Warnings and review-required |
| Fault Coral | `#FF8493` | Errors and failed states |

Intent: futuristic industrial machine intelligence, but usable for prolonged analyst/developer sessions. Avoid decorative bloom, moving text, excessive transparent cards, thick glow, inaccessible small grey copy, circular ornaments and font CDN dependencies. Angular panels and restrained micro-grid; maintain visible focus, strong table labels, responsive company selection and stable card dimensions. Keep design tokens in CSS, not hardcoded across JavaScript; future modules must use the tokens and preserve contrast in all states.

## Implemented code and interaction contract

- Six classified navigation sections cover all original owner-visible routes without removing any route: Mission Control; Agents & Automation; Research & Engineering; Executive Office; Business Functions; System & Assurance.
- Client-side query filters only already-permitted navigation routes, with matching count and explicit empty result. It never calls an API or reveals protected pages. `/` or Control/Command+K opens search when no text field/dialog is active; Escape clears a focused query.
- Pinned pages are per-session **memory-only**; up to twelve permitted route keys, no company/user identifiers stored on disk, no persistent synced preference yet. Reordering does not duplicate routes, and viewer privileges cannot display owner-only items.
- Mobile viewport replaces the unreadable icon-only rail with a dismissible off-canvas navigation drawer. Modal Escape has priority, then search clear, then drawer close. Visible `aria-current`, `aria-expanded`, `aria-pressed` and labelled controls are present. No false claim of exhaustive WCAG or screen-reader qualification.
- Original company selector, owner authentication and all 57 route renderers are retained. The source does not add any new server-side privileges or relax tenant isolation. the test harness was adjusted for focus testing from a *visible* mobile drawer, preserving prior image evidence separately.

## Evidence and how to reproduce

Run `node --check static/app.js`, `python -m pytest -q tests/test_milestone67_design_contract.py`, `python tests/milestone67_navigation_ui.py` (real Chromium DOM but synthetic state; no HTTP), `python tests/milestone66_browser_ui_matrix.py` (57 views at three widths) and `python tests/milestone67_node_regression.py` (inherited Node frontend simulations). See recorded JSON files under `evidence/milestone67/`. A minimum set of seven primary token contrast pairs was checked statically at 4.5:1; low-contrast legacy styles can remain elsewhere and must be fixed through audited page-specific accessibility work.
