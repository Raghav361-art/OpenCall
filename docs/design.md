# OpenCall Design Specification

Derived from reading the UI source of `OpenWhispr/openwhispr` (MIT License), cloned read-only into `/tmp/openwhispr-ref`. We follow its visual language and structural clarity while keeping OpenCall's own name, copy, icons, and architecture (no code, branding, or illustrations copied).

---

## 1. Colour Tokens (Light & Dark Themes)

Both themes are defined via CSS custom properties, with light as the clean default and `.dark` toggling charcoal surfaces (respecting system preference and a user toggle in Settings).

| Token | Light | Dark | Usage |
| --- | --- | --- | --- |
| `--surface-primary` | `#ffffff` | `#0f0f0f` | Main page canvas, cards, dialogs |
| `--surface-secondary` | `#f7f7f7` | `#1a1a1a` | Sidebar rail, subtle fills, inputs (dark) |
| `--surface-tertiary` | `#e6e6e6` | `#262626` | Secondary hover fills, disabled primary, pills |
| `--text-primary` | `#000000` | `#ffffff` | Headings, labels, primary copy |
| `--text-secondary` | `#656565` | `#a3a3a3` | Descriptions, timestamps, nav idle |
| `--text-tertiary` | `#969393` | `#868686` | Placeholders, muted metadata |
| `--text-on-solid` | `#ffffff` | `#ffffff` | Labels on solid brand/status buttons |
| `--border-default` | `#e3e3e3` | `#303030` | Hairline borders & card dividers |
| `--border-hover` | `#d4d4d4` | `#3d3d3d` | Input/card hover border |
| `--border-focus` | `#4577e9` | `#4577e9` | Focus ring & active input border |
| `--brand-solid` | `#4577e9` | `#4577e9` | Primary CTA, active nav icon, active ring |
| `--brand-surface` | `#f2f6ff` | `#151c2a` | Highlighted info panels & active tints |
| `--brand-border` | `#dae5fd` | `#233968` | Border for highlighted brand panels |
| `--brand-text` | `#2e58b1` | `#9cbeff` | Text/links inside brand-tinted surfaces |
| `--green-solid` | `#049041` | `#049041` | Ready/connected indicator & success |
| `--green-surface` | `#f0f9f2` | `#122015` | Success banner & OK status pill |
| `--green-border` | `#d5ecd9` | `#0e4721` | Success border |
| `--green-text` | `#007132` | `#89d298` | Success text |
| `--amber-solid` | `#d97706` | `#d97706` | Warning / setup incomplete dot |
| `--amber-surface` | `#fffbeb` | `#271c0e` | Warning banner background |
| `--amber-border` | `#fde68a` | `#60390b` | Warning border |
| `--amber-text` | `#92400e` | `#fbbf24` | Warning text |
| `--red-solid` | `#de3b3d` | `#de3b3d` | Hang up / delete / error |
| `--red-surface` | `#fff3f2` | `#281715` | Error banner background |
| `--red-border` | `#fcddd9` | `#612623` | Error border |
| `--red-text` | `#a12f2f` | `#fda19a` | Error text |
| `--state-hover` | `rgba(0,0,0,0.05)` | `rgba(255,255,255,0.06)` | Ghost button / row hover wash |
| `--state-scrim` | `rgba(0,0,0,0.6)` | `rgba(0,0,0,0.6)` | Modal backdrop |

**Primary CTA gradient**: `linear-gradient(180deg, #5588f0 0%, #3466e2 100%)` with subtle top inner rim (`inset 0 1px 0 rgba(255,255,255,0.55)`).

---

## 2. Typography

- **Sans stack** (note: OpenWhispr uses licensed `Yowza` with `Noto Sans` / `Inter` fallback; OpenCall uses **Inter** / system UI stack):
  `"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
- **Monospace** (timers, tool identifiers, env keys, commands):
  `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace`
- **Scale** (tight macOS-desktop proportions):
  - Page title (`h1`): `24px / 1.25`, weight `600`, tracking `-0.02em`
  - Landing hero `h1`: `clamp(36px, 5vw, 52px) / 1.08`, weight `600`, tracking `-0.025em`
  - Section heading (`h2`): `18px / 1.35`, weight `600`
  - Card title (`h3`): `13px–14px / 1.4`, weight `600`
  - Body / inputs / buttons: `14px / 1.45` (compact rows & sidebar items: `13px`)
  - Descriptions / hints / badges: `12px / 1.45`
  - Sidebar group labels: `10px`–`11px`, uppercase, tracking `0.06em`, weight `600`, `--text-tertiary`

---

## 3. Spacing, Radii, Borders & Elevation

- **Border radius** (ultra-tight desktop style):
  - Small tags/badges: `4px` (`--radius-sm`)
  - Inputs, textareas, selects, icon buttons: `6px` (`--radius-md`)
  - Cards, panels, settings groups: `8px`–`10px` (`--radius-lg`)
  - Dialogs & major inset containers: `12px` (`--radius-xl`)
  - Text-label buttons & status pills: `9999px` (capsule pill)
- **Borders**: Crisp `1px solid var(--border-default)` (no heavy outlines or neon glows).
- **Elevation**:
  - Light cards: `0 1px 2px rgba(0, 0, 0, 0.04)`
  - Dark cards: `0 1px 3px rgba(0, 0, 0, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.03)`
  - Dialogs: `0 24px 48px -12px rgba(0, 0, 0, 0.18)` (dark: `0.45`)
- **Spacing**: Generous breathing room between labelled cards (`16px`–`20px` vertical gap); `16px`–`20px` card inner padding; `24px`–`32px` page padding.

---

## 4. Layout & Navigation Patterns

### Grouped Sidebar (`220px` fixed on desktop, `--surface-secondary` rail)
```text
[ OpenCall brand mark ]

