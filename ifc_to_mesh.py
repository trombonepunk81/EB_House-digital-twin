#!/usr/bin/env python3
"""Turn a Revit IFC export into mesh.json for the EB House Twin 3D viewer.

Usage:  python3 ifc_to_mesh.py house.ifc mesh.json
Standard-library Python only. Uses the parser and transforms in ifc_to_model.py.

Handles extrusions (with holes), faceted breps, Revit family geometry (mapped
items) and walls clipped to roofs. Window and door openings are cut out of
rectangular walls. Output is grouped into layers (walls, roofs, floors, ...).
"""
import sys, json, math, re
import ifc_to_model as M
from ifc_to_model import R, pt3, dir3, ax3, apply, applyv, mul, placement, profile_loops, norm, cross, dot, cto, IDT

# ------------------------------------------------------------ triangulation
def area2(poly):
    return sum(poly[i][0]*poly[(i+1) % len(poly)][1] - poly[(i+1) % len(poly)][0]*poly[i][1] for i in range(len(poly))) / 2

def _inside_tri(p, a, b, c):
    d1 = (p[0]-b[0])*(a[1]-b[1]) - (a[0]-b[0])*(p[1]-b[1])
    d2 = (p[0]-c[0])*(b[1]-c[1]) - (b[0]-c[0])*(p[1]-c[1])
    d3 = (p[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(p[1]-a[1])
    e = 1e-9          # strictly inside only: points on an edge (bridge duplicates) don't block an ear
    return (d1 > e and d2 > e and d3 > e) or (d1 < -e and d2 < -e and d3 < -e)

def _seg_cross(p1, p2, q1, q2):
    def o(a, b, c): return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    d1, d2, d3, d4 = o(q1, q2, p1), o(q1, q2, p2), o(p1, p2, q1), o(p1, p2, q2)
    return ((d1 > 1e-9 and d2 < -1e-9) or (d1 < -1e-9 and d2 > 1e-9)) and ((d3 > 1e-9 and d4 < -1e-9) or (d3 < -1e-9 and d4 > 1e-9))

def triangulate(outer, holes=()):
    """Ear clipping with hole bridging. Returns triangles as index triples into the merged point list."""
    pts = list(outer)
    if area2(pts) < 0: pts = pts[::-1]
    idx = list(range(len(pts)))
    allp = list(pts)
    for h in sorted([list(h) if area2(h) < 0 else list(h)[::-1] for h in holes if len(h) >= 3], key=lambda h: -max(p[0] for p in h)):
        base = len(allp); allp += h
        mi = max(range(len(h)), key=lambda i: h[i][0]); m = h[mi]
        edges = [(allp[idx[i]], allp[idx[(i+1) % len(idx)]]) for i in range(len(idx))]
        best = None
        hole_edges = [(h[i], h[(i+1) % len(h)]) for i in range(len(h))]
        def through_vertex(p):   # the bridge must not run along an edge or pass through another vertex
            for q in allp:
                if q == m or q == p: continue
                cr = (p[0]-m[0])*(q[1]-m[1]) - (p[1]-m[1])*(q[0]-m[0])
                if abs(cr) < 1e-9 and min(m[0], p[0]) - 1e-9 <= q[0] <= max(m[0], p[0]) + 1e-9 and min(m[1], p[1]) - 1e-9 <= q[1] <= max(m[1], p[1]) + 1e-9:
                    return True
            return False
        for j, vi in enumerate(idx):
            p = allp[vi]
            if any(_seg_cross(m, p, a, b) for a, b in edges + hole_edges) or through_vertex(p): continue
            d = math.dist(m, p)
            if best is None or d < best[0]: best = (d, j)
        if best is None: continue
        j = best[1]
        hole_seq = [base + (mi + k) % len(h) for k in range(len(h))] + [base + mi]
        idx = idx[:j+1] + hole_seq + [idx[j]] + idx[j+1:]
    tris = []; V = idx[:]; guard = 0
    while len(V) > 3 and guard < 10000:
        guard += 1; n = len(V); found = False
        for i in range(n):
            a, b, c = V[(i-1) % n], V[i], V[(i+1) % n]
            A, B, C = allp[a], allp[b], allp[c]
            cr = (B[0]-A[0])*(C[1]-A[1]) - (B[1]-A[1])*(C[0]-A[0])
            if cr <= 1e-12: continue
            ok = True
            for v in V:
                if v in (a, b, c) or allp[v] in (A, B, C): continue
                if _inside_tri(allp[v], A, B, C): ok = False; break
            if ok:
                tris.append((a, b, c)); V.pop(i); found = True; break
        if not found:   # degenerate leftovers: fan them
            for i in range(1, len(V)-1): tris.append((V[0], V[i], V[i+1]))
            V = []
    if len(V) == 3: tris.append(tuple(V))
    return allp, tris

def strip_triangulate(outer, holes=()):
    """Fallback that cannot overlap: cut the region into vertical strips at every vertex x,
    then split each strip into trapezoids between pairs of edge crossings."""
    loops = [list(outer)] + [list(h) for h in holes]
    edges = [(lp[i], lp[(i+1) % len(lp)]) for lp in loops for i in range(len(lp))]
    xs = sorted(set(p[0] for lp in loops for p in lp))
    allp, tris = [], []
    def add(p): allp.append(p); return len(allp) - 1
    for x0, x1 in zip(xs, xs[1:]):
        if x1 - x0 < 1e-9: continue
        xm = (x0 + x1) / 2; hits = []
        for a, b in edges:
            if (a[0] - xm) * (b[0] - xm) < 0:
                y = lambda x: a[1] + (b[1]-a[1]) * (x - a[0]) / (b[0] - a[0])
                hits.append((y(xm), y(x0), y(x1)))
        hits.sort()
        for k in range(0, len(hits) - 1, 2):
            lo, hi = hits[k], hits[k+1]
            A, B, C, D = add((x0, lo[1])), add((x1, lo[2])), add((x1, hi[2])), add((x0, hi[1]))
            tris += [(A, B, C), (A, C, D)]
    return allp, tris

def _tri_area(allp, tris):
    return sum(abs((allp[b][0]-allp[a][0])*(allp[c][1]-allp[a][1]) - (allp[b][1]-allp[a][1])*(allp[c][0]-allp[a][0]))/2 for a, b, c in tris)

def safe_triangulate(outer, holes=()):
    want = abs(area2(outer)) - sum(abs(area2(h)) for h in holes)
    allp, tris = triangulate(outer, holes)
    if want > 1e-9 and abs(_tri_area(allp, tris) - want) > 0.005 * want + 1e-6:
        allp, tris = strip_triangulate(outer, holes)
    return allp, tris

def tri_polygon3d(loops):
    """Triangulate a planar 3D polygon (first loop outer, rest holes)."""
    outer = loops[0]
    if len(outer) < 3: return []
    nx = ny = nz = 0.0
    for i in range(len(outer)):
        a, b = outer[i], outer[(i+1) % len(outer)]
        nx += (a[1]-b[1])*(a[2]+b[2]); ny += (a[2]-b[2])*(a[0]+b[0]); nz += (a[0]-b[0])*(a[1]+b[1])
    ax = max(range(3), key=lambda k: abs((nx, ny, nz)[k]))
    keep = [k for k in range(3) if k != ax]
    to2 = lambda p: (p[keep[0]], p[keep[1]])
    flat = [p for lp in loops for p in lp]
    allp2, tris = safe_triangulate([to2(p) for p in outer], [[to2(p) for p in h] for h in loops[1:]])
    lookup = {}
    for p in flat: lookup.setdefault(to2(p), p)
    n_ = (nx, ny, nz); p0 = outer[0]
    def lift(q):                                       # back to 3D on the face plane
        if q in lookup: return lookup[q]
        r = [0.0, 0.0, 0.0]; r[keep[0]], r[keep[1]] = q
        r[ax] = p0[ax] - sum(n_[k]*(r[k]-p0[k]) for k in keep) / n_[ax]
        return tuple(r)
    return [(lift(allp2[a]), lift(allp2[b]), lift(allp2[c])) for a, b, c in tris]

# ------------------------------------------------------------- solids → tris
def extrusion_tris(loops3, d, depth):
    """loops3: base loops (outer + holes) in world; d: unit dir in world."""
    tris = []
    top = [[(p[0]+d[0]*depth, p[1]+d[1]*depth, p[2]+d[2]*depth) for p in lp] for lp in loops3]
    tris += tri_polygon3d(loops3)
    tris += [(c, b, a) for a, b, c in tri_polygon3d(top)]
    for lp, tp in zip(loops3, top):
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i+1) % n]; c, e = tp[(i+1) % n], tp[i]
            tris += [(a, b, c), (a, c, e)]
    return tris

