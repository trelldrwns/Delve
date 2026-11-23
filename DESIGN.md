# Delve: Design System and Interaction Spec

> The source of truth for how Delve looks, moves and feels. Pair it with `MAIN_PROMPT.md`, which says what to build.
>
> The user will send component and visual refinements **after the initial build**. Until then, build exactly to this spec, keep every value in tokens, and make components easy to restyle.

---

## 1. Principles

1. **Quiet by default.** Content leads: words, papers, people. Chrome recedes. Hairlines, not boxes. One accent colour.
2. **Gold is a signal, not a theme.** Chanakya gold marks what is *active, saved, important or yours*. If everything is gold, nothing is.
3. **Motion explains cause and effect.** Things move from where they came from and go back where they belong. Motion never decorates for its own sake and never blocks input.
4. **App, not website.** Instant feedback, optimistic updates, gestures, skeletons, no layout jumps. It should feel installed even in a browser tab.
5. **Thumb-first, then cursor.** Primary actions sit within reach at the bottom on mobile. Desktop adds keyboard shortcuts and hover affordances, without a separate design.
6. **Scholarly, not stuffy.** Clean sans for the interface. A refined serif marks *research content* (paper titles, abstracts) so you always know when you're reading a paper.

**References:** Threads (flow, thread lines, hairlines, profile tabs), iOS sheet physics, Linear/Raycast (command surface feel).

---

## 2. Colour tokens

The palette is a monotone of warm neutrals, plus **Chanakya gold `#AC8500`**. All pairs below were checked for WCAG contrast.

### Light theme

| Token | Value | Use |
|---|---|---|
| `--bg` | `#FAFAF7` | App background |
| `--surface` | `#FFFFFF` | Sheets, dock, popovers, cards where needed |
| `--surface-2` | `#F2F2EE` | Inputs, pressed states, skeleton base |
| `--hairline` | `#E6E5DF` | Dividers, borders |
| `--text` | `#0C0C0B` | Primary text |
| `--text-muted` | `#6B6B66` | Secondary text, meta (5.1:1 on bg) |
| `--text-faint` | `#9A9A94` | Placeholders and disabled only (not for content) |
| `--gold` | `#AC8500` | **Fills, icons, focus rings, active indicators.** 3.3:1 on bg, so it passes for UI and large text **but not body text** |
| `--gold-text` | `#8A6A00` | Gold *text* on light backgrounds (4.85:1, AA) |
| `--gold-soft` | `rgba(172,133,0,0.10)` | Tinted backgrounds (selected chip, resolved badge bg) |
| `--on-gold` | `#0C0C0B` | Text or icon on a gold fill (5.7:1). **Never white on gold** (3.4:1). |
| `--danger` | `#B42318` | Destructive actions, errors |
| `--success` | `#3F6B3A` | Rare; prefer gold for "resolved" |

### Dark theme

| Token | Value | Use |
|---|---|---|
| `--bg` | `#0C0C0B` | |
| `--surface` | `#161615` | |
| `--surface-2` | `#1F1F1D` | |
| `--hairline` | `#2A2A27` | |
| `--text` | `#F2F2EE` | |
| `--text-muted` | `#9A9A94` | 6.9:1 |
| `--text-faint` | `#6B6B66` | Placeholders and disabled only |
| `--gold` | `#AC8500` | 5.7:1 on bg, so it's fine for icons and also text |
| `--gold-text` | `#C9A43A` | The lighter "hint of light gold" for text on dark (8.3:1) |
| `--gold-soft` | `rgba(201,164,58,0.14)` | |
| `--on-gold` | `#0C0C0B` | |
| `--danger` | `#F04438` | |

### Gold usage rules

**Gold is for:**
- the active dock item indicator
- the saved/bookmarked state
- the upvoted state
- focus rings
- the "Resolved" badge
- the Ask Delve accent
- the primary button fill (sparingly: one per screen)
- trend and spike markers
- the single highlighted series in charts
- the brand wordmark dot

**Rules:**
- Keep gold to roughly 5% of any screen.
- Never use `--gold` for body text on a light background; use `--gold-text`.
- Never use gold for errors or warnings.

**Theme:** follow the system theme by default, with a manual override in Settings. The theme switch crossfades over 200 ms with no flash on load (inline the theme script in `index.html`).

