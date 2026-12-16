# EB House Twin

A home "digital twin" for household tasks. Floor plans come from a Revit IFC export; tasks, assets, comments and references are added in the browser.

## Files
- `index.html`: the app (no build step)
- `model.json`: levels, rooms, walls, doors, windows, and the site (lot, fence, gates, shed, driveway), generated from the IFC
- `ifc_to_model.py`: converter, standard-library Python only

## Update the model from Revit
1. In Revit, export to IFC (IFC2x3 Coordination View is fine; turn on "Export Revit property sets").
2. Run: `python3 ifc_to_model.py "3407 Summit Glen.ifc" model.json`
   This writes `model.json` (2D) and `mesh.json` (3D) side by side.
3. Commit both files. Tasks and assets stay attached by their IDs.

## Tabs
- **Lot**: yard, house, driveway, porch and shed are outdoor areas (automatic assets); fence, gates and chimney can be made assets.
- **First Floor / Second Floor**: rooms are automatic assets; doors and windows can be made assets.
- **Attic**: Main Attic and Autumn Attic rooms.

Site pieces are recognised by the "EBTwin: ..." Comments tags written by the Dynamo script (`revit/EBTwin_Build.dyn`).

## Fixtures and equipment
Plumbing fixtures, appliances, electrical panels, HVAC units and furniture placed in Revit show up as tappable elements on their level (Roof-level items such as air handlers appear on the Attic tab; ground-floor items outside every room, like AC condensers and the grill, appear on the Lot tab). They are sorted into app categories by name, e.g. "Water Heater" goes to Plumbing and "Panel" to Electrical, and named by type and room ("Sink 2 · Master Bathroom").

Everything except cabinets, countertops and furniture is an asset automatically. Use "Remove from assets" in the app to drop one; that choice is kept when the model is updated.

## Asset fields
- **Standard fields** belong to a category (e.g. every Plumbing asset gets "Model" and "Serial number").
- **Attributes** are per-asset: "+ Add attribute" adds "Attribute 1", "Attribute 2"... Rename it, pick a type (text, number, date, link) and fill it in. "Use on every Plumbing" promotes it to a standard field for the whole category.

## 3D view
The app has a 2D / 3D switch above the plan. In 3D, the level tabs cut the model at that floor
(Lot shows everything, Attic hides the roof). Tap anything to open it, use + Task to pin a task
on any surface, and drag a selected task's pin to move it. `3d.html` is a standalone viewer for
showing the model to someone without the task data.

## Installing on phones and tablets
Open the site, then iPhone/iPad: Safari > Share > Add to Home Screen; Android: Chrome > menu > Install app.
`sw.js` caches the app and model so it opens offline. When you change `index.html`, bump `VERSION` in `sw.js`
so installed copies pick up the update (they show a "new version is ready" bar).

## Hosting
Turn on GitHub Pages for this repo (Settings -> Pages -> deploy from branch, root folder).
The page must be served over http(s); opening index.html straight from disk will not load model.json.

## Data
Version 1 stores tasks, assets, comments and files in the browser's IndexedDB, per device.
Next step: Supabase for shared sign-in, a shared database, and file storage.