def profile_all_loops(r):
    t, a = R(r)
    if t == 'IFCARBITRARYPROFILEDEFWITHVOIDS':
        return [M.curve_pts(a[2])] + [M.curve_pts(h) for h in a[3]]
    return profile_loops(r)

def clip_tris(tris, p0, n):
    """Keep the part of each triangle on the side where (x-p0)·n >= 0."""
    out = []
    for tri in tris:
        poly = []
        for i in range(3):
            a, b = tri[i], tri[(i+1) % 3]
            da = dot((a[0]-p0[0], a[1]-p0[1], a[2]-p0[2]), n); db = dot((b[0]-p0[0], b[1]-p0[1], b[2]-p0[2]), n)
            if da >= 0: poly.append(a)
            if (da >= 0) != (db >= 0):
                t = da / (da - db); poly.append(tuple(a[k] + (b[k]-a[k])*t for k in range(3)))
        for i in range(1, len(poly)-1): out.append((poly[0], poly[i], poly[i+1]))
    return out

def halfspace(r, T):
    """Return (point, normal-to-keep) for a half-space solid in world coordinates."""
    t, a = R(r)
    plane = R(a[0])[1]; P = mul(T, ax3(plane[0]))
    p0 = apply(P, (0, 0, 0)); nz = applyv(P, (0, 0, 1))
    flag = a[1]
    # AgreementFlag true: the material of the half-space lies opposite the normal.
    keep = nz if flag in ('T', True) else tuple(-x for x in nz)
    return p0, keep