**Charts (admin):** a grayscale ramp (`#0C0C0B` → `#E6E5DF` in light, inverted in dark) for context series, and gold for the focus series. Sequential heatmaps run from `--surface-2` to `--gold`. Never more than one gold series per chart.

---

## 3. Typography

All fonts are **provisional**; the user may change them after the first build. Self-host via `@fontsource-variable/*` or the `geist` package, never Google Fonts at runtime.

| Role | Font | Notes |
|---|---|---|
| UI | **Geist Sans** (variable) | Everything interface |
| Research content | **Newsreader** (variable, optical sizes) | Paper titles, abstracts, quoted passages in Ask Delve |
| Data / IDs | **Geist Mono** | DOIs, arXiv IDs, metrics in admin, eval tables |

**Scale** (mobile, then desktop at ≥1024 px):

| Token | Size / line-height | Weight | Use |
|---|---|---|---|
| `display` | 28/34 → 34/40 | 600 | Profile names, admin page titles |
| `title` | 20/26 → 22/28 | 600 | Screen titles, post titles |
| `paper-title` | 17/23 (serif) | 500 | Paper titles in cards |
| `body` | 15/22 → 16/24 | 400 | Posts, comments |
| `abstract` | 16/26 (serif) | 400 | Paper detail abstract |
| `meta` | 13/18 | 400–500 | Handles, timestamps, counts |
| `micro` | 11/14 | 600, +0.02em tracking, uppercase | Badges, section labels |

Use tabular numbers (`font-variant-numeric: tabular-nums`) for counts and metrics. Body measure is 60–72 characters max.

The wordmark is "delve" in lowercase Newsreader italic, with a small gold dot after it ("delve·"). Use the wordmark only, with no mascot or icon art. The PWA icon is a gold dot on near-black.

---

## 4. Space, shape, elevation, layout

- **Spacing:** 4-pt scale: `4, 8, 12, 16, 20, 24, 32, 40, 56, 72`. Screen gutters are 16 mobile, 24 tablet, 32 desktop.
- **Radii:**

  | Element | Radius |
  |---|---|
  | Chips | 8 |
  | Inputs and buttons | 12 |
  | Cards / paper attachments | 16 |
  | Sheets (top corners) | 24 |
  | Dock and avatars | full |

- **Elevation:** almost flat. Only floating layers get shadow:
  - dock: `0 8px 24px rgba(0,0,0,0.08)` light, `0 8px 24px rgba(0,0,0,0.5)` dark
  - sheets and popovers: a slightly stronger shadow
  - everything else uses hairlines
- **Blur:** the dock and the sticky header use `backdrop-filter: blur(20px) saturate(140%)` over a `--surface` at 80% opacity, with an opaque fallback when blur isn't supported.
- **Touch targets** are at least 44 × 44. Icons come from **lucide-react**, stroke 1.75, 22 px in the dock and 20 px in action rows.

### Breakpoints and shells

| Width | Layout |
|---|---|
| **< 640** (mobile) | Sticky header (wordmark left; bell + avatar right), single column, **floating dock** at the bottom with a safe-area inset |
| **640–1023** (tablet) | Same, content max-width 640, centred |
| **1024–1279** (desktop) | Centred content column at 640–680. The floating dock stays (bottom-centre) as the consistent signature nav. The header keeps the bell and avatar. |
| **≥ 1280** (wide) | Adds a **right context panel** (320): Trending topics, Who to follow, Your collections |

**Admin** uses its own `AdminShell`: a left sidebar for the admin pages, a wide content area, and no dock. A "Back to Delve" link sits at the top of the sidebar.

> **To confirm with the user after the build:** keep the dock on desktop (current spec), or switch desktop to a Threads-style left icon rail.

---

## 5. Motion system

Use **Motion** (motion.dev, formerly Framer Motion). All values are tokens in `src/design/motion.ts`.

| Token | Value | Use |
|---|---|---|
| `dur.instant` | 100 ms | Press feedback, colour changes |
| `dur.fast` | 160 ms | Icon swaps, small fades |
| `dur.base` | 240 ms | Most enters and exits |
| `dur.slow` | 360 ms | Page transitions, large surfaces |
| `ease.out` | `cubic-bezier(0.2, 0, 0, 1)` | Enters |
| `ease.in` | `cubic-bezier(0.4, 0, 1, 1)` | Exits (shorter than enters) |
| `spring.snappy` | stiffness 520, damping 38, mass 1 | Dock morph, tab indicators, toggles |
| `spring.gentle` | stiffness 300, damping 32 | Cards and shared elements |
| `spring.sheet` | stiffness 380, damping 40 | Sheets, drawers, drag release |
| `spring.pop` | stiffness 600, damping 18 | Upvote and save "pop" (scale 1 → 1.18 → 1) |

