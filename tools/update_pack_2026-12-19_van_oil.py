# Update pack, Dec 19 2026: starting values for the van's oil / filter tracking after today's oil change at 181,770 mi.
# Assumes today's change included a new oil filter and starts the air-filter count today (Emory can correct either).
import json, zipfile, sys
VAN = '2DebgxK$1CQOKCfL2SnREe'
man = {'pack': 'eb-twin-update', 'version': 1, 'title': 'Van oil change Dec 19, 2026 (181,770 mi)', 'tasks': [],
  'assets': [{'id': VAN, 'label': '2015 Ford Transit', 'fields': {'Mileage': '181,770', 'Last oil change (mi)': '181,770', 'Oil change every (mi)': '3,000',
    'Last oil filter (mi)': '181,770', 'Last air filter (mi)': '181,770'}}]}
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('manifest.json', json.dumps(man, indent=1))
print('ok')
