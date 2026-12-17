#!/usr/bin/env python3
"""Convert a Revit IFC export into model.json for EB House Twin.

Usage:  python3 ifc_to_model.py house.ifc model.json
Writes model.json (2D plans, rooms, assets) and, when ifc_to_mesh.py sits in
the same folder, mesh.json (3D view) next to it.
Standard-library Python only (no IfcOpenShell needed).

What it reads
  * Levels (IfcBuildingStorey). Levels whose name contains "Attic", plus "Roof",
    are combined into one "Attic" tab.
  * Rooms (IfcSpace) on each level.
  * Walls, openings, doors and windows, cut the way a floor plan would be.
  * Fixtures, appliances, equipment and furniture (plumbing fixtures, panels,
    water heaters, air handlers, ...) as selectable elements, sorted into app
    categories by name (e.g. "Water Heater" -> Plumbing).
  * Site: lot boundary (model lines), fence, gates, shed, driveway, porch and
    chimney. Site pieces are recognised by the "EBTwin: ..." Comments tags the
    Dynamo script writes.

IDs stay stable across re-exports: Revit rooms keep their IFC GUID, and anything
tagged by the Dynamo script gets an ID made from its tag.
"""
import re, sys, json, math

# ----------------------------------------------------------------- STEP parse
def parse_args(s, i=0):
    out = []; n = len(s)
    while i < n:
        c = s[i]
        if c in ' \t\r\n': i += 1; continue
        if c == '(':
            v, i = parse_args(s, i+1); out.append(v); continue
        if c == ')': return out, i+1
        if c == ',': i += 1; continue
        if c == "'":
            j = i+1; buf = []
            while True:
                if s[j] == "'":
                    if j+1 < n and s[j+1] == "'": buf.append("'"); j += 2; continue
                    break
                buf.append(s[j]); j += 1
            out.append(decode(''.join(buf))); i = j+1; continue
        if c == '#':
            m = re.match(r'#(\d+)', s[i:]); out.append(('ref', int(m.group(1)))); i += len(m.group(0)); continue
        if c in '$*': out.append(None); i += 1; continue
        if c == '.':
            m = re.match(r'\.([A-Z_0-9]+)\.', s[i:]); out.append(m.group(1)); i += len(m.group(0)); continue
        m = re.match(r'[A-Z][A-Z0-9_]*\(', s[i:])
        if m:
            name = m.group(0)[:-1]; v, i = parse_args(s, i+len(m.group(0))); out.append(('typed', name, v)); continue
        m = re.match(r'[-+0-9.Ee]+', s[i:]); tok = m.group(0); i += len(tok)
        try: out.append(int(tok))
        except ValueError: out.append(float(tok))
    return out, i

def decode(s):
    # IFC string escapes: \X2\00E9\X0\ (UTF-16 hex) and \X\E9
    s = re.sub(r'\\X2\\([0-9A-F]+)\\X0\\', lambda m: ''.join(chr(int(m.group(1)[k:k+4], 16)) for k in range(0, len(m.group(1)), 4)), s)
    return re.sub(r'\\X\\([0-9A-F]{2})', lambda m: chr(int(m.group(1), 16)), s)

def load(path):
    txt = open(path, encoding='latin-1').read()
    data = txt.split('DATA;', 1)[1].rsplit('ENDSEC;', 1)[0]
    ents = {}
    for m in re.finditer(r'#(\d+)\s*=\s*([A-Z0-9_]+)\((.*?)\);\s*(?=#\d+\s*=|$)', data, re.S):
        args, _ = parse_args(m.group(3))
        ents[int(m.group(1))] = (m.group(2), args)
    return ents

E = {}
def R(r): return E[r[1]] if isinstance(r, tuple) and r and r[0] == 'ref' else None

# ------------------------------------------------------------- 3D transforms
# A transform is (3x3 rotation as rows, translation)
I3 = ((1,0,0),(0,1,0),(0,0,1)); IDT = (I3, (0,0,0))
def norm(v):
    l = math.sqrt(sum(x*x for x in v)) or 1.0; return tuple(x/l for x in v)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return sum(x*y for x, y in zip(a, b))
def pt3(r):
    c = R(r)[1][0]; return (c[0], c[1], c[2] if len(c) > 2 else 0.0)
def dir3(r, d):
    if r is None: return d
    c = R(r)[1][0]; return (c[0], c[1], c[2] if len(c) > 2 else 0.0)
def ax3(r):
    loc, axis, ref = R(r)[1]
    z = norm(dir3(axis, (0,0,1))); x = dir3(ref, (1,0,0))
    if abs(dot(norm(x), z)) > 0.999: x = (1,0,0) if abs(z[0]) < 0.9 else (0,1,0)
    x = norm(tuple(x[i]-dot(x, z)*z[i] for i in range(3))); y = cross(z, x)
    rot = tuple(tuple((x[i], y[i], z[i])) for i in range(3))   # columns are x,y,z
    return (rot, pt3(loc))
def ax2(r):
    loc, ref = R(r)[1]; p = R(loc)[1][0]; x = norm(dir3(ref, (1,0,0))[:2] + (0,))
    return (((x[0], -x[1], 0), (x[1], x[0], 0), (0, 0, 1)), (p[0], p[1], 0.0))
def apply(T, p):
    rot, t = T; return tuple(sum(rot[i][j]*p[j] for j in range(3)) + t[i] for i in range(3))