### Patterns

| Pattern | Spec |
|---|---|
| **Press feedback** | Everything tappable scales to 0.97 on press (`dur.instant`). The dock items also get a 0.92 icon squash. |
| **Optimistic toggles** | Upvote and save flip immediately with `spring.pop` plus a gold fill. On a server error, revert and show a toast. |
| **Tabs** | Underline or pill indicator slides between tabs via `layoutId` (`spring.snappy`). Content crossfades with an 8 px x-shift in the swipe direction. Tabs are swipeable on mobile. |
| **Push navigation** (list → detail) | Incoming page slides in from 24 px right and fades in (`dur.slow`, `ease.out`). The previous page shifts 8 px left and dims slightly. Back reverses it. iOS-style edge swipe-back where feasible. |
| **Shared element** | Paper title and source badges morph from the card to the detail header (`layoutId`, `spring.gentle`). Same for the avatar from post to profile. |
| **Lists** | First paint staggers rows 30 ms apart, max 8 rows, 8 px rise + fade. Later updates don't stagger. New posts arriving at the top show a "N new posts" pill; tapping it scrolls to top and inserts them with a height animation. |
| **Sheets** | Drag handle. They follow the finger 1:1, rubber-band past the bounds, and dismiss when velocity > 500 px/s or the sheet is dragged past 35% of its height. A backdrop dims to 40%. |
| **Skeletons** | Shapes match the final layout exactly. A shimmer at 1.2 s per cycle, with low contrast (`--surface-2` → `--hairline`). Never use spinners for content. A spinner is allowed only inside buttons during submit. |
| **Pull to refresh** (mobile feeds) | Custom indicator: a gold dot that stretches into a short line as you pull, then spins once. |
| **Dock on scroll** | Hides on scroll down (translateY + fade, `dur.base`) and returns on any scroll up or when scroll stops at the top. Never hidden while the search is open. |
| **Toasts** | Rise from just above the dock, auto-dismiss after 3 s, swipe to dismiss. |
| **Ask Delve streaming** | Tokens appear in short fades (no typewriter cursor gimmick). Citation chips scale in when their `[n]` arrives. |

**Reduced motion** (`prefers-reduced-motion: reduce`):
- replace translations and morphs with ≤120 ms opacity fades
- turn off shimmer (static skeleton)
- turn off parallax and stagger

**Performance:**
- animate only `transform` and `opacity` (and Motion layout animations)
- set `will-change` only during the animation
- the target is 60 fps on a mid-range Android phone

---

## 6. Signature interaction: the floating dock and search

### 6.1 Dock (collapsed)

- A floating pill, centred horizontally, 12 px above the bottom safe-area inset. Height 56. It sizes to its content (it is not full-bleed).
- Contents, left to right: **Home · Commons · Library · Compose (+)**, a hairline vertical separator, then **Search** (magnifier in a 40 px circle with a `--surface-2` fill).
- **Active item:** the icon is drawn in `--text` with filled weight, and a 4 px **gold dot** sits under it, sliding between items via `layoutId` (`spring.snappy`). Inactive icons use `--text-muted`.
- **Compose** opens the compose sheet (mobile) or dialog (desktop) and is never "active".
- The dock is a `<nav aria-label="Primary">`, and each item has a label (visible as a tooltip on desktop hover).

### 6.2 Expanding into search

**The mental model:** the bottom bar *becomes* the search bar.

**Tap (mobile):**
1. In the **same click handler**, synchronously call `inputRef.current.focus()`. This is what makes iOS Safari open the keyboard.
   - The input must already be in the DOM and focusable. It cannot be `display:none` or `visibility:hidden`. Render it inside the search button area at zero width and `opacity:0`, and make it `pointer-events:none` until open.
   - Then set `open = true`.
