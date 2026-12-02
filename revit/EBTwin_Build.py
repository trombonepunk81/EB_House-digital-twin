# =============================================================================
# EB House Twin - roof, attic, site and shed builder
# For: 3407 Summit Glen (Revit 2025, Dynamo 3.x, Python engine: CPython3)
#
# HOW TO RUN
#   1. Save a copy of the .rvt first (this script edits the model).
#   2. Manage > Dynamo. Set the run mode (bottom left) to MANUAL.
#   3. Open EBTwin_Build.dyn, or place a Python Script node, set its engine
#      to CPython3, paste this whole file in, and click Run.
#   4. Read the node's output: it lists what was built and anything to fix.
#
# RE-RUNNING IS SAFE: everything this script creates is tagged in the
# Comments parameter with "EBTwin:". Each run deletes and rebuilds only the
# tagged pieces that belong to the steps switched on in BUILD.
#
# All X/Y numbers below are in feet, in the coordinates of your IFC export.
# The script lines them up with Revit using wall 588585 (front wall).
# =============================================================================
import clr, math, System
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB.Structure import StructuralType
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
from System.Collections.Generic import List

doc = DocumentManager.Instance.CurrentDBDocument
TAG = 'EBTwin'
log = []
def say(msg): log.append(str(msg))

# ----------------------------------------------------------------- SETTINGS --
# THIS RUN: fixes the wall between the garage wing and the main house, then
# redoes the attics and second-floor ceilings to match. Your roofs, windows,
# fence, shed and driveway are left alone.
# For a full rebuild later, set everything to True (that resets those pieces
# to the settings below, so any hand edits to them would be replaced).
BUILD = dict(roofs=False, attach_walls=False, porch=False, chimney=False,
             junction=True, attics=True, ceilings=True,
             windows=False, fence=False, driveway=False, shed=False)

LEVEL_NAMES = {'first': 'First Floor', 'second': 'Second Floor', 'roof': 'Roof'}
DELETE_ELEMENT_IDS = [595596]          # your hand-made roof; set [] to keep it
# If Revit refuses a roof shape (the output says 'RolledBack'), put its name
# here to build the simpler rectangular version instead, e.g. ['Main roof']
FORCE_FALLBACK = []

# Reference walls used to line up IFC coordinates with Revit
REF_WALL   = (588585, (6.569339323343318, -10.294673477407416), (-21.03066067665669, -10.294673477407416))
CHECK_WALL = (588586, (6.4026726566766525, 18.396993189259252), (6.4026726566766525, -10.12800681074075))

# Roof footprints: edge i runs pts[i] -> pts[i+1]. eave=True means that edge
# slopes (an eave); False means gable/rake or an edge that dies into a wall.
# 'base' = height of the roof underside at the footprint line, above 'level'.
# Footprints already include overhangs: 12" at eaves, 8" at rakes.
# These match the roofs as you reshaped them on Nov 30: the main roof stops at
# the house wall (x = -21.2) and the garage roof runs all the way to it.
ROOFS = [
  dict(name='Main roof', level='roof', base=0.0, slope=6/12.0,
       pts=[(-22.04,-11.46),(7.23,-11.46),(7.23,19.40),(-22.04,19.40)],
       eave=[True, False, True, False]),
  dict(name='Garage roof', level='first', base=7.0, slope=12/12.0,
       pts=[(-41.98,-8.10),(-21.37,-8.10),(-21.37,15.72),(-41.98,15.72)],
       eave=[True, False, True, False]),
  # Autumn & Daphne's wing: front-to-back ridge. Its front is trimmed along
  # the valleys so it meets the garage roof cleanly (no Join Roof needed).
  dict(name="Autumn wing roof", level='first', base=7.0, slope=12/12.0,
       pts=[(-38.07,31.39),(-38.07,15.72),(-29.05,6.70),(-21.19,14.55),(-21.19,18.40),(-20.03,18.40),(-20.03,31.39)],
       eave=[True, False, False, False, False, True, False],
       fallback=dict(pts=[(-38.07,14.72),(-20.03,14.72),(-20.03,31.39),(-38.07,31.39)], eave=[False,True,False,True])),
]
# Points used to find each existing roof when the roofs step is switched off
ROOF_PROBE = {'Main roof': (-5.0, 4.0), 'Garage roof': (-33.0, 2.5), 'Autumn wing roof': (-29.0, 25.0)}
PORCH_ROOF = dict(name='Front porch roof', level='first', base=8.17, slope=4/12.0,
       pts=[(-21.37,-17.46),(7.23,-17.46),(7.23,-10.46),(-21.37,-10.46)],
       eave=[True, False, False, False])
PORCH_FLOOR = [(-21.03,-16.46),(6.57,-16.46),(6.57,-10.46),(-21.03,-10.46)]

# Walls whose tops get attached to a roof (Revit element IDs)
ATTACH = {
  'Main roof':        [588585, 588586, 588835, 590692],
  'Garage roof':      [588584, 589331, 588583, 593323, 599459, 599152, 599203, 604588, 593777, 603257, 593555],
  'Autumn wing roof': [589223, 589149, 589013],
}
# One-story exterior walls that are modeled 18.5' tall: reset to plate height first
ONE_STORY = {588584: 8.0, 589331: 8.0, 588583: 8.0, 589223: 8.0, 589149: 8.0, 589013: 8.0}

# The wall between the garage wing and the main house (x = -21.2).
# 'keep' is extended front to back and raised from Level 1 to the main roof;
# it keeps its two doors. The 'merge' pieces on the same line are deleted.
# Because the upstairs hallway passes through this line, the wall is set to
# not bound rooms, and room separation lines along both faces keep every
# room exactly as it is (with a gap where the hallway passes through).
JUNCTION = dict(
  keep=590692,
  merge=[589943, 603080, 594559, 614336],
  garage_roof_walls=[604588, 593777, 603257, 593555],   # 2F walls now under the garage roof
  heights={592804: 8.0, 592153: 8.0},                    # walls poking a little too high
  house_point=(-5.0, 4.0),                               # any point inside the main house
  hall=(603257, 592804),                                 # hallway passes between these 2F walls
  closet=(604588, 603257), laundry=(592804, 593555),     # 2F rooms on the garage side
  garage_front=589331,
)

