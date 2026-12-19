# Update pack, Dec 19 2026: garage freezer + kitchen refrigerator, read from the app's "Nameplates for Claude" file.
# The nameplate photos are already on the assets (the app saved them), so this pack carries fields only.
import json, zipfile, sys
GAR, KIT = '05dMSDtwXACOEmjkPCivBK', '3EBm9mDUX1YhKNUMKPNMYP'
assets = [
 {'id': GAR, 'name': 'Freezer · Garage', 'label': 'Freezer · Garage (was "Refrigerator · Garage")',
  'fields': {'Manufacturer': 'Electrolux Home Products (Charlotte, NC)', 'Brand': 'Frigidaire', 'Model': 'FFFU13F2VW', 'Serial': '8A01522050',
    'Manufactured': '2020-04-01', 'Capacity': '13 cu ft · upright freezer, frost-free, garage ready', 'Efficiency': '424 kWh/yr (Frigidaire spec; not Energy Star)',
    'Voltage / phase': '115 V · 1 phase · 60 Hz', 'Service contact': 'Frigidaire · 1-800-374-4432 · frigidaire.com',
    'Full nameplate': 'Rated current: 1.7 A · defrost heater 190 W\nRefrigerant: R600a · 2.187 oz (62 g)\nInsulation blowing agent: cyclopentane\nDesign pressures: high side 150 psi (1034 kPa) · low side 60 psi (414 kPa)\nCabinet: 67.64" to top of hinge (67.72" to top of door) × 27.72" W × 25.59" D (with doors, without handles)\nFree-standing installation only · Made in China · CSA, Energy Verified 275088\nManufacture date on label: 04-2020.'}},
 {'id': KIT, 'label': 'Refrigerator · Kitchen',
  'fields': {'Manufacturer': 'LG Electronics', 'Brand': 'LG', 'Model': 'LFX25974ST /04', 'Serial': '303TRNG1E983',
    'Manufactured': '2013-03-01', 'Capacity': '24 cu ft · 3-door French door, stainless (LG lists 24.1 cu ft: 16.4 fridge + 7.7 freezer)',
    'Efficiency': 'Energy Star / CEE Tier 1 (per LG spec sheet)', 'Voltage / phase': '115 V · 1 phase · 60 Hz',
    'Service contact': 'LG · 1-800-243-0000 · lg.com',
    'Full nameplate': 'Rated current: 5.2 A\nRefrigerant: R134a · 5.29 oz\nDesign pressures: high side 400 psig · low side 140 psig\nDimensions: 35 3/4" W × 34 1/4" D × 69 3/4" H\nUL listed household refrigerator 656U · CSA Energy Verified 162279 · AHAM\nLabel no. TAB35777601 · Made in China\nLabel says manufactured 2013; the month (March) is decoded from the serial (3 = 2013, 03 = March).\nWater filter: LT500P (per LG spec sheet).'}},
]
man = {'pack': 'eb-twin-update', 'version': 1, 'title': 'Nameplates · garage freezer + kitchen refrigerator (Dec 19, 2026)', 'assets': assets, 'tasks': []}
out = sys.argv[1] if len(sys.argv) > 1 else 'pack.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('manifest.json', json.dumps(man, ensure_ascii=False, indent=1))
print('wrote', out)
