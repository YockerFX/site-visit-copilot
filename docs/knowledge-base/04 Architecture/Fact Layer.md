---
tags: [architecture]
---
# Fact Layer

A shared store of **facts about the house**, keyed by a small domain ontology. Photo and speech extractors write to the **same keys**, so conflicts become visible.

## Why
- **Cross-checking:** photo fact vs. speech fact on one key.
- **Any checklist:** new template = new item → fact mapping only ([[Any-Checklist Support]]).
- **Cheap updates:** edits touch facts; dependents recompute ([[Refinement Loop]]).

## Fact record (sketch)
```json
{
  "key": "hot_water.tank_present",
  "candidates": [
    {"value": false, "source": "transcript", "speaker": "homeowner", "segment": 14,
     "quote": "we just have a small heater under the sink", "hedged": false, "conf": 0.6},
    {"value": true, "source": "photo", "file": "23_gas_boiler_with_tank.jpg",
     "bbox": [120, 340, 880, 760], "quality": ["ok"], "conf": 0.85}
  ],
  "resolved": null,
  "status": "conflict"
}
```

## Starter ontology (extend from schema.json)
- `roof.material`, `roof.tile_type`, `roof.year`, `roof.condition`, `roof.obstacles[]`, `roof.existing_systems[]`
- `meter_cabinet.fuse_type`, `.board_material`, `.meter_type`, `.free_meter_places`, `.has_comm_space`, `.cover_closed`
- `grid_connection.main_fuse_amps`, `.phases`
- `heating.type`, `heating.age`, `hot_water.tank_present`, `hot_water.instantaneous_heater`
- `heat_pump.location_candidate`, `.distance_to_neighbour_bucket`, `.wall_opening_possible`
- `access.stairs_width`, `access.scaffolding_possible`
- `customer.wants[]`, `customer.timeline`, `customer.owner`, `building.listed`, `building.year`

Related: [[Pipeline Overview]] · [[Source Priority Rules]]