CHIMNEY = dict(x0=6.57, x1=9.07, y0=-5.40, y1=-0.40, top=28.5)

# Attics: a floor plus a Room so they show up as assets in the app.
ATTICS = [
  dict(name='Main Attic', number='A1', level='roof', new_level=None, room_at=(-5.0, 4.0),
       pts=[(-21.2,-10.29),(6.4,-10.29),(6.4,18.23),(-21.2,18.23)]),
  dict(name='Autumn Attic', number='A2', level='Autumn Attic', new_level='second', room_at=(-30.0, 25.0),
       pts=[(-36.91,14.56),(-21.2,14.56),(-21.2,30.56),(-36.91,30.56)]),
]

# Second-floor ceilings. Any existing ceilings on Second Floor (your flat GWB
# ceiling) are replaced with these, using the same ceiling type.
# The garage wing (Zoe's room, plus the closet, hallway end and laundry over
# the garage) follows the 12/12 garage roof: sloped from the knee walls up to
# a flat section at 8'-0". Autumn's room gets nothing here (its ceiling is on First Floor).
# offset = height above Second Floor; for sloped pieces, the height at the arrow's tail.
REPLACE_EXISTING_2F_CEILINGS = True
CEILINGS = [
  dict(name='2F ceiling - main', offset=8.0,
       pts=[(-21.2,-10.29),(6.4,-10.29),(6.4,18.23),(-21.2,18.23)]),
  dict(name="Garage wing ceiling - flat", offset=8.0,
       pts=[(-40.97,1.90),(-21.37,1.90),(-21.37,5.72),(-40.97,5.72)]),
  dict(name="Garage wing ceiling - front slope", offset=2.64, slope=12/12.0, arrow=((-31.0,-3.46),(-31.0,1.90)),
       pts=[(-40.97,-3.46),(-21.37,-3.46),(-21.37,1.90),(-40.97,1.90)]),
  dict(name="Garage wing ceiling - back slope", offset=5.08, slope=12/12.0, arrow=((-31.0,8.64),(-31.0,5.72)),
       pts=[(-40.97,5.72),(-21.37,5.72),(-21.37,8.64),(-40.97,8.64)]),
]

# Windows: (label, host wall id, x, y, level, sill, width, height). Positions
# are estimated from your photos - nudge them in Revit as needed.
WINDOWS = [
  ('Front 2F - Little W',   588585, -15.0, -10.29, 'second', 2.5, 3.0, 4.5),
  ('Front 2F - Little E',   588585,  -8.0, -10.29, 'second', 2.5, 3.0, 4.5),
  ('Front 2F - Lexi',       588585,   0.8, -10.29, 'second', 2.5, 3.0, 4.5),
  ('Front 1F - Living W',   588585,  -7.0, -10.29, 'first',  2.0, 3.0, 5.0),
  ('Front 1F - Living E',   588585,   0.5, -10.29, 'first',  2.0, 3.0, 5.0),
  ('Right 1F - Front',      588586,   6.4,  -7.5,  'first',  2.5, 2.5, 5.0),
  ('Right 1F - Rear',       588586,   6.4,   2.5,  'first',  2.5, 2.5, 5.0),
  ('Back 2F - Master',      588835,  -2.5,  18.23, 'second', 2.5, 5.0, 4.5),
  ('Back 2F - Master Bath', 588835, -18.5,  18.23, 'second', 3.5, 2.5, 3.5),
  ('Back 1F - Dining A',    588835,   4.0,  18.23, 'first',  1.5, 3.0, 6.0),
  ('Back 1F - Dining B',    588835,   0.5,  18.23, 'first',  1.5, 3.0, 6.0),
  ('Back 1F - Kitchen',     588835, -15.0,  18.23, 'first',  3.5, 3.0, 3.5),
  ('Garage gable - Zoe',    588584, -41.14,  2.5,  'second', 2.5, 2.5, 4.5),
  ('Autumn back L',         589149, -30.6,  30.56, 'first',  2.5, 3.0, 5.0),
  ('Autumn back R',         589149, -27.5,  30.56, 'first',  2.5, 3.0, 5.0),
  ('Autumn left',           589223, -36.91, 26.5,  'first',  2.5, 3.0, 5.0),
]
GARAGE_DOORS = [('Garage door L', 589331, -36.2, -6.94, 9.0, 7.0),
                ('Garage door R', 589331, -26.2, -6.94, 9.0, 7.0)]

# Fence (from your model lines). Gates are separate walls so each can become
# its own asset in the app.
FENCE_HEIGHT = 6.0
FENCE = [((-41.306,14.722),(-52.30,14.722)), ((-62.30,14.722),(-74.224,14.722)),
         ((-74.224,14.722),(-74.224,59.63)), ((-74.224,59.63),(0.758,72.88)),
         ((12.758,72.88),(34.989,75.967)),   ((34.989,75.967),(26.569,16.055)),
         ((26.569,16.055),(15.30,16.055)),   ((11.30,16.055),(6.569,16.055))]
GATES = [('Double gate (10ft)', (-52.30,14.722), (-62.30,14.722)),
         ('Single gate (4ft)',  (15.30,16.055),  (11.30,16.055))]