def wall_cells(ea, T, openings):
    """Rectangular wall extrusion minus rectangular openings, as small boxes."""
    P = mul(T, ax3(ea[1])); d = norm(applyv(P, dir3(ea[2], (0, 0, 1)))); depth = ea[3]
    loops = profile_loops(ea[0])
    if not loops or len(loops[0]) != 4 or abs(d[2]) < 0.99: return None
    base = [apply(P, p) for p in loops[0]]
    e0 = (base[1][0]-base[0][0], base[1][1]-base[0][1]); e1 = (base[2][0]-base[1][0], base[2][1]-base[1][1])
    long_ = e0 if math.hypot(*e0) >= math.hypot(*e1) else e1
    L = math.hypot(*long_); u = (long_[0]/L, long_[1]/L); v = (-u[1], u[0])
    o = base[0]
    U = lambda p: (p[0]-o[0])*u[0] + (p[1]-o[1])*u[1]
    W = lambda p: (p[0]-o[0])*v[0] + (p[1]-o[1])*v[1]
    us = [U(p) for p in base]; ws = [W(p) for p in base]
    u0, u1, w0, w1 = min(us), max(us), min(ws), max(ws)
    z0 = base[0][2]; z1 = z0 + d[2]*depth
    if z1 < z0: z0, z1 = z1, z0
    holes = []
    for op in openings:
        if not op: continue
        ou = [U(p) for p in op]; oz = [p[2] for p in op]
        a_, b_ = max(u0, min(ou)), min(u1, max(ou)); c_, e_ = max(z0, min(oz)), min(z1, max(oz))
        if b_ - a_ > 0.05 and e_ - c_ > 0.05: holes.append((a_, b_, c_, e_))
    if not holes: return None
    ub = sorted(set([u0, u1] + [h[0] for h in holes] + [h[1] for h in holes]))
    zb = sorted(set([z0, z1] + [h[2] for h in holes] + [h[3] for h in holes]))
    W2 = lambda uu, ww, zz: (o[0] + u[0]*uu + v[0]*ww, o[1] + u[1]*uu + v[1]*ww, zz)
    # Kept grid cells -> boundary loops in the wall's (u, z) plane, so each wall
    # face is one polygon (with holes) instead of a patchwork of blocks.
    keep = set()
    for i in range(len(ub)-1):
        for j in range(len(zb)-1):
            cu, cz = (ub[i]+ub[i+1])/2, (zb[j]+zb[j+1])/2
            if not any(h[0] < cu < h[1] and h[2] < cz < h[3] for h in holes): keep.add((i, j))
    edges = {}
    for (i, j) in keep:
        cyc = [(i, j), (i+1, j), (i+1, j+1), (i, j+1)]
        for k in range(4):
            a_, b_ = cyc[k], cyc[(k+1) % 4]
            if (b_, a_) in edges: del edges[(b_, a_)]
            else: edges[(a_, b_)] = True
    nxt = {}
    for a_, b_ in edges: nxt.setdefault(a_, []).append(b_)
    loops = []
    while nxt:
        start = next(iter(nxt)); loop = [start]; cur = start
        while True:
            outs = nxt.get(cur)
            if not outs: break
            n_ = outs.pop()
            if not outs: del nxt[cur]
            if n_ == start: break
            loop.append(n_); cur = n_
        loops.append([(ub[i], zb[j]) for i, j in loop])
    tris = []
    for (i, j) in keep:            # front and back faces from the grid: neighbours share whole edges, so no seams show
        q = [(ub[i], zb[j]), (ub[i+1], zb[j]), (ub[i+1], zb[j+1]), (ub[i], zb[j+1])]
        for w, flip in ((w0, False), (w1, True)):
            A, B, C, D = [W2(x, w, z) for x, z in q]
            tris += [(A, C, B), (A, D, C)] if flip else [(A, B, C), (A, C, D)]
    for lp in loops:                                    # ends, top, bottom and the opening reveals
        for k in range(len(lp)):
            (ua, za), (ub_, zb_) = lp[k], lp[(k+1) % len(lp)]
            A, B = W2(ua, w0, za), W2(ub_, w0, zb_); C, D = W2(ub_, w1, zb_), W2(ua, w1, za)
            tris += [(A, B, C), (A, C, D)]
    return tris

