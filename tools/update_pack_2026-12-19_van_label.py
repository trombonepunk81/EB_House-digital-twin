# Update pack, Dec 19 2026: Ford Transit door-jamb certification label + correction of the filter mileages
# (the earlier van pack overwrote Emory's hand-entered values). keepOld:false, so no "Earlier …" lines; Notes restored.
import json, zipfile, sys
VAN = '2DebgxK$1CQOKCfL2SnREe'
NOTES = 'Turn the ignition to the ON position (engine off), then press and hold both the accelerator and brake pedals all the way down for about 25 seconds until the cluster confirms the oil reset is complete'
man = {'pack': 'eb-twin-update', 'version': 1, 'title': 'Van door label + filter mileage fix (Dec 19, 2026)', 'tasks': [],
  'assets': [{'id': VAN, 'label': '2015 Ford Transit', 'keepOld': False, 'fields': {
    'Last oil filter (mi)': '178,770', 'Last air filter (mi)': '175,770', 'Notes': NOTES,
    'Tire size': '235/65R16C 121/119R on 16×6.5J rims (front and rear)',
    'Tire pressure front (psi)': '49 psi cold (340 kPa)', 'Tire pressure rear (psi)': '74 psi cold (510 kPa)',
    'Manufactured': 'Nov 2014', 'GVWR': '9,000 lb (4,082 kg)', 'GAWR front / rear': '4,130 lb (1,873 kg) / 5,730 lb (2,599 kg)',
    'Paint / trim code': 'Exterior paint YZ (Oxford White) · interior trim CK',
    'Full nameplate': 'Ford Motor Co. safety certification label (driver door jamb), made in U.S.A., date 11/14\nVIN 1FBZX2ZM3FKA31197 · type: Bus (not school bus)\nCodes: WB 148 (148-in wheelbase) · INT TR CK · R V · AXLE 73 · TR 6 · SPR JJDD · RC 71\nLabel nos. F0325 · T0987 · 1201411246354 · 5U5A-3520472-AA\nSpare tire pressure and seating / max load are on the separate tire placard, not this label.'}}]}
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('manifest.json', json.dumps(man, ensure_ascii=False, indent=1))
print('ok')