# Driveway outline (lines and 3-point arcs, in order)
DRIVEWAY = [('line', (-21.769,-7.103), (-40.139,-7.103)),
            ('line', (-40.139,-7.103), (-39.123,-47.09)),
            ('arc',  (-39.123,-47.09), (-39.427,-51.706), (-40.564,-56.19)),
            ('arc',  (-40.564,-56.19), (-30.62,-55.106),  (-20.64,-54.447)),
            ('arc',  (-20.64,-54.447), (-22.294,-48.368), (-22.38,-42.069)),
            ('line', (-22.38,-42.069), (-21.769,-7.103))]

# Shed: 12x12 outside faces, raised 6", 7'-6" walls, 5/12 front-gable roof
SHED = dict(x0=0.758, y0=60.88, x1=12.758, y1=72.88, floor=0.5, wall_h=7.5,
            pitch=5/12.0, eave=0.67, rake=0.67, door_w=5.0, door_h=6.67)
# --------------------------------------------------------------------------- #

def EID(i): return ElementId(System.Int64(int(i)))
def nm(e):
    for f in (lambda: e.Name, lambda: Element.Name.GetValue(e),
              lambda: e.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString(),
              lambda: e.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_NAME).AsString()):
        try:
            v = f()
            if v: return v
        except Exception: pass
    return ''
def get(i):
    try: return doc.GetElement(EID(i))
    except Exception: return None

# --- levels
LV = {}
for l in FilteredElementCollector(doc).OfClass(Level):
    for k, n in LEVEL_NAMES.items():
        if l.Name == n: LV[k] = l
missing = [n for k, n in LEVEL_NAMES.items() if k not in LV]
if missing: say('Missing levels: %s (rename yours or edit LEVEL_NAMES)' % ', '.join(missing))

# --- IFC -> Revit transform: rotation from the front wall, offset from the
# front and right walls' lines (not their end points, which sit at wall joins)
XF = dict(c=1.0, s=0.0, tx=0.0, ty=0.0)
def P(x, y, z=0.0):
    return XYZ(XF['c']*x - XF['s']*y + XF['tx'], XF['s']*x + XF['c']*y + XF['ty'], z)
def setup_transform():
    w1, w2 = get(REF_WALL[0]), get(CHECK_WALL[0])
    if not (w1 and w2 and hasattr(w1.Location, 'Curve') and hasattr(w2.Location, 'Curve')):
        say('Reference walls not found; assuming IFC = Revit coordinates.'); return
    def rl(w):
        c = w.Location.Curve; a, b = c.GetEndPoint(0), c.GetEndPoint(1)
        L = math.hypot(b.X-a.X, b.Y-a.Y); return (a.X, a.Y), ((b.X-a.X)/L, (b.Y-a.Y)/L)
    (q1, d1), (q2, d2) = rl(w1), rl(w2)
    i1a, i1b = REF_WALL[1], REF_WALL[2]
    ang = math.atan2(d1[1], d1[0]) - math.atan2(i1b[1]-i1a[1], i1b[0]-i1a[0])
    ang = (ang + math.pi/2) % math.pi - math.pi/2          # walls have no direction
    c, s_ = math.cos(ang), math.sin(ang); XF.update(c=c, s=s_, tx=0.0, ty=0.0)
    rot = lambda p: (c*p[0] - s_*p[1], s_*p[0] + c*p[1])
    n1, n2 = (-d1[1], d1[0]), (-d2[1], d2[0])
    p1, p2 = rot(i1a), rot(CHECK_WALL[1])
    r1 = n1[0]*(q1[0]-p1[0]) + n1[1]*(q1[1]-p1[1]); r2 = n2[0]*(q2[0]-p2[0]) + n2[1]*(q2[1]-p2[1])
    det = n1[0]*n2[1] - n1[1]*n2[0]
    if abs(det) < 1e-6: say('Reference walls are parallel; assuming no offset.'); return
    XF.update(tx=(r1*n2[1] - r2*n1[1])/det, ty=(n1[0]*r2 - n2[0]*r1)/det)
    err = 0.0
    for (q, d), pts in (((q1, d1), (REF_WALL[1], REF_WALL[2])), ((q2, d2), (CHECK_WALL[1], CHECK_WALL[2]))):
        for pt in pts:
            v = P(pt[0], pt[1]); err = max(err, abs(-d[1]*(v.X-q[0]) + d[0]*(v.Y-q[1])))
    say('Alignment: rotation %.2f deg, offset (%.3f, %.3f) ft, error %.3f ft%s' % (math.degrees(ang), XF['tx'], XF['ty'], err,
        '' if err < 0.1 else '  <-- LARGE: positions may be off, check the model'))

def tag(el, label):
    try:
        p = el.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p and not p.IsReadOnly: p.Set('%s: %s' % (TAG, label))
    except Exception: pass

def step(name, fn):
    TransactionManager.Instance.ForceCloseTransaction()
    t = Transaction(doc, 'EBTwin - ' + name); t.Start()
    try:
        fn()
        st = t.Commit()
        if st != TransactionStatus.Committed: say('%s: Revit rolled this step back (%s)' % (name, st))
    except Exception as e:
        try:
            if t.GetStatus() == TransactionStatus.Started: t.RollBack()
        except Exception: pass
        say('%s: FAILED - %s' % (name, e))

def poly_lines(pts, z):
    n = len(pts); return [Line.CreateBound(P(pts[i][0], pts[i][1], z), P(pts[(i+1)%n][0], pts[(i+1)%n][1], z)) for i in range(n)]
def curve_loop(curves):
    cl = CurveLoop()
    for c in curves: cl.Append(c)
    return cl

# --- types
def by_name(cls, name):
    for t in FilteredElementCollector(doc).OfClass(cls):
        if nm(t) == name: return t
    return None
def dup_type(base, name, cls):
    t = by_name(cls, name) if base else None
    if t: return t
    try: return doc.GetElement(base.Duplicate(name).Id)
    except Exception: return base

