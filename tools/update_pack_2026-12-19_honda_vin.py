# Update pack, Dec 19 2026: Honda Fit details from its VIN (no door label available). Only blank nameplate fields
# plus the trim in Year / make / model; keepOld:false so nothing is pushed into Notes.
import json, zipfile, sys
FIT = '2DebgxK$1CQOKCfL2SnRoI'
man = {'pack': 'eb-twin-update', 'version': 1, 'title': 'Honda Fit details from VIN (Dec 19, 2026)', 'tasks': [],
  'assets': [{'id': FIT, 'label': '2015 Honda Fit', 'keepOld': False, 'fields': {
    'Year / make / model': '2015 Honda Fit LX (CVT)',
    'Tire size': '185/60R15 84T (LX factory size)',
    'Tire pressure front (psi)': '33 psi cold', 'Tire pressure rear (psi)': '33 psi cold',
    'Full nameplate': 'No door label photo; from the VIN 3HGGK5H50FM715115 and published 2015 Fit LX specs, not read off the car.\n'
      'VIN pattern 3HGGK5H5: 2015 Fit LX, CVT automatic, 1.5 L 4-cylinder (L15B1), front-wheel drive, 5-door hatchback. Built in Mexico (VIN starts with 3).\n'
      'Tire pressures are the 2015 Fit LX placard values (33/33 psi with 185/60R15); confirm on the driver door-jamb sticker if it turns up.'}}]}
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('manifest.json', json.dumps(man, ensure_ascii=False, indent=1))
print('ok')
