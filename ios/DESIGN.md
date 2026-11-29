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

## Camera flow

Tapping Take photo opens a full-screen camera (`GuidedCameraView`, cover over the step screen). Top to bottom:
Close (labelled "Close camera"), a dark card with the step title and one-line instruction, four rounded
framing corners (`FramingGuideShape`, 70% white, decorative), one status line, and the control deck on an ink
bar: Auto/Manual pill (left, 52 pt), shutter (centre, 72 pt ring, label "Take photo") and flashlight (right).
Auto is on by default; the shutter is always there.

Status line (icon + words, mirrors the coach state; `CameraStatusMapper`): "Point at the meter cabinet" /
"Hold still" / "Clear view, taking photo" / "Photo taken" / "Camera stopped. Tap to try again." (tappable) /
"Manual mode. Tap the shutter." (Auto off, or the on-device engine is unavailable) / "Camera is off. ...".
Changes are announced to VoiceOver (`AccessibilityNotification.Announcement`). The pill label reads
"Automatic photo: on/off". The simulator shows a calm placeholder with a "Simulate auto-snap" button.

Every photo (auto or manual) goes to `GuidedCameraReviewView` first: white flash <= 150 ms (skipped with
Reduce Motion) and a medium haptic, then the photo, the quality in words ("Sharp and readable" or the retake
hint), the category badge, up to 3 quick facts ("Meter: Ferraris"), "Use photo" (76 pt) and "Retake photo".
A photo that fails the quality check makes Retake primary; "Keep this photo" appears from the second try.
Nothing is saved before "Use photo". Auto-snap runs only while the camera is on screen and no photo waits for
review; closing the camera stops the camera, drops an unsaved photo and turns auto-snap off. Saving shows
"Photo saved: <step>" on the step screen for 4 seconds and moves to the next step.

## Category badges

`ReonicCategoryBadge`: capsule, `.footnote` semibold (13 pt, scales), icon + label, hue at 12% as the
background, dark text. Never colour alone, never solid. Groups (`ReonicTheme.Colors.category*`, hex pairs in
`ReonicTheme.CategoryHex`):

| Group | Hue | Text | Icon | Maps from |
|---|---|---|---|---|
| Electrical | amber #F59E0B | #78350F | bolt.fill | meter cabinet, main fuse, HAK, wallbox |
| Heating | terracotta #D9622B | #7C2D12 | flame.fill | heat pump, heating, nameplate, outdoor unit |
| Solar | sky #53BDEB | #0C4A6E | sun.max.fill | roof views, PV |
| Storage | emerald #10B981 | #065F46 | battery.100.bolt | battery |
| Safety | red #E5533F | #8F2A1C | exclamationmark.shield.fill | asbestos, hazards (text match) |
| General | zinc #71717A | #3F3F46 | square.grid.2x2.fill | other |

Text contrast is 6.3:1 or better on the tinted background over white, #F4F4F5 and #FDFDFB (checked in
`CategoryBadgeTests`, helper `ReonicContrast`). Severity keeps its own solid colours and icons (warning
triangle, critical octagon); the Safety badge never replaces a severity row, it only labels the topic.
Used on visit cards and the visit header (job types, max 3 plus "+N"), watch-out rows (inferred from the text,
omitted when nothing matches), the photo review, and the checklist sheet (slot target).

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
