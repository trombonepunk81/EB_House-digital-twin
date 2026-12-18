# Example update-pack builder (Dec 18, 2026 nameplate round). Photos came from chat uploads, so the paths are
# session-specific; copy this file and change the asset list for the next round. Output: a .zip the app imports
# in Settings > Import an update pack. Format: see the comment above readPack() in index.html.
import json, zipfile, io, os
from PIL import Image, ImageOps
U = '/mnt/user-data/uploads/'
C01, C02, C03 = '1wVKWbfnTApPmiRPXUx6aF', '1wVKWbfnTApPmiRPXUx63t', '1wVKWbfnTApPmiRPXUx6U5'
AH01, AH02 = '1wVKWbfnTApPmiRPXUx92y', '1wVKWbfnTApPmiRPXUx9VX'
WH, WT, PANEL, MS = '3EBm9mDUX1YhKNUMKPNHqd', '2DebgxK$1CQOKCfL2SnOCk', '3SVoanJ0rCpBwl3ZgxPjeo', '1wVKWbfnTApPmiRPXUx5Vo'
SVC = 'Wall Heating & Air Conditioning, Inc. · 770-736-5207'
files = {}
def img(src, name, maxpx=1800, q=80, rotate=0, mirror=False):
    im = ImageOps.exif_transpose(Image.open(U + src)).convert('RGB')
    if rotate: im = im.rotate(rotate, expand=True)
    if mirror: im = ImageOps.mirror(im)
    im.thumbnail((maxpx, maxpx), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, 'JPEG', quality=q, optimize=True, progressive=True)
    path = 'photos/' + name; files[path] = b.getvalue(); return path
P = lambda s, n: img(s, n)                       # photo of the asset
N = lambda s, n, **k: img(s, n, 2400, 85, **k)   # nameplate: keep it sharp enough to read

