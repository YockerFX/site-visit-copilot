---
tags: [architecture, stretch]
---
# Any-Checklist Support

1. Load `schema.json`; walk Block → Segment → Item.
2. Keep Title/Description items as prompt context.
3. Evaluate visibility conditions per item (check exact syntax in schema → [[Questions for Reonic Experts]]).
4. LLM generates **item → fact key mapping** once per template; cache it; admin-editable.
5. Unknown items fall back to direct extraction from all evidence.
6. **Demo:** run a second, different checklist built from the same blocks.

Related: [[Reonic Checklists]] · [[Checklist Format]] · [[Fact Layer]]
