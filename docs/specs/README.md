# iOS Feature Specifications and Agent Handoff Plan

This folder contains the complete specification suite for the native SwiftUI iOS app (`SiteVisit`).
Each specification defines one clear module so coding agents can build the app in parallel with zero merge conflicts.

## 1. Specification Index

| Spec | File | Purpose | Depends On |
|---|---|---|---|
| **01** | [01-domain-models-and-design-system.md](01-domain-models-and-design-system.md) | Domain models, service protocols, Reonic design tokens, app shell, and Test Panel | None |
| **02** | [02-home-visit-list-and-object-detail.md](02-home-visit-list-and-object-detail.md) | Home page visit list, Object Detail view, and persistent job-type checklist binding | Spec 01 |
| **03** | [03-audit-capture-auto-and-manual.md](03-audit-capture-auto-and-manual.md) | Active audit screen with camera, audio recording, Auto mode, and Manual mode | Specs 01, 02, 04, 06 |
| **04** | [04-on-device-ai-vision.md](04-on-device-ai-vision.md) | On-device local AI vision (`CaptureAssist`, Apple `Vision` OCR, opt-in `Gemma 4 E2B`), auto-capture, and trigger rules | Spec 01 |
| **05** | [05-submission-backend-review-and-force-pass.md](05-submission-backend-review-and-force-pass.md) | Backend submission, retake and risk flag review loop, and Force Pass override | Specs 01, 06 |
| **06** | [06-backend-adapters-and-offline-sync.md](06-backend-adapters-and-offline-sync.md) | Teammate API DTOs and adapters, offline queue, EXIF stripping, and local mock fixtures | Spec 01 |

## 2. Execution Waves

Run waves in order. Agents inside the same wave work in parallel on separate feature branches.

```mermaid
flowchart TD
    W1["Wave 1: Spec 01 (Models, Design System, App Shell)"] --> W2A["Wave 2A: Spec 02 (Home & Object Detail)"]
    W1 --> W2B["Wave 2B: Spec 04 (On-Device AI Vision)"]
    W1 --> W2C["Wave 2C: Spec 06 (Adapters & Offline Queue)"]
    W2A --> W3A["Wave 3A: Spec 03 (Audit Capture: Auto & Manual)"]
    W2B --> W3A
    W2C --> W3A
    W2C --> W3B["Wave 3B: Spec 05 (Submission, Review & Force Pass)"]
    W3A --> W4["Wave 4: Integration, Demo Wiring & Visual QA"]
    W3B --> W4
```

## 3. File Ownership Matrix

Each agent must edit only its assigned folders and test files.

| Spec | Branch Name | Owned Production Paths | Owned Test Paths |
|---|---|---|---|
| **Spec 01** | `feat/ios-foundation` | `ios/SiteVisit/Models/`, `ios/SiteVisit/DesignSystem/`, `ios/SiteVisit/App/`, `ios/SiteVisit/Features/Settings/`, `ios/SiteVisit/Services/Protocols/` | `ios/SiteVisitTests/Models/`, `ios/SiteVisitTests/App/` |
| **Spec 02** | `feat/ios-home-detail` | `ios/SiteVisit/Features/Home/`, `ios/SiteVisit/Features/ObjectDetail/` | `ios/SiteVisitTests/Home/`, `ios/SiteVisitTests/ObjectDetail/` |
| **Spec 04** | `feat/ios-on-device-ai` | `ios/SiteVisit/Services/CaptureAssist/`, `ios/SiteVisit/Services/OnDeviceAI/` | `ios/SiteVisitTests/CaptureAssist/`, `ios/SiteVisitTests/OnDeviceAI/` |
| **Spec 06** | `feat/ios-sync-adapters` | `ios/SiteVisit/Services/API/`, `ios/SiteVisit/Services/DTO/`, `ios/SiteVisit/Services/Adapters/`, `ios/SiteVisit/Services/OfflineQueue/`, `ios/SiteVisit/Services/Mock/`, `ios/SiteVisit/Resources/DemoPhotos/` | `ios/SiteVisitTests/Adapters/`, `ios/SiteVisitTests/OfflineQueue/`, `ios/SiteVisitTests/Fixtures/` |
| **Spec 03** | `feat/ios-audit-capture` | `ios/SiteVisit/Features/Capture/`, `ios/SiteVisit/Services/Camera/`, `ios/SiteVisit/Services/Audio/`, `ios/project.config.json` | `ios/SiteVisitTests/Capture/` |
| **Spec 05** | `feat/ios-review-force-pass` | `ios/SiteVisit/Features/Review/` | `ios/SiteVisitTests/Review/` |

Note on `ios/SiteVisit.xcodeproj/`:
1. Never edit `project.pbxproj` by hand.
2. Run `./ios/cli sync` after adding, renaming, or deleting Swift files.
3. Rebase on `main` and re-run `./ios/cli sync` before opening a Merge Request.

## 4. Standard Agent Workflow

Every coding agent must follow these steps in order:

1. Read [../../AGENTS.md](../../AGENTS.md), [../coding-standards.md](../coding-standards.md), [../decisions.md](../decisions.md), and [../../ios/AGENTS.md](../../ios/AGENTS.md).
2. Read the assigned spec in `docs/specs/` and Spec 01 for shared domain types.
3. Run `./ios/cli doctor` to confirm the build toolchain reports `OK`.
4. Create the assigned feature branch from `main`.
5. Implement only files inside the assigned ownership paths.
6. Write unit tests in `ios/SiteVisitTests/` for every new ViewModel state transition, rule, and adapter mapping.
7. Run the full verification loop:
   ```bash
   ./ios/cli sync && ./ios/cli check && ./ios/cli test
   ```
8. For UI specs (Specs 01, 02, 03, 05), capture a Simulator screenshot and inspect it visually:
   ```bash
   ./ios/cli run --headless --screenshot .build/screenshots/<spec-name>.png
   ```
9. Commit code, tests, and synced `ios/SiteVisit.xcodeproj/` with a scoped commit message (`ios: <summary>`).
10. Open a Merge Request to `main` with test results and visual verification notes.

## 5. Agent Handoff Prompt Template

Copy this prompt when assigning a spec to a coding agent:

```text
Implement `docs/specs/<SPEC_FILE>.md` in this repository.
1. Read `AGENTS.md`, `docs/coding-standards.md`, `docs/decisions.md`, `ios/AGENTS.md`, `docs/specs/01-domain-models-and-design-system.md`, and `docs/specs/<SPEC_FILE>.md`.
2. Create branch `<BRANCH_NAME>` from `main`.
3. Modify only files in your assigned ownership paths from `docs/specs/README.md`.
4. Keep UI copy in English (`ADR-008`), buttons >= 60 pt, and zero API keys on device.
5. Add unit tests for every new logic branch and state transition.
6. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test` and fix all failures.
7. Capture and inspect a headless Simulator screenshot if your spec includes SwiftUI views.
```

## 6. Definition of Done

A spec branch is complete when all items below pass:

- [ ] `./ios/cli sync && ./ios/cli check` exits `0`.
- [ ] `./ios/cli test` prints `[test] SUCCEEDED` and exits `0`.
- [ ] Every SwiftUI `View` contains zero business logic and zero networking calls.
- [ ] Every primary interactive button meets the `>= 60 pt` touch target minimum.
- [ ] Every status indicator pairs color with an SF Symbol icon and a text label.
- [ ] Every external dependency sits behind a protocol with a deterministic mock implementation.
- [ ] `DEVELOPMENT_TEAM` remains empty in git.
- [ ] Simulator screenshot confirms clean layout with zero text clipping.