2. The dock container animates its layout (`layout`, `spring.snappy`) from content-width to **full width minus 12 px margins**.
3. The Home/Commons/Library/Compose icons fade and shrink out (opacity 0, scale 0.85, staggered 20 ms from the search end outward).
4. The search circle stretches into the input field. The magnifier slides to the left inside the field. A clear (×) button and a **mode toggle** appear on the right: a segmented control reading **Search | Ask**, with the Ask side tinted gold when active.
5. Behind the bar, the **search surface** grows upward from the dock to fill the viewport, sitting on `--bg` with a subtle top fade. The current page dims and scales to 0.98.

**Keyboard avoidance:**
- Listen to `window.visualViewport` `resize` and `scroll`. Position the bar at `visualViewport.height + visualViewport.offsetTop - barHeight - 8`, so it **rides just above the keyboard**.
- The results area is the space above the bar and scrolls on its own.
- Also set `<meta name="viewport" content="..., interactive-widget=resizes-content">` for Android Chrome.
- Lock body scroll while open.

**Content before typing:**
- Recent searches (chips; clearable)
- **Trending topics** (F7, with a small gold spark on spiking ones)
- "Try asking" suggestions derived from the user's interests

**While typing:**
- Debounce 150 ms and abort in-flight requests.
- Skeleton rows appear immediately.
- Results show as **four sections in this order: Papers, From the Chanakya library, People, Posts**, each with 3–4 items and a "See all" link.
- A filter chip row (All · Papers · Library · People · Posts) is pinned at the top of the results area. Tapping a chip shows that panel in full, with a crossfade.
- Live federated papers stream into the Papers section when they arrive, with a subtle "+3 from OpenAlex" fade-in, and never reorder items the user is looking at.

**Ask mode:**
- The placeholder becomes "Ask a research question…". Enter submits.
- The results area becomes the **answer view**:
  - the question echoes at the top
  - the answer streams in, with citation chips `[1]` drawn as gold-outlined pills
  - below it, a horizontal strip of **passage cards** (serif text, title, year)
  - tapping a chip scrolls to the passage and highlights it
  - footer: provider and model in `meta` text, plus "Regenerate with local model"

**Dismiss:**
- the × button when the input is empty, or a separate "Cancel" text button
- swipe down on the bar or the results header (`spring.sheet`)
- Esc, or the Android/browser back button: push a history state when the search opens, and close it on `popstate`
- Reverse animation: the bar shrinks back into the circle, the icons return, the keyboard is dismissed (`blur()`), and the query is kept for 60 s so reopening restores it.

**Selecting a result:** push-navigate to the detail page. The search closes behind it, and Back returns to the open search with the query and scroll position intact.

### 6.3 Desktop behaviour

- Click the dock search, or press `/` or **⌘K / Ctrl+K**.
- The dock morphs into the input, and the search surface opens as a **centred layer**: max-width 720, top offset 12vh, with a backdrop blur and dim.
- Same sections, chips and Ask mode. Keyboard navigation: ↑/↓ through results, Enter to open, Tab cycles sections, ⌘Enter switches to Ask with the current text.

---

## 7. Screens (each needs loading, empty and error states)

