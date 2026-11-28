# Product Requirements Document (PRD): Site Visit Copilot

**Status:** Draft for Team Review  
**Branch:** `research/product-research`  
**Audience:** Product, Mobile (iOS), Backend/AI, and Web Backoffice  
**Writing Standard:** Simplified Technical English (short sentences, active voice, consistent terms)

---

## 1. Purpose and Problem

Energy installers visit a home before they design a solar, battery, or heat pump system. During the visit, a technician takes photos and talks with the homeowner. After the visit, the technician must fill out a long Reonic checklist by hand.

This manual process causes three problems:
1. Filling out the form is slow and tedious for field workers.
2. Technicians miss important photos or take unclear photos in dark rooms.
3. Hidden risks (such as an old electrical cabinet or an asbestos roof) are missed and cause costly second visits or cancelled installation days.

**Product Goal:** Build a two-part AI copilot that sits on top of Reonic checklists:
- **Part 1 (On-Site Mobile App — Native iOS):** Guides the technician step by step, checks data while the technician is still at the house, and asks for follow-up photos when it finds gaps or risks.
- **Part 2 (Office Web Dashboard — Async Backoffice):** Shows the office planner a pre-filled Reonic checklist with clear proof for every answer, highlights risks and conflicts, and stores house history for future visits.

---

## 2. Standard Terms Used in This Document

| Term | Meaning |
|---|---|
| **Technician** | The non-technical field worker who visits the house. |
| **Planner** | The office engineer who reviews the visit and designs the system. |
| **Homeowner** | The customer who owns or lives in the house. |
| **Reonic Checklist** | The full official form configured by the installer (around 75 fields and 18 photo slots). |
| **Capture List** | The simplified, step-by-step phone list created from the Reonic Checklist for on-site use. |
| **House Record** | The saved history of a house across visits (facts, best photos, risks, and timeline). |
| **Evidence** | The exact photo or spoken quote that proves a checklist answer. |
| **Risk Flag** | A warning about a missing item, a bad photo, a conflict, or a technical hazard. |

---

## 3. End-to-End User Flow

The product separates **fast on-site work** from **async office work**:

```
[1. Technician Onboarding]
   Technician opens the house -> reads the 5-Minute House Brief.
            |
            v
[2. Guided Capture List]
   App shows a clear, walking-order list built from the Reonic Checklist.
            |
            v
[3. Primary Data Upload]
   Technician captures guided photos, optional extra photos, and voice notes.
            |
            v
[4. On-Site AI Evaluation (Seconds)]
   System checks photo quality, missing slots, voice-vs-photo conflicts, and risks.
            |
            v
[5. Secondary Data Input (If Risks or Gaps Found)]
   App asks the technician for targeted retakes or extra detail photos before leaving.
            |
            v
[6. Submit to Office -> Async Office Check (Minutes or Hours Later)]
   Planner reviews the auto-filled Reonic Checklist, verifies Evidence, resolves conflicts,
   and handles any remaining gaps without waiting live on the technician.
            |
            v
[7. Save to House Record]
   Confirmed facts, best photos, and decisions update the House Record for future workers.
```

---

## 4. Detailed Requirements

### Stage 1: Technician Onboarding and House Context (5-Minute Brief)
**Goal:** Any technician (new or returning) understands the house in 5 minutes or less before entering.

- **Visit Selection:** The mobile app lists today's scheduled visits with the house address and job type (for example: Solar + Heat Pump).
- **5-Minute House Brief:** When a technician opens a visit, the app shows a single-screen summary built from the saved House Record:
  - **First visit (no history):** Shows the job scope, homeowner contact, and any notes from booking.
  - **Returning or follow-up visit:** Shows a 3-bullet summary, top red/amber watch-outs (for example: narrow 71 cm cellar door, keep kitchen gas pipe), and 4 to 6 pinned photos of key locations (electrical cabinet, boiler room, outdoor unit spot).
- **Quick History Lookup:** The technician can view past visit notes and resolved warnings in a simple chronological timeline.

---

### Stage 2: Clear Technician Capture List (Built from the Reonic Checklist)
**Goal:** Turn a complex 75-field Reonic form into a clear, stress-free checklist for a non-technical field worker.

- **Automatic Conversion:** The backend reads any Reonic Checklist template and creates a simplified Capture List automatically.
- **Hide Office-Only Fields:** The mobile app hides tedious dropdowns, radio buttons, and text fields that the AI can fill from photos and voice. It never asks the AI to fill human Signature fields.
- **Group by Physical Area:** The Capture List orders required photo slots in a logical walking path around the house:
  1. Outside and Roof (roof surfaces, roof tile close-up, scaffolding space, existing solar panels)
  2. Basement and Electrical (open meter cabinet, electricity meter numbers, main house connection box)
  3. Heating Room (current boiler, boiler nameplate, indoor heat pump space, inside wall drill point)
  4. Outdoor Heat Pump Area (planned outdoor location with surroundings, outside wall drill point)
