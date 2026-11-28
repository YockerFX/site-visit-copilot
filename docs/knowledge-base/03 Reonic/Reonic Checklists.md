---
tags: [reonic, architecture]
---
# Reonic Checklists

Source: [Reonic docs](https://docs.reonic.com/docs/en/settings-checklists-site-documentation-installation)

## Three checklist phases
1. **Lead qualification**: on the request; phone/written qualification.
2. **Offer consultation**: on the offer; the on-site visit record (already tagged as an AI feature). ← **this challenge**
3. **Site documentation (Baustellendokumentation)**: installation phase; what was installed, serials, customer sign-off.

## Building blocks (Reonic UI names)
Description text · Checklist · Selection · Images · Free text · Signature → map to the challenge's `Title/Description/Radio/Checkbox/Freetext/Image/Signature` ([[Checklist Format]]).

## Templates
- Admins build templates in Settings > Checklists, per phase.
- **Versioned:** existing projects keep their version; "Update checklists" preserves filled values (signatures, photos, text). Admins can "Merge data" or "Reset checklist".
- Every installer builds their own → our pipeline must be **schema-driven** → [[Any-Checklist Support]].

## In the field
Mobile app (iOS/Android/browser), offline-first, syncs later; photo docs, voice memos auto-transcribed and assigned to the project, LiDAR room measuring ([App](https://reonic.com/en-gb/product/360h/app/)).
