# Product Research: Separating On-Site Guidance, Office Review, Risk Rules & House Memory

This document unpacks four core product questions for **Site Visit Copilot** in plain product terms, aligned with the team's current two-surface architecture in `docs/DEMO.md` (Native iOS app for Uwe on site + Web Backoffice for the office planner).

---

## 1. How the Initial Checklist Is Built & How the On-Site Loop Works

### Where does Uwe's initial capture list come from?
Every installer in Reonic already has a checklist template for a job type (for example: Solar + Heat Pump). That full checklist has ~75 fields, mostly multiple-choice dropdowns, text boxes, and ~18 photo slots.

A 60-year-old technician standing on a ladder or in a dark basement should never see a 75-field form. Instead, the backend reads the company's Reonic checklist template and automatically turns it into a **short, guided Capture List** for the iOS app:

- **Only physical capture items appear on the phone** (the required photo slots, grouped in a natural walking order: *Outside & Roof -> Basement & Electrical -> Heating Room -> Outdoor Heat Pump Spot*).
- **All tedious dropdowns and text fields stay hidden on the phone.** The AI will fill those automatically from Uwe's photos and voice notes.
- **Extra "free capture" is always allowed.** Uwe can snap bonus photos ("weird pipe I noticed") or hold the voice button anytime to mention anything unusual (customer wishes, tight doorway, timeline).

### How the On-Site "Before-You-Leave" Loop Works (Fast AI, Not Waiting on the Office)
As Uwe walks through the house, the iOS app sends photos and voice notes to the backend in the background. Before Uwe packs up and drives away, he taps **"Check Before Leaving"** (or the app updates a live status strip automatically):

1. **Photo Quality Check (~2-3 sec per photo):** Flags blurry shots, flash glare hiding meter numbers, fingers over the lens, dark rooms, or electrical boxes photographed with the cover still closed. Tells Uwe in plain language: *"Meter display has flash glare — tilt phone and retake without flash."*
2. **Missing Slot Check:** Compares what was captured against the required slots in the checklist: *"Still missing: photo of the main house connection box."*
3. **Smart Follow-Up Prompts (Triggered by What Uwe Captured):** Because the AI analyzes both photos and voice notes together on site, a finding can trigger a targeted detail shot *while Uwe is still standing right there*:
   - Photo shows an old wooden fuse box -> *"Fuse box looks outdated. Please also snap the main connection box nearby so the planner can check fuse size."*
   - Voice note mentions *"narrow basement door"* -> *"Please take one quick photo of the basement stairs and doorway."*
   - Photo shows a hot water tank, but Uwe's voice note says customer mentioned a small under-sink heater -> *"Quick check: photo shows a hot water tank in the basement, customer mentioned an under-sink heater. Is there both?"*

Once the on-site check is green (or Uwe taps **"Cannot access / skip for now"** with a quick voice reason), he taps **"Finish & Send to Office"** and drives to his next appointment.

---

## 2. Untangling Layer 1 (On-Site) vs. Layer 2 (Office): Timing & Handoff

Mixing these two layers causes confusion about who waits for whom. The clean product separation is:

| Layer | Who Uses It | Timing | Core Job |
|---|---|---|---|
| **Layer 1: On-Site Copilot (Native iOS)** | Field technician (Uwe) | **Real-time on site (seconds)** — powered by AI, **zero waiting on office staff** | Guide physical capture, catch bad/missing photos, ask for needed follow-up shots, record voice context before leaving |
| **Layer 2: Office Backoffice (Web Dashboard)** | Office planner | **Async (minutes or hours later)** — human review at the planner's pace | Audit the auto-filled Reonic checklist with clickable proof, resolve photo-vs-homeowner conflicts, review risks, approve for quoting |

### Why the office planner should NOT be a live gate before Uwe leaves
Office planners manage dozens of projects at once. Making a field technician sit in a customer's driveway waiting for a human in the office to review 25 photos breaks field productivity.

Instead, **the AI acts as the instant on-site safety net** (catching ~80-90% of quality and completeness issues in seconds while Uwe is still there).