- **Simple Visual Hints:** Each capture card shows one clear instruction (for example: *"Open the meter cabinet door fully and photograph the inside"*), a large camera button, and a torch/flash toggle.

---

### Stage 3: Primary Data Upload (Guided + Optional Extra Input)
**Goal:** Make data capture effortless, fast, and flexible in real basements and gardens.

- **Guided Photo Capture:** The technician snaps or selects one or more photos directly inside each Capture List step.
- **Extra / Unplanned Photos:** The technician can tap **"Add Extra Photo"** at any time to upload unexpected findings (for example: a wallbox in the garage, roof damage, or blocked stairs). The AI sorts extra photos automatically.
- **Voice Notes and Conversation Input:** The technician can hold a large **Push-to-Talk** button to record short spoken notes (speech-to-text). The system also accepts a full meeting transcript JSON file from the visit.
- **Explicit Skip with Reason:** If a required item is physically inaccessible (for example: locked room or roof covered in snow), the technician can tap **"Cannot Capture"** and speak a 3-second reason. The system logs this so the planner knows why it is missing.
- **Offline Safety Queue:** If the basement has no signal, the mobile app queues photos and voice notes on the phone and uploads them automatically when signal returns.

---

### Stage 4: On-Site AI Evaluation (Fast Check Before Leaving)
**Goal:** Give the technician fast, reliable feedback while still at the house, without waiting on an office employee.

The backend runs a structured multi-step pipeline (not one single prompt):
1. **Photo Quality and Sorting Step:** Checks every photo for blur, flash glare, fingers or objects in frame, poor lighting, or closed covers. Sorts usable photos into the matching Reonic photo slots.
2. **Visual Fact Extraction Step:** Reads concrete visual details from usable photos (roof tile type, damaged tiles, corrugated sheets, wooden fuse boards, screw-in fuses, meter readings, hot water tank, clutter, narrow access).
3. **Conversation Fact Extraction Step:** Extracts facts from voice notes and transcripts. Separates who is speaking (technician vs. homeowner), ignores off-topic chatter or other properties, and uses the final corrected value if someone corrects themselves later in the conversation.
4. **Checklist Filling Step:** Fills Reonic Checklist items using only extracted facts. Every filled answer must link to at least one piece of Evidence. If Evidence is missing or unclear, the system leaves the item empty (`missing` or `needs_human`) and never guesses.
5. **Risk and Conflict Evaluation Step:** Cross-checks photos against voice/transcript and runs explicit country risk rules.

Key evaluation rules:
- **Country-Aware Risk Rules:** Risk rules live in a separate, inspectable rule module organized by country code (starting with **Germany / `DE`**). Core `DE` rules flag:
  - Possible asbestos roof (corrugated fiber cement sheets — hard legal stop).
  - Outdated electrical meter cabinet (wooden board, ceramic screw-in fuses, no spare slots — major replacement cost).
  - Low main house connection capacity (for example: 35 A fuse when combining solar, heat pump, and EV charger) or closed connection box cover.
  - Heat pump noise distance (< 5 m to neighbor) or narrow echoing alleyways.
  - Propane (R290) outdoor unit or wall opening next to a basement lightwell or drain.
  - Missing hot water storage tank (instantaneous heater only).
- **Conflict Detection:** If a photo contradicts a spoken homeowner claim (for example: homeowner says "only a small under-sink heater", photo shows a full hot water tank), the system marks the field as `conflict` and attaches both pieces of Evidence.
- **Fast Turnaround:** On-site evaluation runs as photos arrive and completes a full "Before You Leave" summary within seconds.

---

### Stage 5: Secondary Data Input (Guided Follow-Up on Risks and Gaps)
**Goal:** Fix problems in 2 minutes on site instead of paying for a second visit later.

When Stage 4 finds a quality issue, missing required item, conflict, or high risk, the mobile app enters a short **Follow-Up Screen** before the technician leaves:

- **Actionable Retake Prompts:** For bad photos, the app explains exactly how to fix the shot (for example: *"Glare hides the electricity meter screen. Turn off flash and shoot at a slight angle"*).
- **Missing Required Prompts:** Lists any required Capture List slot that still has no usable photo (and speaks a short voice summary if enabled).
- **Risk-Triggered Follow-Up Shots:** When a risk is detected, the app requests targeted secondary proof. Examples:
  - Old fuse box detected -> *"Please also take one clear photo of the main house connection box nearby."*
  - Possible asbestos roof detected -> *"Please take one closer photo of the corrugated roof sheets from a safe distance."*
  - Photo-vs-voice conflict detected -> *"Photo shows a hot water tank, but voice note mentioned an under-sink heater. Record a 5-second note to confirm."*
- **Incremental Re-Check:** When the technician uploads a secondary photo or note, the backend re-runs only the affected items and updates the status in a few seconds.
- **Submit Visit:** Once all checks pass (or remaining items are marked skipped with a reason), the technician taps **"Send Visit to Office"**.

---