def applyv(T, v):
    rot, _ = T; return tuple(sum(rot[i][j]*v[j] for j in range(3)) for i in range(3))
def mul(A, B):
    ra, ta = A; rb, tb = B
    rot = tuple(tuple(sum(ra[i][k]*rb[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return (rot, apply(A, tb))
_pc = {}
def placement(r):
    if r is None: return IDT
    if r[1] in _pc: return _pc[r[1]]
    t, a = R(r)
    T = mul(placement(a[0]), ax3(a[1])) if t == 'IFCLOCALPLACEMENT' else IDT
    _pc[r[1]] = T; return T

# ------------------------------------------------------------------- curves
def arc_points(circle_ref, t1, t2, sense, seg=24):
    circ = R(circle_ref)[1]; T = ax2(circ[0]) if R(circ[0])[0] == 'IFCAXIS2PLACEMENT2D' else ax3(circ[0]); r = circ[1]
    def ang(trim):
        for t in trim:
            if isinstance(t, tuple) and t[0] == 'ref':
                p = R(t)[1][0]; q = (p[0]-T[1][0], p[1]-T[1][1])
                lx = q[0]*T[0][0][0] + q[1]*T[0][1][0]; ly = q[0]*T[0][0][1] + q[1]*T[0][1][1]
                return math.atan2(ly, lx)
        for t in trim:
            if isinstance(t, tuple) and t[0] == 'typed': return math.radians(t[2][0])
        return 0.0
    a1, a2 = ang(t1), ang(t2)
    if sense in ('T', True):
        while a2 <= a1: a2 += 2*math.pi
    else:
        while a2 >= a1: a2 -= 2*math.pi
    if abs(a2 - a1) > math.pi:        # Revit model lines here are always minor arcs
        a2 = a2 - 2*math.pi if a2 > a1 else a2 + 2*math.pi
    n = max(4, int(abs(a2-a1)/(math.pi/seg)) + 1)
    return [apply(T, (r*math.cos(a1+(a2-a1)*k/n), r*math.sin(a1+(a2-a1)*k/n), 0)) for k in range(n+1)]

def curve_pts(r):
    t, a = R(r)
    if t == 'IFCPOLYLINE': return [pt3(p) for p in a[0]]
    if t == 'IFCTRIMMEDCURVE' and R(a[0])[0] == 'IFCCIRCLE': return arc_points(a[0], a[1], a[2], a[3])
    if t == 'IFCTRIMMEDCURVE' and R(a[0])[0] == 'IFCLINE':
        return [pt3(x) for x in a[1] if isinstance(x, tuple) and x[0] == 'ref'] + [pt3(x) for x in a[2] if isinstance(x, tuple) and x[0] == 'ref']
    if t == 'IFCCOMPOSITECURVE':
        out = []
        for s in a[0]:
            sa = R(s)[1]; pts = curve_pts(sa[2])
            if sa[1] in ('F', False): pts = pts[::-1]
            if out and pts and math.dist(out[-1][:2], pts[0][:2]) < 1e-6: pts = pts[1:]
            out += pts
        return out
    return []

def profile_loops(r):
    t, a = R(r)
    if t == 'IFCRECTANGLEPROFILEDEF':
        T = ax2(a[2]) if a[2] else IDT; hx, hy = a[3]/2, a[4]/2
        return [[apply(T, (x, y, 0)) for x, y in ((-hx,-hy),(hx,-hy),(hx,hy),(-hx,hy))]]
    if t in ('IFCARBITRARYCLOSEDPROFILEDEF', 'IFCARBITRARYPROFILEDEFWITHVOIDS'):
        return [curve_pts(a[2])]
    return []

# --------------------------------------------------------------- geometry
def solids(item):
    """Yield (transform, extruded solid args) for extrusions inside clipping/booleans."""
    t, a = R(item)
    if t == 'IFCEXTRUDEDAREASOLID': yield a
    elif t in ('IFCBOOLEANCLIPPINGRESULT', 'IFCBOOLEANRESULT'):
        yield from solids(a[1])

def body_items(prod):
    rep = R(prod[6])
    if not rep: return []
    out = []
    for sr in rep[1][2]:
        s = R(sr)[1]
        if s[1] == 'Body': out += s[3]
    return out

def footprint_and_z(prod):
    """Plan polygons (outer loops) and (zmin, zmax) for a product."""
    T = placement(prod[5]); polys = []; zs = []
    for it in body_items(prod):
        ti, ai = R(it)
        if ti == 'IFCMAPPEDITEM':
            src = R(ai[0])[1]; tgt = R(ai[1])
            continue
        if ti in ('IFCFACETEDBREP',):
            shell = R(ai[0])
            for f in shell[1][0]:
                for bd in R(f)[1][0]:
                    for p in R(R(bd)[1][0])[1][0]: zs.append(apply(T, pt3(p))[2])
            continue
        for ea in solids(it):
            P = mul(T, ax3(ea[1])); d = applyv(P, dir3(ea[2], (0,0,1))); depth = ea[3]
            for loop in profile_loops(ea[0]):
                base = [apply(P, p) for p in loop]
                top = [(p[0] + d[0]*depth, p[1] + d[1]*depth, p[2] + d[2]*depth) for p in base]
                poly = [(p[0], p[1]) for p in base]
                if len(poly) < 3 or area(poly) < 0.01:       # vertical profile (openings): use the swept outline
                    poly = hull([(p[0], p[1]) for p in base + top])
                polys.append(poly)
                zs += [p[2] for p in base] + [p[2] for p in top]
    return polys, ((min(zs), max(zs)) if zs else None)

def cto(r):
    """IfcCartesianTransformationOperator3D -> transform (scale folded into the axes)."""
    a = R(r)[1]
    x = norm(dir3(a[0], (1,0,0))); y = norm(dir3(a[1], (0,1,0))); o = pt3(a[2])
    sc = a[3] if isinstance(a[3], (int, float)) else 1.0
    z = norm(dir3(a[4], cross(x, y))) if len(a) > 4 else norm(cross(x, y))
    rot = tuple(tuple((x[i]*sc, y[i]*sc, z[i]*sc)) for i in range(3))
    return (rot, o)

def item_points(item, T, depth=0):
    """All 3D points of a representation item (breps, extrusions, mapped family geometry)."""
    if depth > 6: return []
    t, a = R(item); pts = []
    if t == 'IFCMAPPEDITEM':
        src = R(a[0])[1]; M = mul(mul(T, cto(a[1])), ax3(src[0]) if R(src[0])[0] == 'IFCAXIS2PLACEMENT3D' else IDT)
        for it in R(src[1])[1][3]: pts += item_points(it, M, depth+1)
    elif t in ('IFCFACETEDBREP', 'IFCFACETEDBREPWITHVOIDS'):
        for f in R(a[0])[1][0]:
            for bd in R(f)[1][0]:
                lp = R(R(bd)[1][0])
                if lp[0] == 'IFCPOLYLOOP': pts += [apply(T, pt3(p)) for p in lp[1][0]]
    elif t in ('IFCSHELLBASEDSURFACEMODEL', 'IFCFACEBASEDSURFACEMODEL'):
        for sh in a[0]:
            for f in R(sh)[1][0]:
                for bd in R(f)[1][0]:
                    lp = R(R(bd)[1][0])
                    if lp[0] == 'IFCPOLYLOOP': pts += [apply(T, pt3(p)) for p in lp[1][0]]
    elif t == 'IFCEXTRUDEDAREASOLID':
        P_ = mul(T, ax3(a[1])); d = applyv(P_, dir3(a[2], (0,0,1)))
        for loop in profile_loops(a[0]):
            base = [apply(P_, p) for p in loop]
            pts += base + [(p[0]+d[0]*a[3], p[1]+d[1]*a[3], p[2]+d[2]*a[3]) for p in base]
    elif t in ('IFCBOOLEANCLIPPINGRESULT', 'IFCBOOLEANRESULT'):
        pts += item_points(a[1], T, depth+1)
    return pts

def product_outline(prod):
    """Plan outline (convex hull) and z range of any product, including family geometry."""
    T = placement(prod[5]); pts = []
    for it in body_items(prod):
        try: pts += item_points(it, T)
        except Exception: pass
    if len(pts) < 3:
        o = apply(T, (0, 0, 0)); h = 0.75
        return [(o[0]-h, o[1]-h), (o[0]+h, o[1]-h), (o[0]+h, o[1]+h), (o[0]-h, o[1]+h)], (o[2], o[2] + 1.0)
    return hull([(p[0], p[1]) for p in pts]), (min(p[2] for p in pts), max(p[2] for p in pts))

# Fixtures, appliances, equipment and furniture become selectable elements.
EQUIP_CLASSES = ('IFCFLOWTERMINAL', 'IFCSANITARYTERMINAL', 'IFCELECTRICAPPLIANCE', 'IFCFURNISHINGELEMENT', 'IFCFURNITURE',
    'IFCFLOWCONTROLLER', 'IFCELECTRICDISTRIBUTIONBOARD', 'IFCELECTRICDISTRIBUTIONPOINT', 'IFCDISTRIBUTIONCONTROLELEMENT',
    'IFCENERGYCONVERSIONDEVICE', 'IFCUNITARYEQUIPMENT', 'IFCFLOWMOVINGDEVICE', 'IFCFLOWSTORAGEDEVICE', 'IFCFLOWTREATMENTDEVICE',
    'IFCLIGHTFIXTURE', 'IFCOUTLET', 'IFCSWITCHINGDEVICE', 'IFCAIRTERMINAL', 'IFCBOILER', 'IFCTANK', 'IFCPUMP', 'IFCFAN',
    'IFCBUILDINGELEMENTPROXY')
SKIP_NAMES = re.compile(r'muntin|trim-|model text|^text|chimney', re.I)
# Names are matched after underscores and dashes become spaces, so
# "Mechanical_Equipment_Heaters-Rheem-Electric_Water_Heater" still reads as a water heater.
CATEGORY_WORDS = [
    ('Vehicle',     r'vehicle|\bcar\b|truck|\bvan\b|\bsuv\b|sedan|\bhonda\b|\bford\b|toyota|chevrolet|\bchevy\b|subaru|nissan|hyundai|\bkia\b|tesla|\bjeep\b|mazda|volkswagen|\bvw\b|\bbmw\b|lexus|acura|transit|minivan|motorcycle|scooter|\bboat\b|trailer'),
    ('Furniture',   r'cabinet|counter ?top|casework|vanity counter|bed\b|sofa|couch|chair|table|desk|dresser|shelf|bookcase|nightstand'),
    ('Plumbing',    r'water heater|toilet|water closet|sink|lavatory|bath ?tub|\btub\b|shower|faucet|hose bib|sump|softener|filtration|water filter|\\bro system|reverse osmosis|plumbing'),
    ('HVAC',        r'air conditioner|air conditioning|furnace|air handler|\bahu\b|fan coil|condens|heat pump|hvac|thermostat|diffuser|mini ?split|blower|\bgs\d'),
    ('Appliance',   r'refrigerator|fridge|\brange\b|oven|stove|cooktop|dishwasher|microwave|washer|washing|jet clean|dryer|freezer|\bhood\b|disposal|grill|smoker|appliance'),
    ('Electrical',  r'panel|breaker|\bmeter\b|switchboard|subpanel|outlet|receptacle|generator|electrical'),
    ('Electronics', r'\btv\b|television|router|speaker|computer|camera|doorbell'),
]
# Short, readable names for the app (the full Revit family/type stays as "type")
FRIENDLY = [('water filtration|water filter|filtration system','Water filter'), ('water softener|softener','Water softener'), ('counter ?top','Countertop'), ('cabinet','Cabinet'), ('water heater','Water heater'), ('fan coil','Air handler'), ('air handler','Air handler'), ('mini ?split|asuh|fujitsu','Mini-split'),
    ('air conditioner|\\bgs\\d','AC condenser'), ('heat pump','Heat pump'), ('refrigerator|fridge','Refrigerator'), ('dishwasher','Dishwasher'),
    ('grill|smoker','Grill'), ('microwave','Microwave'), ('stove|\\brange\\b|cooktop','Range'), ('dryer','Dryer'), ('washer|washing|jet clean','Washer'), ('\\btv\\b|television','TV'),
    ('toilet|water closet','Toilet'), ('bath ?tub|\\btub\\b','Bathtub'), ('shower','Shower'), ('kitchen.*sink|sink kitchen','Kitchen sink'),
    ('sink|lavatory','Sink'), ('panel','Electrical panel'), ('vanity','Vanity')]
def norm_name(n): return re.sub(r'[_\-]+', ' ', n or '')
def nested_parts(by_type):
    """Revit exports parts nested in a family (e.g. a filter's monitor) as separate items.
    A part whose Revit id follows its host's closely and whose footprint sits inside the host's
    is folded into the host: {part GlobalId: host GlobalId}."""
    items = []
    for cls in EQUIP_CLASSES:
        for k in by_type.get(cls, []):
            a = E[k][1]
            if SKIP_NAMES.search(a[2] or ''): continue
            try: rid = int(a[7])
            except (TypeError, ValueError): continue
            poly, zr = product_outline(a)
            if not poly: continue
            xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
            items.append((rid, a[0], (min(xs), min(ys), max(xs), max(ys))))
    items.sort()
    out = {}
    for i, (rid, gid, b) in enumerate(items):
        for prid, pgid, pb in reversed(items[:i]):
            if rid - prid > 40: break
            if pgid in out: continue
            tol = 0.25
            if pb[0]-tol <= b[0] and pb[1]-tol <= b[1] and b[2] <= pb[2]+tol and b[3] <= pb[3]+tol and (pb[2]-pb[0])*(pb[3]-pb[1]) > (b[2]-b[0])*(b[3]-b[1]):
                out[gid] = pgid; break
    return out

def friendly_name(n):
    t = norm_name(n)
    for rx, label in FRIENDLY:
        if re.search(rx, t, re.I): return label
    return None
CLASS_CATEGORY = {'IFCSANITARYTERMINAL': 'Plumbing', 'IFCELECTRICAPPLIANCE': 'Appliance', 'IFCFURNISHINGELEMENT': 'Furniture', 'IFCFURNITURE': 'Furniture',
    'IFCFLOWCONTROLLER': 'Electrical', 'IFCELECTRICDISTRIBUTIONBOARD': 'Electrical', 'IFCELECTRICDISTRIBUTIONPOINT': 'Electrical',
    'IFCSWITCHINGDEVICE': 'Electrical', 'IFCOUTLET': 'Electrical', 'IFCLIGHTFIXTURE': 'Electrical',
    'IFCENERGYCONVERSIONDEVICE': 'HVAC', 'IFCUNITARYEQUIPMENT': 'HVAC', 'IFCFLOWMOVINGDEVICE': 'HVAC', 'IFCAIRTERMINAL': 'HVAC',
    'IFCFLOWSTORAGEDEVICE': 'Plumbing', 'IFCFLOWTREATMENTDEVICE': 'Plumbing', 'IFCBOILER': 'HVAC', 'IFCPUMP': 'Plumbing', 'IFCTANK': 'Plumbing', 'IFCFAN': 'HVAC'}
def equip_category(cls, name):
    for cat, rx in CATEGORY_WORDS:
        if re.search(rx, norm_name(name), re.I): return cat
    return CLASS_CATEGORY.get(cls, 'Other')
def clean_name(n):
    n = re.sub(r':\d+$', '', n or '').strip()       # Revit appends the element id
    fam, _, typ = n.partition(':')
    return (fam + (' - ' + typ if typ and typ != fam else '')).strip() or 'Equipment'

def wall_axis_poly(prod, thick):
    T = placement(prod[5])
    rep = R(prod[6])
    for sr in rep[1][2]:
        s = R(sr)[1]
        if s[1] == 'Axis':
            pts = [apply(T, p) for p in curve_pts(s[3][0])]
            if len(pts) >= 2:
                (x1, y1, _), (x2, y2, _) = pts[0], pts[-1]; L = math.hypot(x2-x1, y2-y1) or 1
                nx, ny = -(y2-y1)/L*thick/2, (x2-x1)/L*thick/2
                return [(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)]
    return None

def hull(pts):
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) < 3: return pts
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0]-h[-2][0])*(p[1]-h[-2][1]) - (h[-1][1]-h[-2][1])*(p[0]-h[-2][0]) <= 0: h.pop()
            h.append(p)
        return h[:-1]
    return half(pts) + half(pts[::-1])

def near_poly(pt, poly, tol):
    x, y = pt; c = False; j = len(poly) - 1
    for i in range(len(poly)):
        (xi, yi), (xj, yj) = poly[i], poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj-xi)*(y-yi)/(yj-yi) + xi): c = not c
        dx, dy = xj-xi, yj-yi; L2 = dx*dx + dy*dy or 1e-9
        t = max(0, min(1, ((x-xi)*dx + (y-yi)*dy)/L2))
        if math.hypot(x-(xi+t*dx), y-(yi+t*dy)) < tol: return True
        j = i
    return c

