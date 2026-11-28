"""Tiny linocut toolkit: build shapes with shapely, roughen edges like a hand-cut block, emit small SVG."""

import math, random
from shapely.geometry import Point, Polygon, LineString, MultiPolygon, box
from shapely.ops import unary_union
from shapely import affinity

CREAM = "#F3EAD8"
INK = "#1B1A17"
RED = "#C8372D"
COBALT = "#2B4BA8"
MUSTARD = "#E2A52B"


def circle(x, y, r):
    return Point(x, y).buffer(r, quad_segs=24)


def ellipse(x, y, rx, ry, rot=0):
    e = affinity.scale(Point(0, 0).buffer(1, quad_segs=24), rx, ry)
    return affinity.translate(affinity.rotate(e, rot, origin=(0, 0)), x, y)


def rrect(x0, y0, x1, y1, r, rot=0):
    s = box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=12)
    return affinity.rotate(s, rot, origin="centroid") if rot else s


def stroke(pts, w, cap="round"):
    return LineString(pts).buffer(w / 2, cap_style=cap, join_style="round", quad_segs=12)


def taper(pts, w0, w1, n=40):
    """Tapered stroke (a gouge cut): union of circles along a polyline."""
    ls = LineString(pts)
    L = ls.length
    return unary_union(
        [
            ls.interpolate(L * i / n).buffer((w0 + (w1 - w0) * i / n) / 2, quad_segs=8)
            for i in range(n + 1)
        ]
    )


def poly(pts):
    return Polygon(pts)


def U(*g):
    return unary_union(g)


def _noise(seed):
    rnd = random.Random(seed)
    waves = [(rnd.uniform(0.02, 0.09), rnd.uniform(0, 6.3), rnd.uniform(0.4, 1)) for _ in range(4)]
    return lambda t: sum(a * math.sin(f * t + p) for f, p, a in waves) / 2.2


def roughen(g, amp=1.2, step=2.5, seed=1, simplify=0.45):
    """Displace boundaries along their normals with smooth noise: hand-cut look."""

    def ring(coords, sd):
        ls = LineString(coords)
        L = ls.length
        n = max(12, int(L / step))
        nz = _noise(sd)
        pts = [ls.interpolate(L * i / n) for i in range(n)]
        out = []
        for i, p in enumerate(pts):
            a, b = pts[i - 1], pts[(i + 1) % n]
            dx, dy = b.x - a.x, b.y - a.y
            d = math.hypot(dx, dy) or 1
            k = amp * nz(L * i / n)
            out.append((p.x - dy / d * k, p.y + dx / d * k))
        return out

    polys = g.geoms if isinstance(g, MultiPolygon) else [g]
    res = []
    for j, pg in enumerate(polys):
        ext = ring(pg.exterior.coords, seed + j * 7)
        ints = [ring(r.coords, seed + j * 7 + 3 + k) for k, r in enumerate(pg.interiors)]
        res.append(Polygon(ext, ints).buffer(0))
    return unary_union(res).simplify(simplify)


def path_d(g, scale=1.0):
    polys = g.geoms if hasattr(g, "geoms") else [g]
    out = []
    for pg in polys:
        if pg.is_empty:
            continue
        for r in [pg.exterior, *pg.interiors]:
            c = [(round(x * scale), round(y * scale)) for x, y in list(r.coords)[:-1]]
            dd = []
            prev = None
            for p in c:
                if p != prev:
                    dd.append(p)
                prev = p
            s = "M" + "L".join(f"{x} {y}" for x, y in dd[:1])
            s += "l" + " ".join(f"{x - px} {y - py}" for (px, py), (x, y) in zip(dd, dd[1:])) + "z"
            out.append(s)
    return "".join(out)