def item_tris(item, T, openings=None, depth=0):
    if depth > 8: return []
    t, a = R(item)
    if t == 'IFCEXTRUDEDAREASOLID':
        if openings:
            cells = wall_cells(a, T, openings)
            if cells is not None: return cells
        P = mul(T, ax3(a[1])); d = norm(applyv(P, dir3(a[2], (0, 0, 1))))
        loops = [[apply(P, p) for p in lp] for lp in profile_all_loops(a[0]) if len(lp) >= 3]
        if not loops: return []
        # drop closing duplicates
        loops = [lp[:-1] if math.dist(lp[0], lp[-1]) < 1e-6 else lp for lp in loops]
        return extrusion_tris(loops, d, a[3])
    if t in ('IFCFACETEDBREP', 'IFCFACETEDBREPWITHVOIDS'):
        out = []
        for f in R(a[0])[1][0]:
            loops = []
            for bd in R(f)[1][0]:
                bd_t, bd_a = R(bd)
                lp = R(bd_a[0])
                if lp[0] != 'IFCPOLYLOOP': continue
                pts = [apply(T, pt3(p)) for p in lp[1][0]]
                if bd_a[1] in ('F', False): pts = pts[::-1]
                if bd_t == 'IFCFACEOUTERBOUND': loops.insert(0, pts)
                else: loops.append(pts)
            if loops: out += tri_polygon3d(loops)
        return out
    if t in ('IFCFACEBASEDSURFACEMODEL', 'IFCSHELLBASEDSURFACEMODEL'):
        out = []
        for sh in a[0]:                       # connected face sets / open or closed shells
            for f in R(sh)[1][0]:
                loops = []
                for bd in R(f)[1][0]:
                    bd_t, bd_a = R(bd); lp = R(bd_a[0])
                    if lp[0] != 'IFCPOLYLOOP': continue
                    pts = [apply(T, pt3(p)) for p in lp[1][0]]
                    if bd_a[1] in ('F', False): pts = pts[::-1]
                    if bd_t == 'IFCFACEOUTERBOUND': loops.insert(0, pts)
                    else: loops.append(pts)
                if loops: out += tri_polygon3d(loops)
        return out
    if t == 'IFCMAPPEDITEM':
        src = R(a[0])[1]
        Mx = mul(mul(T, cto(a[1])), ax3(src[0]) if R(src[0])[0] == 'IFCAXIS2PLACEMENT3D' else IDT)
        out = []
        for it in R(src[1])[1][3]: out += item_tris(it, Mx, openings, depth+1)
        return out
    if t in ('IFCBOOLEANCLIPPINGRESULT', 'IFCBOOLEANRESULT'):
        tris = item_tris(a[1], T, openings, depth+1)
        if a[0] == 'DIFFERENCE' and R(a[2])[0] in ('IFCHALFSPACESOLID', 'IFCPOLYGONALBOUNDEDHALFSPACE'):
            p0, n = halfspace(a[2], T); tris = clip_tris(tris, p0, n)
        return tris
    return []

