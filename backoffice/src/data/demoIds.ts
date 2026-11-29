// HACK: demo-visit specific UI affordances. These ids come from the seeded demo visit
// (eval/visits/demo-lindenweg) and drive a few one-click resolve buttons in the UI.
export const DEMO_IDS = {
  visitLindenweg: 'demo-lindenweg',
  flagMeterCabinet: 'flag_meter_cabinet',
  flagAsbestos: 'flag_asbestos',
  flagHotWater: 'flag_hot_water',
  flagHakMissing: 'flag_hak_missing',
  // Reonic ImagePart 'Service connection box (HAK)' (app/mappings/reonic_h360_offer_en.json).
  hakReonicPartId: 'd9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0',
} as const