CALLS
  New call
  Live call        (live dot when active)
  History

ASSISTANT
  Instructions
  Tools
  Schedule

INBOX
  Messages         (count badge when > 0)

SYSTEM
  Setup            (amber dot when items missing)
  Settings

[ Theme toggle: Light / Dark ]  [ Back to home ]
```
- Row height: `32px`, `px-2.5`, `rounded-md`, `13px` label, `16px` monochrome outline icon.
- Active state: soft blue wash (`rgba(69,119,233,0.10)`), `--brand-solid` icon, medium-weight `--text-primary` label.
- **Mobile (`≤ 860px`)**: Top compact bar with hamburger menu button opening the grouped sidebar as a slide-over drawer over `--state-scrim`.

### Page Anatomy (One page, one job)
1. **Header**: Title (`h1`) + concise one-line plain-language description.
2. **Cards**: Each logical group of controls lives in its own bordered, labelled card (`SettingsGroup` / `SettingsPanel` style) separated by `16px`–`20px` gap.
3. **One primary button per page** (capsule brand-blue gradient button). Secondary actions use `outline`, `secondary`, `ghost`, or `destructive`.

### Key Page Layouts
- **New call**:
  - Card 1: *Recipient & greeting* — Telegram `@username` or phone, optional custom greeting, automatic AI + transcription disclosure preview (always shown).
  - Card 2: *Assistant instructions* — concise read-only summary of current instructions + link to **Instructions** page.
  - One primary button: **Start call** (redirects to Live call).
- **Live call**:
  - Two-column desktop layout:
    - **Main area (left, fluid)**: Live two-way transcript + typed "Say something" bar at the bottom.
    - **Side panel (right, `280px`)**: Call status pill, elapsed duration timer, simple vertical **Stages** checklist (`Listening`, `Thinking`, `Speaking`) driven by real SSE events, and destructive **Hang up** button.
- **History**: Separate card per past call with target, date, duration, status badge, and expandable transcript.
- **Instructions**: Dedicated editor card for base assistant instructions (persisted via `/api/instructions`, with reset-to-default secondary action and one primary **Save instructions** button).
- **Tools**:
  - Three separate sections (each its own panel/card): **Built-in tools**, **Custom tools**, and **Python plugins**.
  - One primary **Add tool** button opens a clean modal **Dialog** (backdrop scrim, Escape to close, accessible focus trap, form validation inside).
- **Schedule**: Single labelled card editor with character counter and **Save schedule** primary button.
- **Messages**: Clean inbox list panel with empty, loading, and error states.
- **Setup**: First-run checklist card showing Python, env keys, Telegram session, Kokoro files, and FFmpeg with actionable hints and **Re-check** button.
- **Settings**: Labelled preference cards for **Appearance** (Light / Dark / System theme) and **Server & privacy** (read-only loopback address, disclosure rule, secret storage notice).
- **Landing page (`/`)**: Clean light/dark surface using the exact same tokens, with distinct well-spaced sections: **Hero (What it is)**, **How it works**, **Features**, **Privacy & consent**, and **Setup** (two commands), plus one primary CTA (`Open console`).

---

## 5. Motion & Accessibility

- Transitions: `150ms ease` for colour/border/background changes; `200ms cubic-bezier(0.23, 1, 0.32, 1)` for dialog/drawer entry.
- `prefers-reduced-motion: reduce`: drops transforms/keyframes, keeps crisp opacity/colour state transitions.
- Keyboard accessible: full tab order, Escape closes mobile menu & Add Tool dialog, visible `2px` `--border-focus` focus rings.
- High contrast in both light and dark themes; zero fake stats, testimonials, or real personal data.
