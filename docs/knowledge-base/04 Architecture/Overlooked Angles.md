---
tags: [architecture, research, differentiation]
---
# Overlooked Angles

Things most teams will skip, with the evidence behind each. Ordered by (impact on demo and jury) / (effort). Claims marked **inference** are our own reasoning, not a finding from a source.

## 1. Confidence is not trustworthy by default
- VLMs tend to give high verbalized confidence on wrong answers; calibration for object-level queries is described as still unsolved. The dangerous case is wrong plus confident, which a softmax-only signal misses.
- Under distribution shift, confidence-based abstention stops controlling error rates. Proposed fix: "warrant-based" abstention, where confidence is capped by what the available evidence can support. This matches our rule "no evidence id, no answer".
- Conformal prediction gives finite-sample coverage guarantees for LLM extraction. In a medical extraction study it reached about 90% coverage with 9-13% of items sent to human review. The miscalibration direction reversed between structured and free-text sources, so thresholds must be per source type.
- **Use:** calibrate thresholds per item type (photo-derived vs speech-derived) on our test visits, and show the risk/coverage curve in the eval bar. Caveat: a handful of synthetic visits is a thin calibration set. Say so.

## 2. The planner will rubber-stamp what we prefill
- Automation bias: in a classic aviation study, 75% of pilots followed a faulty automated checklist vs 25% with a traditional one. A pathology study measured 7% of correct independent judgements overturned by wrong AI advice.
- "Weak" automation bias includes trusting the system's silence. A missing flag reads as "nothing found".
- **Use (inference):** for safety items (asbestos, main fuse, meter cabinet) show evidence first, answer second. Distinguish "checked, nothing found" from "not checked". Log how often the planner overrides us and report it.

## 3. Prefill from public data before the visit starts
- **Roof form and pitch:** 3D building models (LoD2) carry a generalized standard roof form per building and are free open data in several German states (Berlin under a zero-restriction licence; Lower Saxony, Hesse, Saxony-Anhalt as free download). Bavaria and others publish too. A generalized shape is a prior, not a measurement.
- **Google Solar API:** release notes list Germany in a high-quality refresh (April 2026). Building Insights returns roof segments and can detect existing solar arrays; free tier is 10K calls per month.
- **Existing PV and storage:** all grid-connected PV systems and batteries must be registered in the Marktstammdatenregister (MaStR). It has a web-service API with daily quotas, and a data-quality study exists. **Not verified:** whether lookup by address is possible. Check before promising it.
- **Use:** every prefilled value enters the fact layer as its own source with low priority. A photo that disagrees with the prior becomes a conflict, which is exactly the feature the judges want to see.

## 4. Reading numbers is the weak spot, not reading text
- MeasureBench: frontier VLMs read units well (over 90%) but infer numbers poorly; the best model reached 30.2% on real-world instrument images. The benchmark covers gauges and dials, so transfer to meter dials and fuse labels is an **inference**, but a strong warning.
- **Use:** crop and zoom the label region, high media resolution for that crop only (Gemini 3/4 allow per-item resolution), require digit-level evidence, treat any numeric value from a photo as `needs_confirmation` unless a second source agrees. Ask the user to read the number aloud: speech plus photo is a cross-check we get for free.

## 5. Speech: domain words fail first
- Aggregate word error rate can look saturated while custom-term accuracy stays poor. A 2026 benchmark paper proposes splitting it into biased WER (domain jargon) and unbiased WER.
- Dialect speech is hard: a Whisper large-v3 fine-tune for Swiss German reached 25.6% WER. A multi-dialect German dataset exists for Bavarian, Franconian and Alemannic.
- **Use:** pass the checklist vocabulary (Zählerschrank, Hausanschlusskasten, NH-Sicherung, Wärmepumpe, Kombitherme, ...) as context where the STT API allows it. **Not verified** for Gradium; ask at their booth. Measure the error rate on our own terms, not just overall. Normalize spoken numbers ("dreiundsechzig Ampere").

## 6. Metric and measurement realism
- iPhone LiDAR range is about 0.5-5 m and accuracy is described as sketch-grade; direct sunlight and reflective surfaces degrade it. Useful for the cabinet and the cellar, useless for the roof.
- Phone GNSS is accurate to about 2-5 m. So "distance from heat pump to neighbour's window" (TA Lärm) should come from cadastral footprints or LoD2, not from the phone. **Inference.**

## 7. Synthetic test data: honest about its limits
- A hallucination benchmark found model performance on generated and real images correlated at r=0.97, though models hallucinated more on real images. Other work flags a domain gap. So synthetic visits are good for ranking variants and bad for absolute accuracy claims.
- **Hypothesis to test (inference):** if Gemini generates the test photos and Gemini reads them, results may be flattered. Mix in some real photos (team members' own meter cabinets, public-domain roofs) and report synthetic and real separately.

## 8. Asbestos: add an independent signal
- Research on aerial RGB images reports over 89% accuracy classifying asbestos-cement roofs; a Catalan group built a tool on ordinary RGB aerial photos.
- **Use (inference):** the rule stays "a photo can raise suspicion, never clear it". Optionally add building year (from the customer or a register) as a second trigger: pre-1993 plus fibre-cement look = flag.

## 9. Privacy as a feature, not a footnote
- German legal sources treat photo metadata (location, time) as personal data; photos of an apartment interior intrude on privacy. Craft-business guidance separates object-only photos from photos showing people.
- **Use:** strip EXIF GPS before anything leaves our backend, blur faces and number plates, keep a per-visit data-retention note. **To verify:** which Gemini API tier and region the team uses and what its data-use terms say. Free tiers have historically allowed product-improvement use; check the current terms before the demo.

## 10. Smaller things (all inference)
- Offline-first capture: cellars and meter rooms often have no signal. Queue uploads and keep guidance working locally.
- Capture quality gate on device (blur, glare, too dark) before the pipeline sees the photo; ask for a retake while Uwe is still in the room.
- Reading-order of questions for a 60-year-old: one question at a time, confirm by voice, never ask him to type.

## Sources
- Confidence and abstention: arXiv 2604.17274, 2601.00138, 2504.14848 (VLM calibration); arXiv 2603.00924 (conformal extraction)
- Automation bias: arXiv 2509.08514, arXiv 2603.11821; Springer, Philosophy & Technology 2026 (s13347-026-01090-9)
- Public data: gdi.berlin.de LoD2 record; geodatenzentrum.de LoD2-DE documentation; developers.google.com/maps/documentation/solar (overview, release notes); marktstammdatenregister.de web-service documentation V25.2; arXiv 2304.10581
- Reading numbers: arXiv 2510.26865 (MeasureBench)
- Speech: aclanthology.org/2026.lrec-1.32; arXiv 2604.07354, 2606.07608, 2506.02894
- LiDAR and GNSS: ISPRS Annals X-4-2024-327; vendor accuracy guides (sketch-grade claims)
- Synthetic data: arXiv 2407.15680 (HaloQuest), 2602.02043
- Asbestos imagery: ISPRS Archives XLVIII-3-2024-273; MDPI Remote Sensing 16(8):1342
- Privacy: dr-datenschutz.de photo and apartment articles; wbs.legal photography and GDPR; legiscope.com craft-business GDPR guide