| Screen | Key content | Empty state |
|---|---|---|
| **Sign in / Sign up** | Wordmark, email, password, role picker on sign-up. Calm, centred. | n/a |
| **Onboarding** (4 steps, progress dots in gold) | Role → School (6 large tappable rows) → Interests (chips grouped by school, search, free text) → Follow suggestions (people and topics, "Follow all" option) | n/a |
| **Home** | Header; tabs **For you / Following**; post list; desktop right panel at ≥1280 | "Follow a few people or topics to fill this" + suggestions |
| **Commons** | Sort tabs (Hot/New/Top/Unanswered), filter row (School, Topic, Type chips with sheet pickers), post list | "No posts match these filters" + reset |
| **Topic page** | Topic name, follow button, trending badge, tabs: Discussions / Papers / People | |
| **Post detail** | Root post plus Threads-style reply tree; reply composer pinned at the bottom (replaces the dock on this screen) | "Be the first to reply" |
| **Compose** (sheet / dialog) | Type selector (segmented), title (Questions), body, tag input with suggestions, attach paper (library picker / paste URL/DOI/arXiv), Post button (gold) | n/a |
| **Library** | Tabs: **Saved / Collections / Chanakya library**; "For you" papers rail; add-by-identifier button | "Save papers from search or paste a DOI" |
| **Collection** | Name, description, privacy toggle, items with private notes | |
| **Paper detail** | Serif title, authors (linked where they're members), venue/year, source badges, abstract, Save + Add to collection, saved-by-N, cites/cited-by, **Members who saved this also saved**, related discussions, members working on this | n/a |
| **Profile** | Avatar, name, handle, role badge, school, bio, interests, links, follower counts, Follow/Edit; tabs: Posts / Replies / Library / About | Per tab |
| **Search / Ask** | §6 | "No results for 'x'" + suggestions + "Ask Delve instead" |
| **Notifications** | Grouped: Today / This week; replies, upvotes, follows, trend alerts for followed topics | "You're all caught up" |
| **Settings** | Theme, account, privacy of collections, sign out | |
| **Admin** | Overview, Topics, Collaboration, Library, Trends & alerts, Moderation, Pipeline health, Evaluation (`MAIN_PROMPT.md` §8.8) | Per page |
| **Offline / 404** | Calm illustration-free message plus "Go home" | |

**Empty states** use one line of `--text-muted` copy, one gold action, and no illustrations.

**Error states** use an inline message with a "Try again" button. A route-level error boundary covers full failures.

---

## 8. Component inventory

Build these in `src/components/`. They all read from tokens and support light and dark themes.

| Component | Spec |
|---|---|
| **Dock, SearchSurface, SearchBar, ModeToggle** | §6 |
| **Header** | Sticky, blurred; collapses its hairline on scroll |
| **PostItem** | Threads anatomy: 36 px avatar on the left, with a **2 px vertical thread line** (`--hairline`) running down from the avatar to the reply avatars. Name · handle · relative time (`meta`). A type badge for Question (with a gold-soft "Resolved ✓" once resolved). Optional title, body (clamped at 8 lines with "more"), attached PaperCard (compact), ActionRow. Hairline divider between posts, no boxes. |
| **ActionRow** | Upvote (arrow + count), Reply (count), Save (bookmark), Share. Icons 20 px, `--text-muted`, active state in gold. Counts use tabular numbers. |
| **PaperCard** | Variants: `full` (search and library), `compact` (inside posts), `row` (dense lists). Serif title (2-line clamp), authors (1 line), venue · year, **SourceBadges**, "saved by N", Save toggle. |
| **SourceBadge** | `micro` text pills: OpenAlex, arXiv, S2, RSS, Member-added. Multiple badges make dedup visible. |
| **PersonRow** | Avatar, name, school, shared-interest reason, Follow button |
| **TopicChip** | Selectable, followable, and with a trending variant (gold spark) |
| **Others** | Tabs (sliding indicator), SegmentedControl, Sheet (drag physics), Dialog, Popover ("Why this result?"), Toast, Skeleton (per component), EmptyState, ErrorState, Button (primary gold fill / secondary hairline / ghost / destructive), Input, Textarea (auto-grow), Avatar, Badge, Breadcrumbs (admin), KPI tile, chart wrappers (Recharts themed) |
| **CitationChip, PassageCard, AnswerView** | §6.2 Ask mode |

---

## 9. Accessibility

- WCAG 2.2 AA contrast. The token pairs above are pre-checked; check any new pair.
- **Focus ring:** 2 px `--gold` with a 2 px offset in `--bg`, shown for keyboard focus only (`:focus-visible`).
- Every icon button gets an `aria-label`. The dock is a nav landmark. The search surface is a `role="dialog"` with `aria-modal`, and focus is trapped while it's open.
- Results changes are announced via an `aria-live="polite"` region ("12 results").
- Full keyboard support on desktop, including ⌘K, `/`, Esc and the arrow keys in search.
- Touch targets are at least 44 px. Don't rely on colour alone: active states also change icon weight or fill.
- Respect `prefers-reduced-motion` and `prefers-color-scheme`.

---

## 10. Content and voice

- Sentence case everywhere. Short, plain labels: "Save", "Ask Delve", "Members who saved this also saved".
- Timestamps are relative ("3h", "2d") up to 7 days, then a date ("12 Nov").
- Counts abbreviate above 999 ("1.2k").
- Recommendation and search explanations are plain language: "Because you saved *Attention Is All You Need*".

---

## 11. Open design items (the user decides after the first build)

- Fonts (Geist + Newsreader are provisional)
- Dock vs left rail on desktop
- Component refinements and any extra visual polish
- Avatar style for synthetic members (initials on `--surface-2` is the default; no generated faces)