def step_skip(t): return False

def area(p): return abs(sum(p[i][0]*p[(i+1)%len(p)][1] - p[(i+1)%len(p)][0]*p[i][1] for i in range(len(p))))/2
def r2(p): return [round(p[0], 3), round(p[1], 3)]
def rp(poly): return [r2(p) for p in poly]

# --------------------------------------------------------------- the model
def main(src, dst):
    global E; E = load(src)
    by_type = {}
    for k, (t, a) in E.items(): by_type.setdefault(t, []).append(k)

    # Comments tags and wall thickness from material layers
    comments = {}; thick = {}
    for k in by_type.get('IFCRELDEFINESBYPROPERTIES', []):
        a = E[k][1]; ps = R(a[5])
        if ps[0] != 'IFCPROPERTYSET': continue
        for pr in ps[1][4]:
            p = R(pr)
            if p[0] == 'IFCPROPERTYSINGLEVALUE' and p[1][0] == 'Comments' and p[1][2]:
                for o in a[4]: comments[o[1]] = str(p[1][2][2][0])
    for k in by_type.get('IFCRELASSOCIATESMATERIAL', []):
        a = E[k][1]; m = R(a[5])
        if m and m[0] == 'IFCMATERIALLAYERSETUSAGE':
            t = sum(R(l)[1][1] for l in R(m[1][0])[1][0])
            for o in a[4]: thick[o[1]] = t
    def tag(k):
        c = comments.get(k, '')
        return c.split(':', 1)[1].strip() if c.startswith('EBTwin:') else None

    # Storeys and containment
    storeys = sorted(((E[k][1][9] or 0.0, k) for k in by_type.get('IFCBUILDINGSTOREY', [])))
    storey_of = {}
    for k in by_type.get('IFCRELCONTAINEDINSPATIALSTRUCTURE', []):
        a = E[k][1]
        for c in a[4]: storey_of[c[1]] = a[5][1]
    for k in by_type.get('IFCRELAGGREGATES', []):
        a = E[k][1]
        if E[a[4][1]][0] == 'IFCBUILDINGSTOREY':
            for c in a[5]: storey_of[c[1]] = a[4][1]
    # Revit can place fixtures inside a room (IfcSpace); look through the room to its level
    space_of = {}
    for k, v in list(storey_of.items()):
        hops = 0
        while v in E and E[v][0] == 'IFCSPACE' and hops < 4:
            space_of.setdefault(k, v); v = storey_of.get(v); hops += 1
        storey_of[k] = v
    sname = {k: E[k][1][2] for _, k in storeys}
    selev = {k: e for e, k in storeys}
    is_attic = lambda n: 'attic' in n.lower() or n.strip().lower() == 'roof'

    floors = [k for _, k in storeys if not is_attic(sname[k])]
    attics = [k for _, k in storeys if is_attic(sname[k])]

    # Site pieces: from the "EBTwin:" Comments tag, or (when the export has no
    # Revit property sets) from the type names the Dynamo script created.
    def site_tag(k):
        t = tag(k)
        if t: return t
        cls, a = E[k]; n = ' '.join(x for x in (a[2], a[4] if len(a) > 4 else None) if isinstance(x, str))
        if cls in ('IFCWALLSTANDARDCASE', 'IFCWALL'):
            if 'Fence Gate' in n: return 'gate'
            if 'Fence - ' in n: return 'Fence'
            if 'Shed Wall' in n: return 'Shed wall'
        if cls == 'IFCSLAB':
            if 'Driveway' in n: return 'Driveway'
            if 'Shed floor' in n: return 'Shed floor'
            if 'Porch slab' in n: return 'Front porch floor'
        if cls == 'IFCBUILDINGELEMENTPROXY' and n.startswith('Chimney'): return 'Chimney'
        return None
    SITE_TAGS = ('Fence', 'Double gate', 'Single gate', 'gate', 'Shed', 'Driveway', 'Front porch', 'Chimney')
    shed_box = None
    for k in by_type.get('IFCSLAB', []):
        if site_tag(k) == 'Shed floor':
            polys, _ = footprint_and_z(E[k][1])
            if polys:
                xs = [p[0] for p in polys[0]]; ys = [p[1] for p in polys[0]]
                shed_box = (min(xs)-0.5, max(xs)+0.5, min(ys)-0.5, max(ys)+0.5)
    def in_shed(k):
        if not shed_box: return False
        o = apply(placement(E[k][1][5]), (0, 0, 0))
        return shed_box[0] <= o[0] <= shed_box[1] and shed_box[2] <= o[1] <= shed_box[3]
    def is_site(k):
        if E.get(k, ('',))[0] in ('IFCDOOR', 'IFCWINDOW'): return in_shed(k)
        return (site_tag(k) or '').startswith(SITE_TAGS) if k in E else False

    # Walls with footprints and heights
    walls = []
    for k in by_type.get('IFCWALLSTANDARDCASE', []) + by_type.get('IFCWALL', []):
        a = E[k][1]; polys, zr = footprint_and_z(a)
        ax = wall_axis_poly(a, thick.get(k, 1/3.0))
        poly = polys[0] if polys and len(polys[0]) >= 3 and area(polys[0]) > 0.01 else ax
        if not poly: continue
        base = selev.get(storey_of.get(k), 0.0)
        z0, z1 = zr if zr else (base, base + 8)
        walls.append(dict(k=k, poly=poly, z0=z0, z1=z1, tag=site_tag(k), revit=a[7]))

    # Openings (voids) with their z range
    voids = {}
    for k in by_type.get('IFCRELVOIDSELEMENT', []): voids[E[k][1][5][1]] = E[k][1][4][1]
    openings = []
    for k in by_type.get('IFCOPENINGELEMENT', []):
        polys, zr = footprint_and_z(E[k][1])
        if polys and zr and not is_site(voids.get(k, 0)): openings.append(dict(poly=polys[0], z0=zr[0], z1=zr[1]))

    def band(e): return (e + 0.5, e + 5.0)
    def in_band(z0, z1, e): lo, hi = band(e); return z0 < hi and z1 > lo

    def door_like(k, kind):
        a = E[k][1]; T = placement(a[5])
        at = apply(T, (0, 0, 0)); xd = applyv(T, (1, 0, 0))
        w = a[9] if kind == 'IFCDOOR' else a[9]
        h = a[8]
        t = tag(k)
        return dict(id=a[0], guid=a[0], revitId=a[7], type=a[4] or '', name=t,
                    width=round(w or 3.0, 3), height=round(h or 7.0, 3), z=round(at[2], 3),
                    at=r2(at), dir=[round(xd[0], 4), round(xd[1], 4)])

    seen_ids = {}
    def uniq(i):
        if i not in seen_ids: seen_ids[i] = 1; return i
        seen_ids[i] += 1; return '%s (%d)' % (i, seen_ids[i])

    out = {'source': re.sub(r'^[0-9a-f]{8}-', '', src.replace('\\', '/').split('/')[-1]), 'units': 'ft', 'levels': []}

    equipment = []          # (storey key, element dict)
    nested = nested_parts(by_type)
    if nested: print('Folded nested parts into their host: ' + ', '.join(clean_name(E[k][1][2] or '') for cls in EQUIP_CLASSES for k in by_type.get(cls, []) if E[k][1][0] in nested))
    for cls in EQUIP_CLASSES:
        for k in by_type.get(cls, []):
            a = E[k][1]; t = tag(k); raw = a[2] or ''
            if a[0] in nested: continue
            if is_site(k) or SKIP_NAMES.search(raw) or (t and step_skip(t)): continue
            poly, zr = product_outline(a)
            cat = equip_category(cls, raw); fr = friendly_name(raw)
            room = space_of.get(k); rname = (E[room][1][7] or E[room][1][2]) if room else None
            nm = t or ((fr + (' · ' + rname if rname else '')) if fr else clean_name(raw))
            # Fixtures, appliances and equipment start out as assets; cabinets and furniture don't
            equipment.append((storey_of.get(k), dict(id=a[0], name=nm, category=cat, asset=(cat != 'Furniture'),
                type=clean_name(raw), revitId=a[7], polys=[rp(poly)], z=round(zr[0], 2))))

    # Number repeats so they can be told apart: "Sink 1 · Master Bathroom", "Sink 2 · Master Bathroom"
    from collections import Counter
    counts = Counter(el['name'] for _, el in equipment); seen = Counter()
    for _, el in sorted(equipment, key=lambda se: (se[1]['name'], se[1]['polys'][0][0][0], se[1]['polys'][0][0][1])):
        n = el['name']
        if counts[n] > 1:
            seen[n] += 1; head, sep, tail = n.partition(' · ')
            el['name'] = '%s %d%s%s' % (head, seen[n], sep, tail)

    # Rooms per storey
    def rooms_for(sk):
        rs = []
        for k in by_type.get('IFCSPACE', []):
            if storey_of.get(k) != sk: continue
            a = E[k][1]; polys, _ = footprint_and_z(a)
            if not polys: continue
            t = tag(k); name = t or a[7] or a[2]
            # Attic rooms are rebuilt by the Dynamo script, so key them by name to keep tasks attached
            rid = ('room:' + name) if 'attic' in name.lower() else a[0]
            rs.append(dict(id=uniq(rid), guid=a[0], number=a[2], name=name, poly=rp(polys[0]), elevation=round(selev.get(sk, 0.0), 3)))
        return rs

    # ---- Lot tab
    lot = lot_outline(by_type)
    site = dict(id='lot', name='Lot', kind='site', elevation=0.0, rooms=[], walls=[], openings=[], doors=[], windows=[], elements=[], backdrop=[])
    if lot: site['rooms'].append(dict(id='zone:Yard', number='Y', name='Yard', poly=rp(lot), zone=True))
    for k in by_type.get('IFCSLAB', []):
        t = site_tag(k)
        if t in ('Driveway', 'Shed floor', 'Front porch floor'):
            polys, _ = footprint_and_z(E[k][1])
            if polys:
                nm = {'Driveway': 'Driveway', 'Shed floor': 'Shed', 'Front porch floor': 'Front porch'}[t]
                site['rooms'].append(dict(id='zone:' + nm, number=nm[0], name=nm, poly=rp(polys[0]), zone=True))
    house = []
    for k in by_type.get('IFCROOF', []):
        parts = [c[1] for rk in by_type.get('IFCRELAGGREGATES', []) if E[rk][1][4][1] == k for c in E[rk][1][5]]
        got = []
        for pk in parts or [k]:
            polys, zr = footprint_and_z(E[pk][1])
            if zr and zr[1] < 13.0: got = []; break       # porch and shed roofs are low; skip them
            got += polys
        house += got
    if house: site['rooms'].append(dict(id='zone:House', number='H', name='House exterior', polys=[rp(p) for p in house], poly=rp(max(house, key=area)), zone=True))
    fence = [w for w in walls if (w['tag'] or '').startswith('Fence')]
    if fence: site['elements'].append(dict(id='el:Fence', name='Fence', category='Fence', polys=[rp(w['poly']) for w in fence],
                                           revitId=','.join(w['revit'] for w in fence), type='Wood privacy, 6 ft'))
    for w in walls:
        if 'gate' in (w['tag'] or '').lower():
            L = max(math.dist(w['poly'][i], w['poly'][(i+1) % len(w['poly'])]) for i in range(len(w['poly'])))
            nm = w['tag'] if w['tag'] != 'gate' else ('Double gate (10ft)' if L > 7 else 'Single gate (4ft)')
            site['elements'].append(dict(id='el:' + nm, name=nm, category='Gate', polys=[rp(w['poly'])], revitId=w['revit'], type='Fence gate'))
    for w in walls:
        if (w['tag'] or '').startswith('Shed wall'): site['walls'].append(rp(w['poly']))
    for k in by_type.get('IFCBUILDINGELEMENTPROXY', []):
        if site_tag(k) == 'Chimney':
            polys, _ = footprint_and_z(E[k][1])
            if polys: site['elements'].append(dict(id='el:Chimney', name='Chimney', category='Chimney', polys=[rp(polys[0])], revitId=E[k][1][7], type='Chimney chase'))
    for k in by_type.get('IFCDOOR', []) + by_type.get('IFCWINDOW', []):
        if in_shed(k):
            d = door_like(k, E[k][0]); d['id'] = uniq(d['id'])
            (site['doors'] if E[k][0] == 'IFCDOOR' else site['windows']).append(d)
    out['levels'].append(site)

    # Ground-floor equipment that sits outside every room (AC condensers, grill) belongs on the Lot tab
    def pip(pt, poly):
        x, y = pt; c = False; n = len(poly)
        for i in range(n):
            x1, y1 = poly[i]; x2, y2 = poly[(i+1) % n]
            if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1) + x1: c = not c
        return c
    tag_of_el = lambda el: False
    if floors:
        gpolys, gnames = [], []
        for k in by_type.get('IFCSPACE', []):
            if storey_of.get(k) == floors[0]:
                ps, _ = footprint_and_z(E[k][1])
                if ps: gpolys.append(ps[0]); gnames.append(E[k][1][7] or E[k][1][2])
        kept = []
        for sk2, el in equipment:
            pts = el['polys'][0]
            mid = (sum(p[0] for p in pts)/len(pts), sum(p[1] for p in pts)/len(pts))
            # 1 ft tolerance keeps wall-mounted items (panels set into a wall) indoors
            if sk2 == floors[0] and gpolys and not any(pip(mid, g) or near_poly(mid, g, 1.0) for g in gpolys):
                el['outdoor'] = True; site['elements'].append(el)
            else:
                if sk2 == floors[0] and ' · ' not in el['name'] and not tag_of_el(el):      # wall-mounted, no room yet: name it by the nearest room
                    hit = [n for g, n in zip(gpolys, gnames) if pip(mid, g) or near_poly(mid, g, 1.0)]
                    if hit: el['name'] += ' · ' + hit[0]
                kept.append((sk2, el))
        equipment[:] = kept
        print('Outdoor equipment moved to Lot: ' + ', '.join(el['name'] for el in site['elements'] if el.get('outdoor')))

    # ---- Floor tabs
    for sk in floors:
        e = selev[sk]
        rooms = rooms_for(sk)
        def by_rooms(poly):       # upper floors: skip walls of lower wings that only poke up into this band
            if sk == floors[0]: return True
            mid = (sum(p[0] for p in poly)/len(poly), sum(p[1] for p in poly)/len(poly))
            return any(near_poly(mid, r['poly'], 1.0) for r in rooms)
        lv = dict(id=E[sk][1][0], name=sname[sk], kind='floor', elevation=e, rooms=rooms,
                  walls=[rp(w['poly']) for w in walls if not is_site(w['k']) and in_band(w['z0'], w['z1'], e) and by_rooms(w['poly'])],
                  openings=[rp(o['poly']) for o in openings if in_band(o['z0'], o['z1'], e)],
                  doors=[], windows=[], elements=[], backdrop=[])
        for k in by_type.get('IFCDOOR', []):
            if storey_of.get(k) == sk and not is_site(k):
                d = door_like(k, 'IFCDOOR'); d['id'] = uniq(d['id']); lv['doors'].append(d)
        for sk2, el in equipment:
            if sk2 == sk: el['id'] = uniq(el['id']); lv['elements'].append(el)
        for k in by_type.get('IFCWINDOW', []):
            if is_site(k): continue
            d = door_like(k, 'IFCWINDOW')
            if e - 0.5 <= d['z'] < e + 8.5 and (storey_of.get(k) == sk or abs(selev.get(storey_of.get(k), e) - e) < 0.01):
                d['id'] = uniq(d['id']); lv['windows'].append(d)
        out['levels'].append(lv)

    # ---- Attic tab (all attic-type levels together)
    if attics:
        at = dict(id='attic', name='Attic', kind='attic', elevation=selev[attics[0]], rooms=[], walls=[], openings=[], doors=[], windows=[], elements=[],
                  backdrop=[rp(p) for p in house])
        for sk in attics:
            at['rooms'] += rooms_for(sk)
            for sk2, el in equipment:
                if sk2 == sk: el['id'] = uniq(el['id']); at['elements'].append(el)
        out['levels'].append(at)

    out['levels'] = [l for l in out['levels'] if l['rooms'] or l['walls'] or l['elements']]
    json.dump(out, open(dst, 'w'), separators=(',', ':'))
    for l in out['levels']:
        print('%-13s rooms %2d  walls %2d  openings %2d  doors %2d  windows %2d  elements %d' % (
            l['name'], len(l['rooms']), len(l['walls']), len(l['openings']), len(l['doors']), len(l['windows']), len(l['elements'])))
    eq = sum(1 for l in out['levels'] if l['kind'] != 'site' for e in l['elements'])
    print('Fixtures / appliances / equipment found: %d' % eq)

