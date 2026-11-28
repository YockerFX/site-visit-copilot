---
tags: [architecture]
---
# Refinement Loop

- User corrections become a **"human" source** with top priority ([[Source Priority Rules]]).
- Dependency graph: photo → facts → items → flags. Recompute only what an edit touches.
- **Add photo:** rerun quality + classify + photo facts for that photo, then reconcile → resolve → status.
- **Edit field:** pin fact as human; re-resolve dependents; flags update.
- Must feel instant: this is demo step 3 ([[Demo Script]]).