def clean(g, min_area=18):
    """Drop specks and pinholes that simplification can leave behind."""
    polys = g.geoms if hasattr(g, "geoms") else [g]
    keep = [
        Polygon(pg.exterior, [r for r in pg.interiors if Polygon(r).area >= min_area])
        for pg in polys
        if pg.area >= min_area
    ]
    return unary_union(keep)


def build(
    tile, figure, accent, tile_c, fig_c, acc_c, halo=5, seed=3, marks=None, tol=0.4, prec=0, r=2.5
):
    """tile = background stamp, figure = cut-out shape in paper color, accent = second print color.
    Returns (color svg, mono svg)."""
    tile_r = roughen(tile, amp=1.8, seed=seed)
    acc_r = roughen(accent.intersection(tile), amp=0.8, step=1.6, seed=seed + 50, simplify=0.2)
    fig_r = (
        roughen(figure, amp=1.2, seed=seed + 20)
        .union(acc_r.buffer(halo, quad_segs=6))
        .intersection(tile_r)
    )
    if marks is not None:
        fig_r = fig_r.union(roughen(marks, amp=0.6, seed=seed + 80).intersection(tile_r.buffer(-6)))
    fig_r = clean(fig_r.simplify(tol))
    acc_r = clean(acc_r.simplify(min(tol, 0.5)))
    tile_r = tile_r.simplify(tol)
    D = lambda g: smooth_d(g, prec=prec, r=r)
    head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
    # colour: layers painted on top of each other, no duplicated edges
    color = (
        head + f'<path fill="{tile_c}" d="{D(tile_r)}"/>'
        f'<path fill="{fig_c}" fill-rule="evenodd" d="{D(fig_r)}"/>'
        f'<path fill="{acc_c}" d="{D(acc_r)}"/></svg>\n'
    )
    # one colour: everything that is not paper is ink, so notes and halos are cut out of the tile
    mono_g = clean(tile_r.difference(fig_r.difference(acc_r)).simplify(tol))
    mono = head + f'<path fill="currentColor" fill-rule="evenodd" d="{D(mono_g)}"/></svg>\n'
    return color, mono


def _fmt(v, prec):
    s = f"{v:.{prec}f}" if prec else str(round(v))
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s.startswith("0."):
        s = s[1:]
    elif s.startswith("-0."):
        s = "-" + s[2:]
    return s or "0"


def smooth_d(g, prec=1, r=3.0):
    """Ring polygons -> smooth path: every vertex becomes a quadratic curve, long edges stay straight
    and only their ends get rounded (radius r), so corners look soft and nothing looks faceted."""
    import math

    polys = g.geoms if hasattr(g, "geoms") else [g]
    out = []

    def num(*vs):
        return " ".join(_fmt(v, prec) for v in vs).replace(" -", "-")

    for pg in polys:
        if pg.is_empty:
            continue
        for ring in [pg.exterior, *pg.interiors]:
            P = list(ring.coords)[:-1]
            n = len(P)
            if n < 3:
                continue

            def toward(a, b, d):
                L = math.dist(a, b)
                t = min(d, L / 2) / L if L else 0
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

            segs = []
            for i in range(n):
                p, prv, nxt = P[i], P[i - 1], P[(i + 1) % n]
                segs.append((toward(p, prv, r), p, toward(p, nxt, r)))
            q = lambda v: round(v * 10**prec) / 10**prec
            cur = (q(segs[0][2][0]), q(segs[0][2][1]))
            s = "M" + num(*cur)
            for a, c, b in segs[1:] + segs[:1]:
                a = (q(a[0]), q(a[1]))
                c = (q(c[0]), q(c[1]))
                b = (q(b[0]), q(b[1]))
                if math.dist(a, cur) > 10**-prec:
                    s += "l" + num(a[0] - cur[0], a[1] - cur[1])
                    cur = a
                s += "q" + num(c[0] - cur[0], c[1] - cur[1], b[0] - cur[0], b[1] - cur[1])
                cur = b
            out.append(s + "z")
    return "".join(out)
