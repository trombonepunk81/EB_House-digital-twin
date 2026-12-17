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

## Data and sync
Each device keeps a copy in the browser (IndexedDB) so the app works offline.
Signed-in devices sync through Supabase (project `eyiltflydxskkclwdzix`):
- Sign-in is by emailed link. Only addresses in the `members` table can read or write, and new sign-ups are turned off.
- Everything the app saves is a row in `records` (kind + id, JSON data). Deletes are kept as marks so other devices learn about them. The server stamps each change; the newest change wins, and edits made offline go up on the next sync.
- Photos and files go in the private `files` storage bucket.
- `supabase/setup.sql` creates all of this. It is safe to run again.

To add someone: run `insert into public.members (email, name) values ('them@example.com', 'Name');` in the SQL Editor, then invite them under Authentication > Users.

Sync only runs on the published site. The key in `index.html` is the publishable key, which is meant to be public; never put the secret key in this repo.

## Daily digest and notifications
Each member picks their own digest settings in Settings > Notifications: time (on the hour or half hour, Eastern), days, email and/or notifications, how far ahead to look, and everything vs. only their tasks. Settings are stored per person in `notify_prefs`, so they apply on all of that person's devices. Nothing is sent on days with nothing due. Default: 8:00 AM every day, both channels, 7 days ahead, everything.
- `supabase/functions/daily-digest/index.ts`: the Supabase Edge Function (one file, no imports). It also serves the app's notification key and the "Send a test" / "Email me today's digest now" buttons.
- `supabase/alerts.sql`: device list and server-only tables. `supabase/notify_prefs.sql`: per-person settings, the per-person sent log, and the pg_cron job that calls the function every half hour.
- Needs the `RESEND_API_KEY` secret under Edge Functions > Secrets. The function's "Verify JWT" setting is off; it checks a database-held secret for the hourly call and member sign-in for the buttons.
- iPhone/iPad: notifications only work in the home-screen app (iOS 16.4 or later).