# ------------------------------------------------------------- lot boundary
def lot_outline(by_type):
    """Outer boundary of all model lines (the property line)."""
    segs = []
    for k in by_type.get('IFCANNOTATION', []):
        a = E[k][1]; T = placement(a[5]); rep = R(a[6])
        if not rep: continue
        for sr in rep[1][2]:
            for it in R(sr)[1][3]:
                ti, ai = R(it)
                if ti != 'IFCGEOMETRICCURVESET': continue
                for c in ai[0]:
                    pts = [apply(T, p)[:2] for p in curve_pts(c)]
                    if len(pts) >= 2: segs.append(pts)
    if not segs: return None
    # nodes merged within tolerance; edges keep their polyline
    nodes = []
    def node(p):
        for i, q in enumerate(nodes):
            if math.dist(p, q) < 0.3: return i
        nodes.append(p); return len(nodes)-1
    adj = {}
    for s in segs:
        u, v = node(s[0]), node(s[-1])
        if u == v: continue
        adj.setdefault(u, []).append((v, s)); adj.setdefault(v, []).append((u, s[::-1]))
    start = min(range(len(nodes)), key=lambda i: (nodes[i][0], nodes[i][1]))
    if start not in adj: return None
    # walk the outer face: always take the most clockwise turn
    def heading(a, b): return math.atan2(b[1]-a[1], b[0]-a[0])
    prev_dir = math.pi/2  # arriving "upward" at the left-most node
    cur = start; poly = [nodes[start]]; used = set(); came = None
    for _ in range(500):
        best = None
        for (v, pl) in adj[cur]:
            if came is not None and v == came[0] and len(adj[cur]) > 1 and pl[::-1] == came[1]: continue
            h = heading(pl[0], pl[1])
            turn = (h - (prev_dir + math.pi)) % (2*math.pi)   # angle measured from the reverse of incoming
            key = turn
            if best is None or key < best[0]: best = (key, v, pl)
        if not best: break
        _, v, pl = best
        if (cur, v, tuple(pl[1])) in used: break
        used.add((cur, v, tuple(pl[1])))
        poly += pl[1:]; prev_dir = heading(pl[-2], pl[-1]); came = (cur, pl); cur = v
        if cur == start: break
    return poly[:-1] if cur == start and len(poly) > 3 else None

if __name__ == '__main__':
    if len(sys.argv) != 3: print(__doc__); sys.exit(1)
    main(sys.argv[1], sys.argv[2])
    # Also write the 3D geometry (mesh.json) next to model.json, if ifc_to_mesh.py is present
    try:
        import os, ifc_to_mesh
        mesh = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 'mesh.json')
        print('--- 3D ---'); ifc_to_mesh.main(sys.argv[1], mesh); print('wrote', mesh)
    except ImportError:
        pass