def roof_type():
    types = list(FilteredElementCollector(doc).OfClass(RoofType))
    for t in types:
        n = nm(t).lower()
        if 'asphalt' in n or 'shingle' in n: return t
    if OLD_ROOF_TYPE and doc.GetElement(OLD_ROOF_TYPE): return doc.GetElement(OLD_ROOF_TYPE)
    return types[0] if types else None
def floor_type(name):
    base = None
    for t in FilteredElementCollector(doc).OfClass(FloorType):
        if not t.IsFoundationSlab: base = t; break
    return dup_type(base, name, FloorType)
def wall_type(name):
    ref = get(REF_WALL[0])
    base = doc.GetElement(ref.GetTypeId()) if ref else next(iter(FilteredElementCollector(doc).OfClass(WallType)))
    return dup_type(base, name, WallType)

# --- cleanup of previous runs
def step_of(label):
    l = label.lower()
    if l.startswith('junction'): return 'junction'
    if l.startswith('shed'): return 'shed'
    if l.startswith('front porch'): return 'porch'
    if 'attic' in l: return 'attics'
    if 'ceiling' in l: return 'ceilings'
    if l.startswith('fence') or 'gate (' in l: return 'fence'
    if l.startswith('driveway'): return 'driveway'
    if l.startswith('chimney'): return 'chimney'
    if l.endswith('roof'): return 'roofs'
    return 'windows'
def cleanup():
    ids = []
    for el in list(FilteredElementCollector(doc).WhereElementIsNotElementType()):
        try:
            p = el.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            v = p.AsString() if p else None
            if v and v.startswith(TAG + ':') and BUILD.get(step_of(v.split(':', 1)[1].strip())): ids.append(el.Id)
        except Exception: pass
    if BUILD.get('roofs'): ids += [EID(i) for i in DELETE_ELEMENT_IDS if get(i)]
    n = 0
    for i in ids:
        try:
            if doc.GetElement(i): doc.Delete(i); n += 1
        except Exception: pass
    say('Cleanup: removed %d elements from earlier runs' % n)

# --- roofs
def plane_D(rd):
    """Max over the footprint of the distance to the nearest eave edge (ridge rise / slope)."""
    pts = rd['pts']; n = len(pts)
    A = sum(pts[i][0]*pts[(i+1)%n][1] - pts[(i+1)%n][0]*pts[i][1] for i in range(n))
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    def inside(x, y):
        c = False; j = n-1
        for i in range(n):
            xi, yi = pts[i]; xj, yj = pts[j]
            if ((yi > y) != (yj > y)) and (x < (xj-xi)*(y-yi)/(yj-yi) + xi): c = not c
            j = i
        return c
    best = 0.0
    for a in range(61):
        for b in range(61):
            x = min(xs) + (max(xs)-min(xs))*a/60.0; y = min(ys) + (max(ys)-min(ys))*b/60.0
            if not inside(x, y): continue
            d = 1e9
            for i in range(n):
                if not rd['eave'][i]: continue
                (x1, y1), (x2, y2) = pts[i], pts[(i+1)%n]; L = math.hypot(x2-x1, y2-y1)
                nx, ny = ((-(y2-y1)/L, (x2-x1)/L) if A > 0 else ((y2-y1)/L, -(x2-x1)/L))
                d = min(d, (x-x1)*nx + (y-y1)*ny)
            best = max(best, d)
    return best

def set_slopes(roof, rd, value_fn):
    pts = rd['pts']; n = len(pts); z = LV[rd['level']].ProjectElevation
    mids = []
    for i in range(n):
        a, b = P(pts[i][0], pts[i][1], z), P(pts[(i+1)%n][0], pts[(i+1)%n][1], z)
        mids.append(XYZ((a.X+b.X)/2, (a.Y+b.Y)/2, z))
    for arr in roof.GetProfiles():
        for mc in arr:
            m = mc.GeometryCurve.Evaluate(0.5, True)
            i = min(range(n), key=lambda k: (mids[k].X-m.X)**2 + (mids[k].Y-m.Y)**2)
            roof.set_DefinesSlope(mc, bool(rd['eave'][i]))
            if rd['eave'][i]: roof.set_SlopeAngle(mc, value_fn(rd['slope']))

def build_roof(rd, rtype):
    lvl = LV[rd['level']]; z = lvl.ProjectElevation
    last = None
    variants = [rd, rd.get('fallback')]
    if rd['name'] in FORCE_FALLBACK and rd.get('fallback'): variants = [rd['fallback']]
    for variant in variants:
        if not variant: continue
        v = dict(rd); v.update(variant); roof = None
        try:
            ca = CurveArray()
            for c in poly_lines(v['pts'], z): ca.Append(c)
            res = doc.Create.NewFootPrintRoof(ca, lvl, rtype, ModelCurveArray())
            roof = res[0] if isinstance(res, tuple) else res
            roof.get_Parameter(BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM).Set(v['base'])
            set_slopes(roof, v, lambda s: s)
            doc.Regenerate()
            # Verify the slope was read as rise/run (not as an angle)
            D = plane_D(v); thk = 1.0
            try: thk = rtype.get_Parameter(BuiltInParameter.ROOF_ATTR_DEFAULT_THICKNESS_PARAM).AsDouble()
            except Exception: pass
            top = roof.get_BoundingBox(None).Max.Z - z - v['base']
            exp_ratio = v['slope']*D + thk/math.cos(math.atan(v['slope']))
            exp_angle = math.tan(v['slope'])*D + thk/math.cos(v['slope'])
            if abs(top - exp_angle) + 0.3 < abs(top - exp_ratio):
                set_slopes(roof, v, lambda s: math.atan(s)); doc.Regenerate()
                top = roof.get_BoundingBox(None).Max.Z - z - v['base']
            tag(roof, rd['name'])
            say('%s: built%s, peak about %.1f ft above %s' % (rd['name'], ' (simplified shape)' if variant is not rd else '',
                v['base'] + top, LEVEL_NAMES.get(rd['level'], rd['level'])))
            return roof
        except Exception as e:
            last = e
            try:
                if roof is not None: doc.Delete(roof.Id)
            except Exception: pass
            say('%s: %s shape failed (%s)' % (rd['name'], 'main' if variant is rd else 'fallback', e))
    return None

