---
tags: [domain, red-flag]
aliases: [HAK, Hausanschlusskasten, main fuse]
---
# House Connection & Main Fuse (HAK)

- PV + wallbox + heat pump almost always needs a stronger grid connection ([photovoltaik.info](https://www.photovoltaik.info/hausanschlusskasten-verstaerkung-pv-installation/)).
- Heat pump ≈ 2–5 kW electrical; **3×63 A ≈ 44 kW**, usually enough for all three ([photovoltaik.info](https://www.photovoltaik.info/hausanschluss-pv-speicher-wallbox-waermepumpe/)).
- **3×35 A or less** gets tight when tankless heater + heat pump + stove run at once ([v2charge](https://v2charge.com/de/?p=448209)).
- HAK is **sealed** by the grid operator; never opened by homeowners. Rating may be printed or visible through a window; often not.
- Main switch rating ≠ grid connection capacity ([hausbau-forum](https://www.hausbau-forum.de/posts/690734/)).

## Copilot notes
- Extract `grid_connection.main_fuse_amps` only if legible (use high `media_resolution` for labels — [[Tech Stack & Partners]]).
- If heat pump or wallbox in scope and rating unknown → flag "Main fuse rating unknown" + action "ask for photo of HAK label".
- Missing HAK photo is the classic **missing** status example in the brief.