assets = [
 {'id': C01, 'label': 'AC condenser 01 - Main Floor',
  'fields': {'Manufacturer': 'Goodman Manufacturing Company, L.P. (Houston, TX)', 'Brand': 'Amana', 'Model': 'ASX130301CD', 'Serial': '1407192828',
    'Manufactured': '2014-07-01', 'Capacity': '2.5 tons (30,000 BTU/h)', 'Efficiency': '13 SEER', 'Refrigerant': 'R-410A · 62 oz factory charge',
    'Voltage / phase': '208–230 V · 1 phase · 60 Hz', 'Breaker size': '25 A max (time-delay fuse or HACR breaker)', 'Min circuit amps': '16.7 A',
    'Service contact': SVC, 'Paired with': AH01,
    'Full nameplate': 'Voltage range: 197–253 V\nCompressor: RLA 12.8 A · LRA 64 A\nFan motor: FLA 0.7 A · 1/8 HP\nFactory test pressure: low 240 psig · high 450 psig\nLabel part no. SR1438174 · ETL listed (Intertek 26788) · AHRI certified (Unitary Small AC)\nManufactured month decoded from the serial (14 = 2014, 07 = July); the day is not on the label.'},
  'photos': [P('d433958a-image.png', 'AC condenser 01 - unit.jpg')], 'nameplate': [N('6a491082-image.png', 'AC condenser 01 - nameplate.jpg')]},
 {'id': C02, 'label': 'AC condenser 02 - Upstairs',
  'fields': {'Manufacturer': 'Daikin Comfort Technologies Manufacturing, L.P. (Waller, TX)', 'Brand': 'Daikin', 'Model': 'DX5SEA2410AB', 'Serial': '2404160787',
    'Manufactured': '2024-04-01', 'Capacity': '2 tons (24,000 BTU/h)', 'Efficiency': 'Up to 15.2 SEER2 (DX5SE series, single-stage)', 'Refrigerant': 'R-410A · 72 oz (2.04 kg) factory charge',
    'Voltage / phase': '208–230 V · 1 phase · 60 Hz', 'Breaker size': '25 A max (time-delay fuse or HACR breaker)', 'Min circuit amps': '15.4 A',
    'Service contact': SVC, 'Paired with': AH02,
    'Full nameplate': 'Voltage range: 197–253 V\nCompressor: RLA 11.5 A · LRA 59.5 A\nFan motor: FLA 0.95 A · 1/6 HP\nMax allowable pressure: 620 psig (4.27 MPa)\nTest pressure: 450 psig (3.1 MPa)\nShort-circuit rating: 5 kA rms symmetrical, 600 V max\nIP rating: IPX4 · Part no. SR3R01292 · ETL listed (Intertek 5004994) · AHRI certified · label year 2024\nManufactured month decoded from the serial (24 = 2024, 04 = April).'},
  'notesAppend': 'Outdoor unit replaced around 2024; the upstairs furnace and coil in the attic are older.',
  'photos': [P('c39e2e00-image.png', 'AC condenser 02 - unit.jpg')], 'nameplate': [N('0106054c-image.png', 'AC condenser 02 - nameplate.jpg')]},
 {'id': C03, 'label': 'AC condenser 03 - Office',
  'fields': {'Manufacturer': 'Daikin Industries, Ltd. (made by Daikin Malaysia Sdn. Bhd.)', 'Brand': 'Daikin', 'Model': 'RX09AXVJU', 'Serial': 'K010868',
    'Manufactured': '2022-01-01', 'Capacity': '0.75 ton (9,000 BTU/h) · ductless mini-split heat pump, outdoor unit', 'Efficiency': '19 SEER · 12.5 EER · 10 HSPF (Daikin 19 Series)',
    'Refrigerant': 'R-410A · 1.54 lb (0.70 kg)', 'Voltage / phase': '208/230 V · 1 phase · 60 Hz', 'Breaker size': '15 A max', 'Min circuit amps': '8.7 A',
    'Paired with': MS,
    'Full nameplate': 'Inverter (variable-speed) compressor: RLA 8.5 A · LRA 8.5 A\nFan motor: FLA 0.36 A · 41 W\nDesign pressure: high side 536 psig · low side 236 psig\nWeight: 57 lb (26 kg)\nShort-circuit rating: 5 kA rms symmetrical, 600 V max · IP rating IPX4\nB/No. 20650203 · ANSI/UL 1995 · CSA C22.2 No. 236 · ETL listed (Intertek 5009671)\nAHRI certified (Unitary Small HP) · Made in Malaysia · manufacture date on label: 2022.01'},
  'photos': [P('b2b21f35-image.png', 'AC condenser 03 - unit.jpg')],
  'nameplate': [N('edfa2a7f-image.png', 'AC condenser 03 - nameplate.jpg'), N('c29660f9-image.png', 'AC condenser 03 - serial label.jpg')]},
 {'id': MS, 'label': 'Mini-split · Office',
  'fields': {'Manufacturer': 'Daikin Industries, Ltd.', 'Brand': 'Daikin', 'Model': 'FTX09AXVJU', 'Serial': 'K008518',
    'Manufactured': '2021-09-01', 'Capacity': '0.75 ton (9,000 BTU/h) · wall-mounted indoor unit', 'Efficiency': '19 SEER · 12.5 EER · 10 HSPF (Daikin 19 Series)',
    'Refrigerant': 'R-410A (charge is in the outdoor unit)', 'Voltage / phase': '208/230 V · 1 phase · 60 Hz (powered from the outdoor unit)',
    'Filter size': 'Washable filters behind the front panel', 'Paired with': C03, 'Install date': '2022-01-01',
    'Full nameplate': 'Fan motor: FLA 0.30 A · 38 W\nWeight: 20 lb (9.0 kg)\nDesign pressure: high side 536 psig · low side 236 psig\nShort-circuit rating: 5 kA rms symmetrical, 600 V max · IP rating IPX0 (indoor)\nB/No. 20643813 · ANSI/UL 1995 · CSA C22.2 No. 236 · ETL listed (Intertek 5009671)\nWiring diagram (part no. 3P599152-1 C): terminals 1 black, 2 white, 3 red + green/yellow ground to the outdoor unit; board fuses 250 VAC T3.15A; optional Wi-Fi adapter port (CN_S21) and wired accessory port (CN_NS).'},
  'notesAppend': 'Installed around early 2022 (indoor unit built Sep 2021, outdoor unit Jan 2022); install date is approximate.',
  'photos': [P('12e4c00c-image.png', 'Mini-split - indoor unit.jpg')],
  'nameplate': [N('57bca82b-image.png', 'Mini-split - nameplate.jpg', mirror=True), N('43d5a666-image.png', 'Mini-split - serial label.jpg')],
  'refs': [{'file': N('0433f3e9-image.png', 'Mini-split - wiring diagram.jpg'), 'name': 'Mini-split - wiring diagram.jpg'}],
  'schedules': [{'name': 'Clean indoor unit filters', 'every': 1, 'unit': 'months', 'lead': 3, 'next': '2027-01-15'}]},
 {'id': WH, 'label': 'Water heater · Garage',
  'fields': {'Manufacturer': 'A. O. Smith Corporation (McBee, SC)', 'Brand': 'A. O. Smith (sold by Lowe\u2019s)', 'Model': 'G9-T5040NVR 400', 'Serial': '2233130599356',
    'Manufactured': '2022-08-16', 'Capacity': '50 gal · recovery 43 gal/hr', 'Fuel': 'Natural gas · 40,000 BTU/h input',
    'Warranty end': '2034-07-17', 'Purchased from': 'Lowe\u2019s',
    'Full nameplate': 'Automatic storage water heater (gas, atmospheric vent)\nGas pressures (in. w.c.): manifold 4 · max inlet 14 · min inlet 5\nMax working pressure: 150 psi\nAltitude: 0–10,100 ft\nItem ID 100341640 · Standard CSA/ANSI Z21.10.1/CSA 4.1-2019 · build date 08/16/2022\nLowe\u2019s full model: G9-T5040NVR 400,962543,MAG (962543 is probably Lowe\u2019s item number; MAG probably the magnesium anode). Lowe\u2019s lists the serial as 130599356.'},
  'notesAppend': 'Thermal expansion tank mounted above the heater on the water line. Its air charge should be checked now and then; it is a wear item.',
  'photos': [P('0a2e6637-image.png', 'Water heater - unit.jpg')], 'nameplate': [N('d01b4f04-image.png', 'Water heater - nameplate.jpg')],
  'refs': [{'file': img('81743585-image.png', 'Water heater - Lowes warranty page.jpg', 1400, 85), 'name': 'Water heater - Lowes warranty page.jpg'}]},
 {'id': WT, 'label': 'Water treatment system · Garage', 'name': 'Water treatment system · Garage',
  'fields': {'Manufacturer': 'RainSoft (division of Aquion, Inc., Elk Grove Village, IL)', 'Brand': 'RainSoft', 'Model': 'TC 50 T 110V PT OD', 'Serial': '1312654',
    'Manufactured': '2012-12-05', 'Capacity': '6,600 grains at 2.0 lb salt · 13,500 grains at 7.5 lb salt', 'Efficiency': 'N/A (per label)',
    'Voltage / phase': '24 VAC · 40 VA · 50/60 Hz', 'Service contact': 'RainSoft · 1-800-860-SOFT · rainsoft.com',
    'Full nameplate': 'Water softener, conforms to NSF/ANSI 44\nPart no. 31693 · serial last digits slightly smudged on the label\nPressure rating: WQA 20–120 psi (138/827 kPa) · CSA 20–80 psi (138/551 kPa)\nOperating temperature: 40–100 °F (4.4–38 °C)\nUL listed (97H8) · WQA · CE\nDate on label: 12/05/12'},
  'notesAppend': 'System parts: (1) softener tank with the RainSoft control head; (2) a second RainSoft tank with its own valve and no controller, plumbed in series (likely a filter, e.g. carbon); (3) the brine/salt tank, holding 4 × 50 lb salt blocks. Each regeneration uses 2–7.5 lb of salt depending on the setting.',
  'photos': [P('904b7dd3-image.png', 'Water treatment - tanks.jpg')], 'nameplate': [N('79637937-image.png', 'Water treatment - nameplate.jpg')]},
 {'id': PANEL, 'label': 'Electrical panel · Garage',
  'fields': {'Manufacturer': 'Siemens', 'Brand': 'Siemens', 'Model': 'G3040ML1200 (indoor load center, series E)',
    'Capacity': '200 A max · 30 spaces / 40 circuits · main lugs', 'Voltage / phase': '120/240 V · 1 phase · 3 wire (also listed for 208Y/120 V)',
    'Full nameplate': 'Catalog no. G3040ML1200 · series E · enclosure Type 1 (indoor)\nSuitable for use as service equipment\nUse copper or aluminum wire rated 60/75 °C\nMain terminals A, B, N: 250 kcmil–1 AWG, 340 lb-in · ground: 2/0–4 AWG, 45 lb-in\nBranch breakers: Siemens QP / QT\nUL listed Class CTL enclosed panelboard, issue no. C-1012 · label G2596'},
  'notesAppend': '"ML" means main lugs: this panel has no main breaker of its own, so the main shutoff is probably outside at the meter. Worth confirming.\nThe door has the handwritten circuit directory and a builder\u2019s Duron "Finish Schedule" sticker with the original paint colors. Close-up photos of both would let us record circuits and colors.',
  'photos': [P('55ab9a73-image.png', 'Electrical panel - open.jpg')], 'nameplate': [N('f5e327fe-image.png', 'Electrical panel - label.jpg', rotate=270)]},
 {'id': AH01, 'label': 'Air handler 01 - Main Floor',
  'fields': {'Manufacturer': 'Goodman Manufacturing (Amana brand)', 'Brand': 'Amana', 'Efficiency': '80% AFUE (EnergyGuide label)', 'Fuel': 'Natural gas',
    'Service contact': SVC, 'Paired with': C01},
  'notesAppend': 'Gas furnace with the cased cooling coil on top; metal flue vent; white PVC condensate lines; AquaGuard condensate float switch (label on the lower door). Nameplate not recorded yet: it is usually inside the lower (blower) door. Turn the power off before opening it. Probably installed with AC condenser 01 (Amana, 2014).',
  'photos': [P('4c1805f8-image.png', 'Air handler 01 - furnace.jpg')]},
 {'id': AH02, 'label': 'Air handler 02 - Upstairs',
  'fields': {'Manufacturer': 'Goodman Manufacturing (Amana brand)', 'Brand': 'Amana', 'Fuel': 'Natural gas', 'Service contact': SVC, 'Paired with': C02},
  'notesAppend': 'Gas furnace ("UP" written on top) with the cased cooling coil on top; metal flue vent; AquaGuard condensate float switch. Nameplate not recorded yet: usually inside the lower (blower) door. The outdoor unit (AC condenser 02) was replaced in 2024; this furnace is older. Insulation is torn on a duct or line just above the unit (see photo).',
  'photos': [P('935a90ff-image.png', 'Air handler 02 - furnace.jpg')]},
]
tasks = [
 {'title': 'Photograph both furnace nameplates (inside the lower doors)', 'assetId': AH01, 'typeId': 'inspect', 'priority': 'low'},
 {'title': 'Check the torn insulation above the upstairs furnace', 'assetId': AH02, 'typeId': 'inspect', 'priority': 'med'},
 {'title': 'Trim the shrub back from the mini-split outdoor unit', 'assetId': C03, 'typeId': 'yard', 'priority': 'low'},
]
manifest = {'pack': 'eb-twin-update', 'version': 1, 'title': 'Nameplates & photos · Dec 18, 2026', 'created': '2026-12-18', 'assets': assets, 'tasks': tasks}
os.makedirs('/home/claude/pack/out', exist_ok=True)
out = '/home/claude/pack/out/EB House Twin update - nameplates 2026-12-18.zip'
with zipfile.ZipFile(out, 'w') as z:
    z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
    for k, v in files.items(): z.writestr(k, v, compress_type=zipfile.ZIP_STORED)
print(out, os.path.getsize(out) // 1024, 'KB,', len(files), 'images')
for k, v in files.items(): print(f'  {len(v)//1024:5d} KB  {k}')