ROOF_EL = {}
def find_roof(name):
    if name in ROOF_EL: return doc.GetElement(ROOF_EL[name])
    roofs = list(FilteredElementCollector(doc).OfClass(FootPrintRoof))
    for r in roofs:
        p = r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p and p.AsString() == '%s: %s' % (TAG, name): ROOF_EL[name] = r.Id; return r
    probe = ROOF_PROBE.get(name)
    if probe:
        q = P(*probe); hits = []
        for r in roofs:
            bb = r.get_BoundingBox(None)
            if bb and bb.Min.X <= q.X <= bb.Max.X and bb.Min.Y <= q.Y <= bb.Max.Y:
                hits.append(((bb.Max.X-bb.Min.X)*(bb.Max.Y-bb.Min.Y), r))
        if hits:
            r = min(hits, key=lambda h: h[0])[1]; ROOF_EL[name] = r.Id; return r
    return None

def do_roofs():
    rt = roof_type()
    if not rt: say('No roof type found.'); return
    say('Roof type: %s' % nm(rt))
    for rd in ROOFS:
        def f(rd=rd):
            r = build_roof(rd, rt)
            if r: ROOF_EL[rd['name']] = r.Id
        step(rd['name'], f)

def do_attach():
    def f():
        # one-story walls back to plate height (no top constraint)
        for wid, h in ONE_STORY.items():
            w = get(wid)
            if not w: continue
            try:
                w.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(ElementId.InvalidElementId)
                w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(h)
            except Exception as e: say('Wall %s height: %s' % (wid, e))
        doc.Regenerate()
        manual = []
        for rname, wids in ATTACH.items():
            roof = find_roof(rname)
            if not roof: say('Attach: could not find the %s' % rname); continue
            rid = roof.Id
            for wid in wids:
                w = get(wid)
                if not w: continue
                try: w.AddAttachment(rid, AttachmentLocation.Top)
                except Exception as e: manual.append('%s->%s' % (wid, rname))
        if manual:
            say('Could not attach automatically (Revit: select wall > Attach Top/Base > pick roof): ' + ', '.join(manual))
        else:
            say('Walls attached to roofs: %d' % sum(len(v) for v in ATTACH.values()))
    step('Attach walls', f)

def set_height(w, h):
    w.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(ElementId.InvalidElementId)
    w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(h)
    p = w.get_Parameter(BuiltInParameter.WALL_TOP_OFFSET)
    if p and not p.IsReadOnly: p.Set(0.0)