### Stage 6: Async Office Check (Planner Web Backoffice)
**Goal:** Let the office planner audit, trust, and finalize the checklist in minutes, on their own schedule.

- **Visit List:** Shows all submitted visits with status (`Needs Review`, `Has High Risks`, `Ready for Planning`), counts of filled vs. missing fields, and high-severity flag badges.
- **Single-Page Visit Workspace:** Uses a clean two-column layout:
  - **Left/Main Column:** The complete Reonic Checklist grouped by its official colored blocks, sorted photo galleries per slot, and auto-checked Photo Quality boxes.
  - **Right Column (Context Sidebar):** Prioritized Risk Flags (High / Medium / Info), House Snapshot, Homeowner Contact Card, and Chronological Activity Timeline.
- **Click-to-Verify Evidence:** Clicking any filled checklist answer or Risk Flag opens its exact proof:
  - The linked photo (with a visual highlight box showing what the AI spotted, where supported), and/or
  - The exact spoken quote and timestamp from the transcript or voice note.
- **Fast Conflict Resolution and Manual Edits:**
  - For any `conflict` item, the planner sees photo proof and quote side by side and clicks **"Trust Photo"**, **"Trust Transcript"**, or edits the value manually.
  - Any field edited or confirmed by a human is locked so future AI re-runs never overwrite human decisions.
  - Editing a field or adding a photo automatically re-evaluates dependent flags and updates the page live.
- **Post-Visit Missing Item Handling (Async Escalation):** If the planner still finds something missing hours after the technician left:
  - **Safe items** (e.g., power of attorney document, boiler nameplate, garden photo): Planner can trigger a **Homeowner Photo Request** (Phase 2 / Stretch) instead of dispatching a technician.
  - **Unsafe or technical items** (roof work, live electrical box): Planner marks **"Schedule Follow-Up Visit"**.
- **Human Signatures:** Signature items stay clearly marked as **"Human Signature Required"** and are never filled by AI.

---

### Stage 7: House Record Storage and Quality Proof (Evaluation)
**Goal:** Preserve house memory cleanly and prove to installers (and hackathon judges) that the AI is accurate and honest.

- **Persistent House Record:** Every confirmed fact, approved best photo per slot, resolved conflict, homeowner promise (e.g., *"clear basement before install"*), and timestamped event is stored in the House Record. Blurry retakes stay archived so future technicians only see clean photos.
- **Built-In Accuracy Evaluation:** The system includes 4 to 5 complete test visits with known right answers (covering a clean home, high-risk traps, bad photos, missing photos, and tricky edge cases).
- **Evaluation Metrics View:** The backoffice shows clear test scores:
  - Choice and text field accuracy
  - Photo sorting accuracy
  - High-risk flag recall (catching 100% of asbestos and old cabinets)
  - False-alarm rate (0 high flags on a clean modern home)
  - Hallucination rate (0 invented answers when data is missing)
  - Known limitations (where the AI still needs a human, such as guessing exact meter distances from one wide photo)

---

## 5. Scoped Feature Plan (Hackathon MVP vs. Phase 2)

| Area | Must-Have for Hackathon Demo (MVP) | Phase 2 / Post-Hackathon |
|---|---|---|
| **Mobile App (Native iOS)** | Visit list, 5-Minute Brief card, guided Capture List (built from Reonic checklist), big camera + torch button, extra photo upload, Push-to-Talk voice note, "Before You Leave" follow-up prompt screen, offline queue | Full multi-visit installation crew mode, voice Q&A over house history, App Store release |
| **AI Pipeline & Risk Engine** | 5-step pipeline (quality/sort -> visual facts -> conversation facts -> evidence-backed fill -> cross-check), Germany (`DE`) risk rule pack, incremental fast re-run on new photo/edit, zero-guessing rule | Multi-country packs (`AT`, `CH`, `FR`, `UK`), installer-custom risk rules, live local utility lookup (Tavily) |
| **Office Web Backoffice** | Visit list, single-page visit view, filled Reonic checklist with clickable Evidence, sorted photo slots, Risk Flag banner, 1-click conflict resolution, manual edit with live update, timeline, Evaluation Scoreboard | Direct two-way Reonic REST API sync, role-based user accounts, 1-click Homeowner WhatsApp/SMS photo request link |
| **House Memory** | Structured House Snapshot + Best-Shot photo selection + Activity Timeline feeding the 5-Minute Brief | Cross-year warranty/maintenance history |

---

## 6. Non-Functional Requirements (Hackathon Reality)

- **Usability for Non-Tech Workers:** Large touch targets (>= 60 pt), readable large text, one clear task per screen, plain everyday wording, zero required typing on site.
- **Reliability in Demo:** All external AI/voice calls live on the backend behind simple switches so a cached fallback works if venue Wi-Fi fails.
- **Privacy and Security:** No real customer data in code or test visits. API keys stay only in backend environment variables, never in the iOS app or web frontend.
- **Schema Flexibility:** Do not hardcode field logic to only one checklist; read item types, options, photo slots, and show/hide conditions from the Reonic checklist JSON.