def product_tris(prod, openings=None):
    T = placement(prod[5]); out = []
    for it in M.body_items(prod):
        try: out += item_tris(it, T, openings)
        except Exception as e: pass
    return out

# --------------------------------------------------------------------- main
LAYERS = [  # name, color, opacity, visible by default
    ('Ground', '#9DB58C', 1.0, True), ('Paving', '#BDBAB2', 1.0, True), ('Fence', '#8B5A2B', 1.0, True),
    ('Walls', '#E9E5DC', 1.0, True), ('Roofs', '#5C6269', 1.0, True), ('Floors', '#CFC7B8', 1.0, True),
    ('Ceilings', '#F3F2EE', 1.0, False), ('Windows', '#7FA6C8', 0.75, True), ('Doors', '#A8743F', 1.0, True),
    ('Stairs', '#B79C7A', 1.0, True), ('Equipment', '#D9602A', 1.0, True)]

MAX_TRIS = 12000
def simplify(tris, limit=MAX_TRIS):
    """Vertex clustering: merge corners that share a grid cell into their average point, then drop
    triangles that collapse or repeat. The grid grows until the object fits the limit (from 1/2 inch)."""
    cell = 0.04
    while True:
        acc = {}
        for tri in tris:
            for p in tri:
                q = (round(p[0] / cell), round(p[1] / cell), round(p[2] / cell))
                s_ = acc.get(q)
                if s_ is None: acc[q] = [p[0], p[1], p[2], 1]
                else: s_[0] += p[0]; s_[1] += p[1]; s_[2] += p[2]; s_[3] += 1
        out, seen = [], set()
        for tri in tris:
            q = tuple((round(p[0] / cell), round(p[1] / cell), round(p[2] / cell)) for p in tri)
            if q[0] == q[1] or q[1] == q[2] or q[0] == q[2]: continue
            key = tuple(sorted(q))
            if key in seen: continue
            seen.add(key); out.append(tuple((acc[c][0] / acc[c][3], acc[c][1] / acc[c][3], acc[c][2] / acc[c][3]) for c in q))
        if len(out) <= limit or cell > 1: return out
        cell *= 1.25