def do_junction():
    def f():
        J = JUNCTION; keep = get(J['keep'])
        if not keep: say('Junction: wall %s not found' % J['keep']); return
        c = keep.Location.Curve; a = c.GetEndPoint(0); b = c.GetEndPoint(1)
        L = math.hypot(b.X-a.X, b.Y-a.Y); d = ((b.X-a.X)/L, (b.Y-a.Y)/L)
        n = (-d[1], d[0])
        along = lambda p: (p.X-a.X)*d[0] + (p.Y-a.Y)*d[1]
        def ends(w): cc = w.Location.Curve; return cc.GetEndPoint(0), cc.GetEndPoint(1)
        # 1. full extent of every piece on this line, then delete the extra pieces
        ss = [0.0, L]; gone = []
        for wid in J['merge']:
            w = get(wid)
            if w:
                ss += [along(p) for p in ends(w)]; gone.append(str(wid)); doc.Delete(w.Id)
        s0, s1 = min(ss), max(ss)
        at = lambda s, off=0.0, z=None: XYZ(a.X + d[0]*s + n[0]*off, a.Y + d[1]*s + n[1]*off, a.Z if z is None else z)
        doc.Regenerate()
        # 2. extend and raise the kept wall, attach it to the main roof.
        #    Its doors are put back exactly where they were afterwards.
        hosted = []
        for fi in list(FilteredElementCollector(doc).OfClass(FamilyInstance)):
            try:
                if fi.Host and fi.Host.Id == keep.Id and hasattr(fi.Location, 'Point'): hosted.append((fi, fi.Location.Point))
            except Exception: pass
        keep.Location.Curve = Line.CreateBound(at(s0), at(s1))
        set_height(keep, 30.0)
        keep.get_Parameter(BuiltInParameter.WALL_ATTR_ROOM_BOUNDING).Set(0)
        doc.Regenerate()
        for fi, pt in hosted:
            if fi.Location.Point.DistanceTo(pt) > 0.01: fi.Location.Point = pt
        if hosted: doc.Regenerate(); say('Junction: kept %d door(s) on wall %s in place' % (len(hosted), J['keep']))
        main, garage = find_roof('Main roof'), find_roof('Garage roof')
        msg = []
        if main:
            try: keep.AddAttachment(main.Id, AttachmentLocation.Top); msg.append('top attached to the main roof')
            except Exception as e: msg.append('attach its top to the main roof by hand (%s)' % e)
        else: msg.append('main roof not found; attach its top by hand')
        say('Junction: wall %s now runs Level 1 to the roof; replaced %s; %s' % (J['keep'], ', '.join(gone) or 'nothing (already merged)', '; '.join(msg)))
        # 3. second-floor walls that are now under the garage roof
        manual = []
        for wid in J['garage_roof_walls']:
            w = get(wid)
            if not w: continue
            set_height(w, 8.0)
            if garage:
                try: w.AddAttachment(garage.Id, AttachmentLocation.Top)
                except Exception: manual.append(str(wid))
        for wid, h in J['heights'].items():
            w = get(wid)
            if w: set_height(w, h)
        if manual: say('Junction: attach these to the garage roof by hand: ' + ', '.join(manual))
        else: say('Junction: closet, hallway and laundry walls now stop at the garage roof')
        # 4. room separation lines on both faces (the wall no longer bounds rooms)
        def s_of(wid):
            w = get(wid)
            if not w: return None
            p0, p1 = ends(w); e = (p1.X-p0.X, p1.Y-p0.Y)
            den = d[0]*e[1] - d[1]*e[0]
            if abs(den) < 1e-9: return None
            return ((p0.X-a.X)*e[1] - (p0.Y-a.Y)*e[0]) / den
        hq = P(*J['house_point']); side = 1.0 if ((hq.X-a.X)*n[0] + (hq.Y-a.Y)*n[1]) > 0 else -1.0
        t = keep.Width/2.0
        # remove earlier separation lines along this wall
        for ce in list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_RoomSeparationLines).WhereElementIsNotElementType()):
            try:
                g = ce.GeometryCurve; p0, p1 = g.GetEndPoint(0), g.GetEndPoint(1)
                off = [abs((p.X-a.X)*n[0] + (p.Y-a.Y)*n[1]) for p in (p0, p1)]
                if max(off) < t + 0.05 and s0 - 0.5 <= along(p0) <= s1 + 0.5 and s0 - 0.5 <= along(p1) <= s1 + 0.5: doc.Delete(ce.Id)
            except Exception: pass
        def lines(lvl, segs):
            z = lvl.ProjectElevation; view = plan_view(lvl)
            sp = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0, 0, z)))
            ca = CurveArray(); k = 0
            for (face, sa, sb) in segs:
                if sa is None or sb is None or abs(sb - sa) < 0.1: continue
                ca.Append(Line.CreateBound(at(sa, face*side*t, z), at(sb, face*side*t, z))); k += 1
            if k:
                for ce in doc.Create.NewRoomBoundaryLines(sp, ca, view): tag(ce, 'Junction separation line')
            return k
        h0, h1 = sorted([s_of(J['hall'][0]), s_of(J['hall'][1])])
        n1 = lines(LV['first'], [(+1, s0, s1), (-1, s_of(J['garage_front']), s1)])
        n2 = lines(LV['second'], [(+1, s0, h0), (+1, h1, s1),
                                  (-1, s_of(J['closet'][0]), s_of(J['closet'][1])),
                                  (-1, s_of(J['laundry'][0]), s_of(J['laundry'][1]))])
        # 5. a real opening where the upstairs hallway passes through the wall
        for op in list(FilteredElementCollector(doc).OfClass(Opening)):
            try:
                if op.Host and op.Host.Id == keep.Id: doc.Delete(op.Id)
            except Exception: pass
        z2 = LV['second'].ProjectElevation
        op = doc.Create.NewOpening(keep, at(h0, 0, z2), at(h1, 0, z2 + 8.0)); tag(op, 'Junction hallway opening')
        say('Junction: %d room separation lines on Level 1, %d on Level 2, hallway opening %.1f ft wide' % (n1, n2, h1 - h0))
    step('Junction wall', f)

def do_porch():
    def f():
        rt = roof_type()
        r = build_roof(PORCH_ROOF, rt)
        lvl = LV['first']
        fl = Floor.Create(doc, List[CurveLoop]([curve_loop(poly_lines(PORCH_FLOOR, lvl.ProjectElevation))]),
                          floor_type('Porch slab (EBTwin)').Id, lvl.Id)
        tag(fl, 'Front porch floor'); say('Front porch floor: built')
    step('Porch', f)

def do_chimney():
    def f():
        lvl = LV['first']; z = lvl.ProjectElevation; c = CHIMNEY
        pts = [(c['x0'],c['y0']),(c['x1'],c['y0']),(c['x1'],c['y1']),(c['x0'],c['y1'])]
        solid = GeometryCreationUtilities.CreateExtrusionGeometry(List[CurveLoop]([curve_loop(poly_lines(pts, z))]), XYZ.BasisZ, c['top'])
        ds = DirectShape.CreateElement(doc, ElementId(BuiltInCategory.OST_GenericModel))
        ds.SetShape(List[GeometryObject]([solid]))
        try: ds.Name = 'Chimney'
        except Exception: pass
        tag(ds, 'Chimney'); say('Chimney: built (generic model)')
    step('Chimney', f)

def plan_view(lvl):
    for v in FilteredElementCollector(doc).OfClass(ViewPlan):
        if not v.IsTemplate and v.GenLevel and v.GenLevel.Id == lvl.Id and v.ViewType == ViewType.FloorPlan: return v
    vft = [t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType) if t.ViewFamily == ViewFamily.FloorPlan][0]
    v = ViewPlan.Create(doc, vft.Id, lvl.Id)
    try: v.Name = lvl.Name
    except Exception: pass
    return v

def do_attics():
    def f():
        for a in ATTICS:
            lvl = LV.get(a['level'])
            if lvl is None:
                lvl = by_name(Level, a['level'])
                if lvl is None and a['new_level']:
                    lvl = Level.Create(doc, LV[a['new_level']].Elevation); lvl.Name = a['level']
                    say('Level "%s" created at the same height as %s' % (a['level'], LEVEL_NAMES[a['new_level']]))
                LV[a['level']] = lvl
            z = lvl.ProjectElevation
            fl = Floor.Create(doc, List[CurveLoop]([curve_loop(poly_lines(a['pts'], z))]), floor_type('Attic floor (EBTwin)').Id, lvl.Id)
            tag(fl, a['name'] + ' floor')
            view = plan_view(lvl); doc.Regenerate()
            sp = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0, 0, z)))
            ca = CurveArray()
            for c in poly_lines(a['pts'], z): ca.Append(c)
            for ce in doc.Create.NewRoomBoundaryLines(sp, ca, view): tag(ce, a['name'] + ' boundary')
            doc.Regenerate()
            q = P(a['room_at'][0], a['room_at'][1], z)
            room = doc.Create.NewRoom(lvl, UV(q.X, q.Y))
            room.Name = a['name']; room.Number = a['number']; tag(room, a['name'])
            say('%s: floor + room on level "%s"' % (a['name'], lvl.Name))
    step('Attics', f)

