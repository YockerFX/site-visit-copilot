# SiteVisit iOS design spec

Primary user: a 60-year-old consultant, outdoors, possibly wearing gloves. Calm, monochrome, one primary
action per screen. Branding follows Reonic (see `docs/` brand notes); tokens live in
`SiteVisit/DesignSystem/ReonicTheme.swift`, components in `ReonicComponents.swift`,
`ReonicInteraction.swift` and `ReonicVisitCard.swift`.

## Tokens

| Token | Value | Use |
|---|---|---|
| canvas | #FDFDFB | Screen background |
| card | #FFFFFF + 1 pt #E4E4E7 border, radius 10, no shadow | Cards, inputs, grouped rows |
| ink | #1B1D20 | Primary pill, titles; text on it #FDFDFB |
| textBody | #3F3F46 | Body text |
| textSecondary | #52525B | Secondary text (7:1 on white, 6:1 on #F4F4F5) |
| chevron | #71717A | Chevrons, unselected radio, empty-state icons (>= 3:1 on white) |
| ring | #A1A1AA | Decorative only (unfilled progress segment, focus ring); never carries meaning |
| secondarySurface | #F4F4F5 | Secondary pill, chips, preview card |
| danger / warning / success | #C93B28 / #B45309 / #047857 | Text-safe status colours, always with icon and word |

Corner radii: cards, inputs, sheets rows 10; pills fully rounded (Capsule). No gradients, no emoji.

## Spacing scale (`ReonicTheme.Spacing`)

4 xxs, 8 xs, 12 sm, 16 md, 20 lg (= screen margin), 24 xl, 32 xxl. Between sibling targets at least 8.
Screen margin 20 (`Metrics.screenMargin`); tab-bar clearance 40 on tab roots (`Metrics.tabBarClearance`).

## Type scale (system font, all Dynamic Type text styles)

| Role | Style | Notes |
|---|---|---|
| Screen title | `.title` semibold, tracking -0.5 (`reonicHeadline`) | One per screen, left-aligned, header trait |
| Section title | `.title3` semibold (`reonicTitle`) | "Watch-outs" |
| Body / instruction | `.body` / `.title3` | >= 17 pt at default size |
| Row title | `.body` semibold | Cards, rows, buttons secondary |
| Secondary | `.subheadline` (15 pt) | Always textSecondary or darker |
| Chips | `.subheadline` semibold | No text below 15 pt in main flow |

Sentence case for every screen, section and step title ("Meter cabinet (open)"). Addresses stay as written.
Server titles are sentence-cased for display only via `String.reonicSentenceCased` / `ChecklistSlot.displayTitle`;
acronyms (HAK, PV) and words with digits are kept.

## Touch targets

Primary actions 60 to 76 pt (`fieldButtonHeight` for the one primary action), secondary pills 60, text
actions and icon buttons >= 44 (back and skip rows use 48). Every tappable surface uses
`.buttonStyle(.reonicPressable)`: opacity 0.7 on press, 0.985 scale unless Reduce Motion is on, no layout change.

## Components

- `ReonicScreenHeader(title:subtitle:trailing:)`: the one header. Optional trailing control (voice toggle).
- `ReonicFlagRow`: icon + title + detail (+ cost line, + accessory such as choice buttons). Icon uses the title's
  font and sits on the first text baseline; icon column scales with Dynamic Type. Used by watch-outs, review
  list, error cards.
- `ReonicEmptyState(systemImage:title:)`: one icon, one line, no card.
- `ReonicSegmentedProgress(completed:total:)`: thin 6 pt bar, segmented up to 12 steps, linear beyond.
- `ReonicPrimaryButton` / `ReonicSecondaryButton` / `ReonicTertiaryButton`, `ReonicCard`, `StatusBadge`.

## Navigation and headers

Inline navigation bar everywhere, never a second title. Tab roots (Home, Schedule, Settings) hide the bar; the
content title is the header. Pushed screens (Visit, Finish visit) show only the back button, the content heading
is the title. Guided step screen has its own top bar (Back, voice, progress). Sheets use a drag indicator and a
content heading, no bar title.

## Screens

- Sign in: eyebrow, header, labelled fields (label above, never placeholder-only). Wrong credentials show an
  icon + text directly under the password field and a red border on both fields; network/server errors show a
  banner above the button. Errors clear on edit. Button shows a spinner while signing in.
- Home / Schedule: header with count, cards with pressed state, empty state ("No visits today"), loading card,
  retryable error card. Pull to refresh.
- Visit: address header, watch-outs card (flag rows), collapsible Details row (44+ pt, expanded state announced),
  sticky Start visit pill above the tab bar.
- Guided step: top bar with Back and voice, "Step N of M" + segmented bar + sync status (tap opens checklist);
  step title; photo steps show a framing-guide card (simulator: "Camera preview", device: "The camera opens when
  you tap Take photo") above the instruction card; bottom bar: Take photo (76 pt), Talk (60 pt), Skip step and
  Finish visit as text actions.
- Finish visit: heading "Before you leave" with voice toggle, summary line, flag-row list (tap opens the step;
  conflicts show choice buttons inside the text column), bottom: Fix next item + Leave anyway.
- Leave with open items (sheet): heading, radio rows (labels e.g. "Checked on site, AI was wrong"), note field,
  helper line above the disabled button saying what is missing.
- Submitted: icon, title, one summary line, Back to today.
- Settings: header, account and connection cards, developer options collapsed under Advanced.

## Accessibility checklist

Dynamic Type everywhere (no fixed point sizes in the main flow); icon-only buttons have labels (speaker,
back); decorative icons hidden; status never colour alone; headers carry the header trait; floating tab bar
cleared by bottom padding; sticky bars use `safeAreaInset`; Reduce Motion respected.

## Guidance applied

Priority 1 to 2 (contrast 4.5:1, labels for icon controls, 44 pt targets, 8 pt spacing, loading feedback in
buttons and cards), 7 (reduced motion, short press feedback), 8 (visible labels, error near field, helper text,
progressive disclosure via Details and Advanced), 9 (predictable back, one title). SwiftUI stack notes: use
Dynamic Type text styles, `NavigationStack`, `@Environment(\.dismiss)`. Skill palette and fonts were not adopted;
Reonic brand wins.