def main(src, dst):
    M.E = M.load(src); E = M.E
    by = {}
    for k, (t, a) in E.items(): by.setdefault(t, []).append(k)
    groups = {name: [] for name, *_ in LAYERS}      # layer -> [(app id or None, triangles)]
    nested = M.nested_parts(by)                     # parts nested in a family select as their host

    # "EBTwin:" Comments tags (present when the export includes Revit property sets)
    comments = {}
    for k in by.get('IFCRELDEFINESBYPROPERTIES', []):
        a = E[k][1]; ps = R(a[5])
        if ps[0] != 'IFCPROPERTYSET': continue
        for pr in ps[1][4]:
            p = R(pr)
            if p[0] == 'IFCPROPERTYSINGLEVALUE' and p[1][0] == 'Comments' and p[1][2]:
                for o in a[4]: comments[o[1]] = str(p[1][2][2][0])
    def tag(k):
        c = comments.get(k, ''); return c.split(':', 1)[1].strip() if c.startswith('EBTwin:') else None

    # openings per host
    void_of = {}
    for k in by.get('IFCRELVOIDSELEMENT', []):
        a = E[k][1]; void_of.setdefault(a[4][1], []).append(a[5][1])
    def opening_pts(ok):
        a = E[ok][1]; T = placement(a[5]); pts = []
        for it in M.body_items(a): pts += M.item_points(it, T)
        return pts

    roof_of_part = {}
    for k in by.get('IFCROOF', []):
        for rk in by.get('IFCRELAGGREGATES', []):
            if E[rk][1][4][1] == k:
                for c in E[rk][1][5]: roof_of_part[c[1]] = k

    def name_of(k):
        a = E[k][1]; return ' '.join(x for x in (a[2], a[4] if len(a) > 4 else None) if isinstance(x, str))

    # The shed's footprint decides which low roofs, doors and windows belong to the shed
    shed_box = None
    for k in by.get('IFCSLAB', []):
        if tag(k) == 'Shed floor' or 'Shed floor' in name_of(k):
            polys, _ = M.footprint_and_z(E[k][1])
            if polys:
                xs = [p[0] for p in polys[0]]; ys = [p[1] for p in polys[0]]
                shed_box = (min(xs)-1.5, max(xs)+1.5, min(ys)-1.5, max(ys)+1.5)
    def in_shed(x, y): return bool(shed_box) and shed_box[0] <= x <= shed_box[1] and shed_box[2] <= y <= shed_box[3]

    def add(layer, ident, tris):
        if tris: groups[layer].append((ident, tris))

    for k in by.get('IFCWALLSTANDARDCASE', []) + by.get('IFCWALL', []):
        n = name_of(k); t = tag(k) or ''; a = E[k][1]
        tris = product_tris(a, [opening_pts(o) for o in void_of.get(k, [])])
        if 'Fence Gate' in n or 'gate (' in t:
            polys, _ = M.footprint_and_z(a); poly = polys[0] if polys else [(0, 0), (0, 0)]
            L = max(math.dist(poly[i], poly[(i+1) % len(poly)]) for i in range(len(poly)))
            add('Fence', 'el:' + (t if 'gate (' in t else ('Double gate (10ft)' if L > 7 else 'Single gate (4ft)')), tris)
        elif 'Fence' in n or t.startswith('Fence'): add('Fence', 'el:Fence', tris)
        elif 'Shed Wall' in n or t.startswith('Shed wall'): add('Walls', 'zone:Shed', tris)
        else: add('Walls', None, tris)
    for k in by.get('IFCSLAB', []):
        n = name_of(k); a = E[k][1]; t = tag(k) or ''
        tris = product_tris(a, [opening_pts(o) for o in void_of.get(k, [])] or None)
        if k in roof_of_part or (len(a) > 8 and a[8] == 'ROOF'):
            pts = [p for tri in tris for p in tri]
            if not pts: continue
            zmax = max(p[2] for p in pts); cx = sum(p[0] for p in pts)/len(pts); cy = sum(p[1] for p in pts)/len(pts)
            ident = 'zone:House' if zmax >= 13 else ('zone:Shed' if in_shed(cx, cy) else 'zone:Front porch')
            add('Roofs', ident, tris)
        elif 'Driveway' in n or t == 'Driveway': add('Paving', 'zone:Driveway', tris)
        elif 'Porch slab' in n or t == 'Front porch floor': add('Paving', 'zone:Front porch', tris)
        elif 'Shed floor' in n or t == 'Shed floor': add('Floors', 'zone:Shed', tris)
        else: add('Floors', None, tris)
    for k in by.get('IFCROOF', []): add('Roofs', 'zone:House', product_tris(E[k][1]))
    for k in by.get('IFCCOVERING', []): add('Ceilings', None, product_tris(E[k][1]))
    for cls, layer in (('IFCWINDOW', 'Windows'), ('IFCDOOR', 'Doors')):
        for k in by.get(cls, []): add(layer, E[k][1][0], product_tris(E[k][1]))
    for cls in ('IFCSTAIR', 'IFCSTAIRFLIGHT', 'IFCMEMBER', 'IFCRAILING'):
        for k in by.get(cls, []): add('Stairs', None, product_tris(E[k][1]))
    for cls in M.EQUIP_CLASSES:
        for k in by.get(cls, []):
            n = name_of(k)
            if re.search(r'muntin|trim-', n, re.I): add('Windows', None, product_tris(E[k][1]))
            elif n.startswith('Chimney') or tag(k) == 'Chimney': add('Walls', 'el:Chimney', product_tris(E[k][1]))
            elif not re.search(r'model text|^text', n, re.I): add('Equipment', nested.get(E[k][1][0], E[k][1][0]), product_tris(E[k][1]))

    lot = M.lot_outline(by)
    if lot:
        allp, tris = safe_triangulate([tuple(p) for p in lot])
        add('Ground', 'zone:Yard', [((allp[a][0], allp[a][1], -0.05), (allp[b][0], allp[b][1], -0.05), (allp[c][0], allp[c][1], -0.05)) for a, b, c in tris])

    out = {'source': re.sub(r'^[0-9a-f]{8}-', '', src.replace('\\', '/').split('/')[-1]), 'units': 'ft', 'layers': []}
    total = 0
    for name, color, op, vis in LAYERS:
        items = groups[name]
        if not items: continue
        # selectable pieces first so their triangle ranges are contiguous per id
        by_id = {}
        for ident, tris in items: by_id.setdefault(ident, []).extend(tris)
        for ident in list(by_id):                   # very detailed objects (cars) are simplified to keep phones fast
            if ident is not None and len(by_id[ident]) > MAX_TRIS:
                before = len(by_id[ident]); by_id[ident] = simplify(by_id[ident])
                print('  simplified %s: %d -> %d triangles' % (ident, before, len(by_id[ident])))
        flat = []; parts = []; n_ = 0
        for ident, tris in sorted(by_id.items(), key=lambda kv: (kv[0] is None, str(kv[0]))):
            if ident is not None: parts.append([ident, n_, len(tris)])
            for tri in tris:
                for p in tri: flat += [round(p[0], 2), round(p[1], 2), round(p[2], 2)]
            n_ += len(tris)
        out['layers'].append(dict(name=name, color=color, opacity=op, visible=vis, positions=flat, parts=parts))
        total += n_
        print('%-10s %6d triangles, %3d selectable' % (name, n_, len(parts)))
    print('total      %6d triangles' % total)
    json.dump(out, open(dst, 'w'), separators=(',', ':'))

if __name__ == '__main__':
    if len(sys.argv) != 3: print(__doc__); sys.exit(1)
    main(sys.argv[1], sys.argv[2])