def ceiling_type():
    if OLD_CEILING_TYPE and doc.GetElement(OLD_CEILING_TYPE): return doc.GetElement(OLD_CEILING_TYPE)
    types = list(FilteredElementCollector(doc).OfClass(CeilingType))
    for t in types:
        if 'gwb' in nm(t).lower() or 'gypsum' in nm(t).lower(): return t
    return types[0] if types else None

def do_ceilings():
    def f():
        lvl = LV['second']; z = lvl.ProjectElevation
        if REPLACE_EXISTING_2F_CEILINGS:
            gone = []
            z0 = LV['first'].ProjectElevation
            for c in list(FilteredElementCollector(doc).OfClass(Ceiling)):
                bb = c.get_BoundingBox(None)
                high = bb is not None and 15.0 < bb.Min.Z - z0 < 19.0      # a ceiling up at ~17'
                if c.LevelId == lvl.Id or high: gone.append(c.Id)
            for cid in gone: doc.Delete(cid)
            gone = [str(i.Value) for i in gone]
            if gone: say('Replaced existing Second Floor ceiling(s): ' + ', '.join(gone))
        ct = ceiling_type()
        if not ct: say('Ceilings: no ceiling type found'); return
        for cd in CEILINGS:
            loops = List[CurveLoop]([curve_loop(poly_lines(cd['pts'], z))])
            if 'slope' not in cd:
                c = Ceiling.Create(doc, loops, ct.Id, lvl.Id)
                c.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM).Set(cd['offset'])
                tag(c, cd['name']); continue
            (ax0, ay0), (ax1, ay1) = cd['arrow']
            arrow = Line.CreateBound(P(ax0, ay0, z), P(ax1, ay1, z))
            run = math.hypot(ax1-ax0, ay1-ay0)
            want_high = cd['offset'] + cd['slope']*run
            best = None
            for val in (cd['slope'], math.atan(cd['slope'])):      # rise/run first, then angle
                c = Ceiling.Create(doc, loops, ct.Id, lvl.Id, arrow, val)
                c.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM).Set(cd['offset'])
                doc.Regenerate()
                bb = c.get_BoundingBox(None)
                err = abs((bb.Max.Z - z) - want_high) if bb else 99
                if best is None or err < best[0]:
                    if best: doc.Delete(best[1].Id)
                    best = (err, c)
                else:
                    doc.Delete(c.Id)
                if err < 0.5: break
            tag(best[1], cd['name'])
            if best[0] > 0.75: say('%s: built, but its slope looks off by %.1f ft - check it' % (cd['name'], best[0]))
        say("Ceilings: main second floor flat at 8'-0\"; Zoe's room sloped with the roof, flat at 8'-0\" in the middle")
    step('Ceilings', f)

def symbols(cat):
    return list(FilteredElementCollector(doc).OfCategory(cat).OfClass(FamilySymbol))
def sized(sym, w, h, tag_name):
    name = '%d" x %d" (EBTwin)' % (round(w*12), round(h*12))
    for s in FilteredElementCollector(doc).OfClass(FamilySymbol):
        if s.FamilyName == sym.FamilyName and nm(s) == name: return s
    try:
        s = doc.GetElement(sym.Duplicate(name).Id)
        for pn, val in (('Width', w), ('Height', h)):
            p = s.LookupParameter(pn)
            if p and not p.IsReadOnly: p.Set(val)
        return s
    except Exception: return sym
def place(sym, wall_id, x, y, lvl, sill, label):
    w = get(wall_id)
    if not w: say('%s: host wall %s missing' % (label, wall_id)); return
    if not sym.IsActive: sym.Activate(); doc.Regenerate()
    inst = doc.Create.NewFamilyInstance(P(x, y, lvl.ProjectElevation + sill), sym, w, lvl, StructuralType.NonStructural)
    p = inst.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
    if p and not p.IsReadOnly: p.Set(sill)
    tag(inst, label); return inst

def pick(syms, words):
    for wd in words:
        for s in syms:
            if wd in (s.FamilyName + ' ' + nm(s)).lower(): return s
    return None

def do_windows():
    def f():
        wins = symbols(BuiltInCategory.OST_Windows)
        if not wins:
            say('Windows: no window family loaded. Insert > Load Autodesk Family > Windows (e.g. Double Hung), then re-run.')
        else:
            base = pick(wins, ['double hung', 'double-hung', 'casement', 'fixed']) or wins[0]
            ok = 0
            for (label, wid, x, y, lv, sill, w, h) in WINDOWS:
                try:
                    if place(sized(base, w, h, label), wid, x, y, LV[lv], sill, label): ok += 1
                except Exception as e: say('%s: %s' % (label, e))
            say('Windows: placed %d of %d using "%s"' % (ok, len(WINDOWS), base.FamilyName))
        doors = symbols(BuiltInCategory.OST_Doors)
        gd = pick(doors, ['garage', 'overhead', 'sectional'])
        if not gd:
            say('Garage doors: no garage/overhead door family loaded (Load Autodesk Family > Doors > Residential), then re-run.')
        else:
            for (label, wid, x, y, w, h) in GARAGE_DOORS:
                try: place(sized(gd, w, h, label), wid, x, y, LV['first'], 0.0, label)
                except Exception as e: say('%s: %s' % (label, e))
            say('Garage doors: placed using "%s"' % gd.FamilyName)
    step('Windows and doors', f)

