---
tags: [architecture]
---
# Output Format (suggested by Reonic, not mandatory)

```json
{
  "items": {
    "roof_tile_type": {
      "value": "Frankfurt pan tile", "status": "filled", "confidence": 0.9,
      "evidence": [{"type": "photo", "file": "05_roof_tiles_frankfurt_pan.jpg"}]
    },
    "photos_meter_cabinet": { "value": ["13_meter_cabinet_old.jpg"], "status": "filled" },
    "photo_house_connection_box": {
      "value": [], "status": "missing",
      "note": "No photo of the house connection box. Ask the consultant or homeowner for one."
    },
    "hot_water_supply": {
      "value": ["Hot water tank"], "status": "conflict",
      "evidence": [
        {"type": "transcript", "segment": 14, "quote": "we just have a small heater under the sink"},
        {"type": "photo", "file": "23_gas_boiler_with_tank.jpg"}
      ],
      "note": "Homeowner mentions an instantaneous heater, but the photo shows a tank."
    }
  },
  "flags": [
    {"level": "high", "text": "Old meter cabinet with screw fuses: replacement likely needed."}
  ]
}
```

## Our extensions
- `evidence[].bbox` for photo highlights; `evidence[].speaker`
- `flags[].facts`, `flags[].action`
- `source_rule` on resolved items (which [[Source Priority Rules]] row decided)
