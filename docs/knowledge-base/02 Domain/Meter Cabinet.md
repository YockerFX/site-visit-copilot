---
tags: [domain, red-flag]
aliases: [Zählerschrank, meter cabinet]
---
# Meter Cabinet (Zählerschrank)

**Why it matters:** one of the most expensive surprises. Old cabinets often must be replaced before PV or a heat pump can be connected. Replacement ≈ **€1,500–3,000**, **1–2 working days**, paid by the owner ([photovoltaik.info](https://www.photovoltaik.info/zaehlerschrank-modernisieren/)).

## Rules
- National rule: **VDE-AR-N 4100** ("TAR Niederspannung") + each grid operator's **TAB** ([ema-energiewelt](https://ema-energiewelt.de/wissen/zaehlerschrank-erneuern-waermepumpe-wallbox-muenchen-2026)).
- Adding PV / heat pump / wallbox = changing the installation → the extension must meet current rules; for very old cabinets a rebuild is often cheaper (same source).
- **§14a EnWG:** heat pumps and wallboxes > 4.2 kW are controllable; "Modul 2" needs a separate meter place (same source).
- Only the grid operator or a registered electrician may work between house fuse and meter (NAV §13).
- Because rules vary by operator ([[Glossary]] → TAB), treat "replacement needed" as a **likely** flag, not a verdict.

## Visual signs of an outdated cabinet (vision prompt checklist)
- [ ] Black Bakelite meter panels
- [ ] Screw-in fuses (Diazed), no circuit breakers / RCDs
- [ ] Wooden mounting board
- [ ] Ferraris meter (spinning disc)
- [ ] No free meter place (needed for §14a / second meter)
- [ ] No ~30 cm communication space above the meter (smart meter gateway/router) — most common reason an old cabinet can't be kept ([photovoltaik.info](https://www.photovoltaik.info/zaehlerschrank-modernisieren/))
- [ ] No surge protection, no selective main switch (SH-Schalter)

## Copilot notes
- Covers usually stay on during visits (live parts behind) → photos often incomplete → **needs human**, not a guess.
- Candidate fact keys for [[Fact Layer]]: `meter_cabinet.fuse_type`, `.board_material`, `.meter_type`, `.free_meter_places`, `.has_comm_space`, `.has_surge_protection`, `.cover_closed`.
- Feeds flag: [[Red Flag Catalogue]] → "Meter cabinet likely needs replacement".