def make_wall(a, b, wt, lvl, h, base_off, label, no_join=True):
    line = Line.CreateBound(P(a[0], a[1], lvl.ProjectElevation), P(b[0], b[1], lvl.ProjectElevation))
    w = Wall.Create(doc, line, wt.Id, lvl.Id, h, base_off, False, False)
    if no_join:
        try: WallUtils.DisallowWallJoinAtEnd(w, 0); WallUtils.DisallowWallJoinAtEnd(w, 1)
        except Exception: pass
    if no_join:
        try: w.get_Parameter(BuiltInParameter.WALL_ATTR_ROOM_BOUNDING).Set(0)
        except Exception: pass
    tag(w, label); return w

def do_fence():
    def f():
        lvl = LV['first']; ft = wall_type('Fence - Wood Privacy 6ft'); gt = wall_type('Fence Gate')
        for i, (a, b) in enumerate(FENCE): make_wall(a, b, ft, lvl, FENCE_HEIGHT, 0.0, 'Fence %d' % (i+1))
        for (label, a, b) in GATES: make_wall(a, b, gt, lvl, FENCE_HEIGHT, 0.0, label)
        say('Fence: %d runs + %d gates' % (len(FENCE), len(GATES)))
    step('Fence', f)

def do_driveway():
    def f():
        lvl = LV['first']; z = lvl.ProjectElevation; cs = []
        for seg in DRIVEWAY:
            if seg[0] == 'line': cs.append(Line.CreateBound(P(seg[1][0], seg[1][1], z), P(seg[2][0], seg[2][1], z)))
            else: cs.append(Arc.Create(P(seg[1][0], seg[1][1], z), P(seg[3][0], seg[3][1], z), P(seg[2][0], seg[2][1], z)))
        fl = Floor.Create(doc, List[CurveLoop]([curve_loop(cs)]), floor_type('Driveway - Concrete (EBTwin)').Id, lvl.Id)
        tag(fl, 'Driveway'); say('Driveway: built')
    step('Driveway', f)

def do_shed():
    def f():
        s = SHED; lvl = LV['first']; z = lvl.ProjectElevation; t = 1/6.0   # half of a 4" wall
        x0, y0, x1, y1 = s['x0']+t, s['y0']+t, s['x1']-t, s['y1']-t
        wt = wall_type('Shed Wall (EBTwin)')
        walls = {}
        for key, a, b in [('S',(x0,y0),(x1,y0)), ('E',(x1,y0),(x1,y1)), ('N',(x1,y1),(x0,y1)), ('W',(x0,y1),(x0,y0))]:
            walls[key] = make_wall(a, b, wt, lvl, s['wall_h'], s['floor'], 'Shed wall ' + key, no_join=False)
        fl = Floor.Create(doc, List[CurveLoop]([curve_loop(poly_lines([(s['x0'],s['y0']),(s['x1'],s['y0']),(s['x1'],s['y1']),(s['x0'],s['y1'])], z))]),
                          floor_type('Shed floor (EBTwin)').Id, lvl.Id)
        fl.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(s['floor']); tag(fl, 'Shed floor')
        rd = dict(name='Shed roof', level='first', slope=s['pitch'],
                  base=s['floor'] + s['wall_h'] - s['eave']*s['pitch'],
                  pts=[(s['x0']-s['eave'], s['y0']-s['rake']), (s['x1']+s['eave'], s['y0']-s['rake']),
                       (s['x1']+s['eave'], s['y1']+s['rake']), (s['x0']-s['eave'], s['y1']+s['rake'])],
                  eave=[False, True, False, True])
        roof = build_roof(rd, roof_type())
        doc.Regenerate()
        if roof:
            for k in ('S', 'N'):
                try: walls[k].AddAttachment(roof.Id, AttachmentLocation.Top)
                except Exception: say('Shed: attach the %s gable wall to the shed roof by hand' % k)
        doors = symbols(BuiltInCategory.OST_Doors)
        dd = pick(doors, ['double', 'french'])
        if dd: place(sized(dd, s['door_w'], s['door_h'], 'Shed doors'), walls['S'].Id.Value, (x0+x1)/2, y0, lvl, s['floor'], 'Shed doors')
        else: say('Shed: no double/French door family loaded, doors skipped')
        wins = symbols(BuiltInCategory.OST_Windows)
        if wins:
            ws = pick(wins, ['double hung', 'double-hung', 'casement', 'fixed']) or wins[0]
            place(sized(ws, 2.5, 3.5, 'Shed window'), walls['E'].Id.Value, x1, y0 + 2.6, lvl, s['floor'] + 3.0, 'Shed window')
        say('Shed: walls, floor, roof built')
    step('Shed', f)

# ------------------------------------------------------------------- RUN ---
OLD_ROOF_TYPE = None
OLD_CEILING_TYPE = None
for _i in DELETE_ELEMENT_IDS:
    _e = get(_i)
    if _e: OLD_ROOF_TYPE = _e.GetTypeId()
for _c in list(FilteredElementCollector(doc).OfClass(Ceiling)):
    OLD_CEILING_TYPE = _c.GetTypeId()
    if 'gwb' in nm(doc.GetElement(OLD_CEILING_TYPE)).lower(): break

if not missing:
    setup_transform()
    step('Cleanup', cleanup)
    if BUILD['roofs']: do_roofs()
    if BUILD['attach_walls']: do_attach()
    if BUILD.get('junction'): do_junction()
    if BUILD['porch']: do_porch()
    if BUILD['chimney']: do_chimney()
    if BUILD['attics']: do_attics()
    if BUILD['ceilings']: do_ceilings()
    if BUILD['windows']: do_windows()
    if BUILD['fence']: do_fence()
    if BUILD['driveway']: do_driveway()
    if BUILD['shed']: do_shed()
OUT = log