### What if the office still discovers a gap or question hours later?
Even with a great on-site check, ~10-20% of edge cases will surface later during office review (e.g., a document wasn't ready, a box was locked, or the planner notices a subtle detail). Instead of automatically paying ~400 EUR for a second technician trip, the backoffice supports a **3-step escalation ladder**:

1. **If Uwe is still on site (bonus live sync):** Because the backoffice updates live while Uwe is working, if a planner happens to open the visit early and flags something, it appears immediately on Uwe's phone. (Nice bonus, never required.)
2. **If Uwe already left — Safe Homeowner Follow-Up (Parking Lot / Phase 2):** For simple, safe items (a missing nameplate photo, a signed power-of-attorney document, a photo of an unlocked room or roof angle from the garden), the planner sends a 1-tap request to the homeowner asking for that single photo. When the homeowner sends it, the checklist updates automatically.
3. **If it requires a professional (Safety Boundary):** Anything involving climbing onto a roof, opening a sealed/live electrical box, or taking precise technical measurements triggers a scheduled follow-up visit — never ask a homeowner to touch live electrics or climb a ladder.

---

## 3. Evaluating Risks: Where the Data Comes From, Country Rules & Getting It Right

### Is risk evaluation country-specific?
**Yes — strongly.** While physical physics is universal (a cracked roof tile or a 70 cm door is a problem everywhere), electrical standards, hazardous materials laws, and heat-pump noise limits vary by country — and in Germany even by local grid operator.

### A Clean 3-Tier Risk Knowledge Architecture

| Tier | What It Covers | Where the Knowledge Lives | Hackathon Scope vs. Production |
|---|---|---|---|
| **Tier 1: Universal Physical & Evidence Risks** | Blurry/unusable photos, closed covers, photo-vs-homeowner contradictions, severe room clutter, steep/blocked scaffolding ground, visibly damaged roof tiles | Core AI vision + cross-check pipeline | **Built in Hackathon** |
| **Tier 2: Country Compliance Rule Packs** | Country-specific installation dealbreakers — for **Germany (`DE`)**:<br>1. **Old meter cabinets** (wooden board, screw-in fuses, no free slots -> mandatory replacement, ~2,000-4,500 EUR surprise)<br>2. **Possible asbestos roofs** (weathered corrugated fiber-cement sheets -> illegal to drill/mount PV without certified removal)<br>3. **Main power capacity bottleneck** (35 A house connection when combining PV + heat pump + EV charger)<br>4. **Heat pump noise & spacing** (< 5 m to neighbor windows, narrow echoing alleyways)<br>5. **Propane (R290) safety zone** (outdoor unit or wall drill right next to a basement lightwell or drain)<br>6. **No hot water tank** (instantaneous heater only -> heat pump needs a new tank budgeted) | Pluggable, structured rule file per country (e.g., `DE` pack in `app/rules.py`), authored and reviewed with domain experts (like Reonic's engineers) | **Germany (`DE`) pack built in Hackathon**; architecture designed so `AT`, `CH`, `FR`, `UK` are separate config packs |
| **Tier 3: Local Utility & Company Rules** | City-specific grid operator requirements, local heritage rules, or an installer's own pricing/mounting preferences | Live web search with citations (e.g., Tavily) + installer-editable rules in Reonic settings | **Production roadmap** (optional on-demand citation button in hackathon) |

### How do we get risk evaluation right (and avoid dangerous mistakes)?
1. **Split perception from rules:** Let the AI model extract *observable visual facts* (e.g., "wooden backplate visible", "ceramic screw-in fuses visible", "corrugated grey sheets visible"), and run **explicit, inspectable rules** on top of those facts to raise flags. That way we know *why* every red flag fired and can test it deterministically.
2. **Never invent answers or fake legal certainty:** If a power box cover is closed, the system must output `missing` ("fuse rating unknown — cover closed"), never guess 63 A.
3. **Frame as Decision Support, not Certification:** Every flag shows four things: **Severity (High / Medium / Info)**, **Plain-English Reason**, **Exact Photo/Quote Proof**, and **Recommended Action** (e.g., *"Verify with master electrician / lab test before quoting"*). The human planner always stays in charge.
4. **Validate on our own test visits:** Measure **Flag Recall** (did we catch 100% of asbestos and old fuse boxes?), **False Positives** (0 high flags on a clean modern home!), and **Zero Hallucinations** (0 invented answers on missing/blurry items).

---

## 4. Object Context & History: The "5-Minute Tech Onboarding" Model

### The real-world handoff problem
A solar or heat pump project spans months and multiple people: Consultant A visits in March, Planner B designs in April, Electrician C and Heating Crew D arrive in June. Today, critical tribal knowledge ("the second meter is upstairs", "the homeowner insists on keeping their gas stove", "you have to wheel the heat pump through the garage because the side alley is 60 cm wide") gets buried inside a 30-minute transcript or forgotten completely.

### Solution: A Persistent "House Passport" (Object Memory)
Instead of treating a site visit as a one-time flat form, every property stores a lightweight, structured history — fitting naturally into the team's Shopify-order-style backoffice and ClickHouse event log:

1. **Pinned House Snapshot (Structured Key Facts):**
   - Building basics (year built, roof tile type, current heating, electrical status)
   - Physical access constraints (narrowest door/stair width, ceiling height, narrow side passage)
   - Homeowner must-knows (e.g., *"Keep gas line for cooking stove"*, *"Clear basement boxes before install"*)
2. **Curated Photo Map (Best Shot per Area):**
   - Keeps the clearest approved photo for each key component (roof, meter cabinet, house connection box, boiler room, marked wall-drill spot, outdoor unit spot) — while archiving blurry retakes out of the way.
3. **Decisions & Open Risks Log:**
   - Every flag raised, whether it is still open or resolved, who resolved it, and why (e.g., *"Planner confirmed hot water storage tank from photo; homeowner had forgotten about basement tank"*).
4. **Chronological Activity Timeline:**
   - Every event on the house in order (just like a Shopify order timeline): *Visit 1 captured by Uwe -> 2 blurry photos retaken on site -> Missing HAK photo added -> Conflict resolved by Planner -> Ready for installation*.

### How a New Technician Gets Onboarded in Under 5 Minutes
When a new technician or installation crew opens the house in the iOS app (or backoffice) before walking in the door, the copilot generates a **1-Screen "5-Minute Site Brief"** from the House Passport:

- **30-Second Overview:** 3 plain-English bullets (*What we're installing, house age/heating, electrical status*).
- **Top Watch-Outs (Red/Amber Pills):** The 3-5 things that would ruin installation day if forgotten (*"71 cm cellar door — use compact tank"*, *"Old wooden fuse box — full swap planned"*, *"Do not disconnect kitchen gas line"*).
- **4-6 Pinned Location Photos:** Instant visual orientation (where the fuse box is, where the wall drill is marked, where the outdoor unit goes) so the new tech doesn't waste 20 minutes hunting around the basement.
- **Voice/Quick Q&A (Optional stretch):** The tech can ask before stepping out of the van: *"Where is the second electricity meter?"* -> *"Attic guest area — meter number ending in 2306 (from Uwe's visit on Nov 28)."*

---

## 5. Summary: Clean Scope for Our 4-Person Hackathon Team

| Must-Have for Tomorrow's Demo (Core) | Clear Framing / Lightweight Addition | Intentionally Parked (Mention in Pitch) |
|---|---|---|
| **1. Guided iOS Capture for Uwe:** Reonic checklist -> simple 1-slot-at-a-time phone flow + push-to-talk voice + instant AI "Before You Leave" voice feedback | **4. 5-Minute Site Brief Card:** Auto-generated top summary block in Backoffice (and optional read-only card on iOS) built directly from the saved House Passport & Timeline | Full Homeowner WhatsApp/SMS follow-up flow (already parked as Issue #15 — great pitch-deck Phase 2!) |
| **2. Multi-Stage Pipeline + `DE` Risk Rules:** Triage/quality -> facts -> schema-driven fill (with mandatory evidence) -> cross-check + explicit Germany risk rules | **5. Country Rule Pack Framing:** Keep risk rules cleanly separated in `app/rules.py` labeled as a `DE` pack so judges see multi-country extensibility | Live Tavily web lookup for local grid operators (parked as Issue #13) |
| **3. Shopify-Style Planner Backoffice + Eval Bar:** Checklist with clickable evidence, flags, live conflict fix + phone photo update, timeline, and 5-visit Eval bar | | Multi-visit installation crew workflows & full Reonic API sync |
