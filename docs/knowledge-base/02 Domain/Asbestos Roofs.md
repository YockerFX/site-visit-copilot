---
tags: [domain, red-flag]
aliases: [asbestos, Eternit, Asbestzement]
---
# Asbestos Roofs

**Must be caught in the demo.**

- Asbestos fibre cement was used mostly as corrugated sheets ("Eternit") on houses, garages, sheds; **banned in Germany since 1993** ([photovoltaik.info](https://www.photovoltaik.info/asbestdach-pv-plaung-erkennen-schutzmassnahmen/)).
- Rule of thumb: fibre-cement roofs installed **before 1990** very likely contain asbestos ([photovoltaik.info](https://www.photovoltaik.info/photovoltaik-faserzementdach-befestigung/)).
- **Mounting PV on asbestos-cement roofs is prohibited** (Gefahrstoffverordnung), with criminal consequences ([BG ETEM](https://medien.bgetem.de/medienportal/artikel/SkIwMTk-/@@download/download)). Covering/raising frames over it also forbidden ([immowelt](https://www.immowelt.de/ratgeber/news/altbau-vor-1993-diese-asbest-pflichten-gelten-beim-renovieren)).
- One installer guide puts the full path (removal + new roof + PV) at €20,000–35,000 ([reduco](https://reduco.ai/blog/solar/photovoltaik-asbestdach-eternit)).

## Visual cues
- Grey-green or grey-black **corrugated sheets**, weathering, moss
- Small-format **artificial-slate shingles**
- ⚠️ Asbestos-free look-alikes exist under the same brand name ([LfU Bayern](https://www.lfu.bayern.de/abfall/schadstoffratgeber_gebaeuderueckbau/suchregister/doc/410.pdf))

## Copilot rule
- A photo can **raise** suspicion, never **clear** it.
- Combine `roof.material = fibre_cement` (photo) + `roof.year < 1993` (transcript, e.g. "roof is original, house from 1972") → high-severity flag, high confidence.
- Either alone → flag with lower confidence.
- Resolution: lab test / documentation → status **needs human**.
