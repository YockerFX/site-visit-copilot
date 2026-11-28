---
tags: [domain, red-flag, architecture]
---
# Red Flag Catalogue

Encode as **explicit rules over extracted facts** (deterministic code), not hopes that the LLM notices. Each flag carries: (a) facts that fired it, (b) evidence per fact, (c) recommended action.

| Flag | Severity | Trigger | Why expensive | Note |
| --- | --- | --- | --- | --- |
| Possible asbestos roof | High | Fibre cement in photo OR roof/house pre-1993 in transcript; both = high confidence | PV forbidden; roof first | [[Asbestos Roofs]] |
| Meter cabinet likely needs replacement | High | Screw fuses, Bakelite/wood board, Ferraris meter, no free meter place, no comm space | €1.5–3k, 1–2 days | [[Meter Cabinet]] |
| Main fuse unknown / too small | High if HP or wallbox | No HAK photo, illegible, or ≤35 A with HP + wallbox + tankless heater | Grid reinforcement, weeks | [[House Connection & Main Fuse]] |
| No hot water tank, HP planned | Medium | Combi boiler / instantaneous heater; HP in scope | New tank + space | [[Heating & Hot Water]] |
| HP too close to neighbours | Medium | <5 m or 5–10 m, corner/wall | TA Lärm risk | [[Heat Pump Location & Noise]] |
| Indoor unit can't be brought in | Medium | Narrow/steep stairs, small door | Install-day surprise | [[Heating & Hot Water]] |
| Special roof covering | Medium | Beaver tail, slate | +10–25% mounting | [[Roof Coverings]] |
| Unmentioned existing system | Medium | Solar thermal / old PV / wallbox visible, not in transcript | Changes design | [[Roof Obstacles & Existing Systems]] |
| Roof obstacles / shading | Low–Med | Chimney, dormer, skylight, dish, tree | Less area | [[Roof Obstacles & Existing Systems]] |
| Listed building / ownership unclear | High (blocks) | "Denkmalschutz", tenant, co-ownership, heirs | Permits/consent | |
| Scaffolding obstacle | Low–Med | Conservatory, slope, street façade | Special scaffold/permit | [[Scaffolding & Access]] |
| Bad or missing photo | Varies | Blur, dark, glare, finger, wrong subject, empty Image slot | Second visit | [[Failure Modes]] |

## Rule sketch
```python
if facts.roof.material in {"fibre_cement", "corrugated_cement"} or (facts.roof.year and facts.roof.year < 1993):
    flag("high", "Possible asbestos roof", action="Order asbestos test before planning PV",
         evidence=facts.evidence("roof.material", "roof.year"))
```
