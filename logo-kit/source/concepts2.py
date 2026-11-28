"""Film-wink concepts in the linocut style: notes on the hand, a captioned photo, notes numbered backwards."""

import math, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lino import *
from shapely import affinity
from wordmark import word

OUT = pathlib.Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)
TILE = rrect(8, 8, 248, 248, 30)


def scribble(x0, x1, y, h=7, loops=6, w=3.6):
    """Illegible cursive: a prolate cycloid, i.e. a row of handwritten loops."""
    pts = []
    n = 160
    T = loops * 2 * math.pi
    a = (x1 - x0) / T * 1.0
    b = a * 1.7
    for i in range(n + 1):
        t = T * i / n
        hh = h * (1 + 0.55 * math.sin(t * 0.61 + x0) * math.sin(t * 0.23))
        pts.append((x0 + a * t - b * math.sin(t), y - hh * math.cos(t) + 1.5 * math.sin(t / 3)))
    return taper(pts, w, w * 0.7, 120)


def raven_shape():
    body = ellipse(116, 152, 64, 44, -22)
    neck = circle(160, 118, 32)
    head = circle(178, 94, 30)
    beak = poly([(194, 76), (244, 96), (238, 104), (200, 118)])
    tail = poly([(70, 160), (24, 206), (36, 220), (92, 186)])
    legs = U(
        stroke([(118, 186), (110, 226)], 8),
        stroke([(140, 184), (148, 226)], 8),
        stroke([(96, 228), (122, 228)], 7),
        stroke([(136, 228), (162, 228)], 7),
    )
    cuts = U(
        circle(182, 90, 6.5),
        taper([(86, 140), (120, 128), (156, 122)], 9, 3),
        taper([(80, 158), (116, 148), (150, 144)], 9, 3),
        taper([(78, 176), (110, 168), (140, 166)], 8, 3),
    )
    return U(body, neck, head, beak, tail, legs).difference(cuts)


def hand_note():
    # Notes written on the palm.
    palm = rrect(70, 118, 180, 220, 32)
    fingers = U(
        rrect(74, 52, 100, 150, 13),
        rrect(105, 38, 131, 150, 13),
        rrect(136, 48, 162, 150, 13),
        rrect(166, 78, 188, 150, 11, rot=6),
    )
    thumb = stroke([(86, 190), (52, 150), (40, 124)], 28)
    wrist = rrect(92, 200, 160, 270, 4)
    fig = U(palm, fingers, thumb, wrist).difference(
        U(
            stroke([(110, 72), (124, 72)], 3.5),
            stroke([(141, 80), (155, 80)], 3.5),
            stroke([(96, 212), (156, 212)], 4),
        )
    )
    ink = U(
        scribble(92, 162, 146, h=7, loops=5),
        scribble(92, 150, 170, h=7, loops=4),
        taper([(90, 188), (130, 184), (166, 186)], 4.5, 2.5),
    )
    marks = U(
        taper([(204, 30), (234, 44)], 6, 1),
        taper([(214, 54), (234, 60)], 4, 1),
        taper([(22, 200), (48, 222)], 6, 1),
        taper([(196, 222), (226, 204)], 6, 1),
    )
    return build(TILE, fig, ink, RED, CREAM, INK, halo=3, seed=41, marks=marks)


def photo():
    # A snapshot with even borders (deliberately NOT the instant-photo shape) and a scribbled caption.
    frame = rrect(40, 40, 216, 216, 4)
    pic = rrect(54, 54, 202, 202, 2)
    bird = affinity.translate(affinity.scale(raven_shape(), 0.56, 0.56, origin=(0, 0)), 62, 34)
    caption = scribble(72, 150, 188, h=4.5, loops=5, w=3.2)
    cream = U(frame, bird, caption)
    ink = pic.difference(U(bird, caption).buffer(0))
    rot = lambda g: affinity.rotate(g, -7, origin=(128, 128))
    pin = circle(128, 44, 7)
    marks = U(
        taper([(22, 226), (54, 236)], 6, 1),
        taper([(204, 230), (232, 214)], 6, 1),
        taper([(218, 30), (236, 48)], 5, 1),
    )
    return build(
        TILE, rot(cream), U(rot(ink), pin), COBALT, CREAM, INK, halo=0.01, seed=51, marks=marks
    )


def backwards():
    # Three linked notes numbered 3 → 2 → 1: a story told backwards.
    def num(ch, cx, cy, h=48):
        g, _ = word(ch, size=100, rough=0)
        x0, y0, x1, y1 = g.bounds
        k = h / (y1 - y0)
        g = affinity.scale(g, k, k, origin=(0, 0))
        x0, y0, x1, y1 = g.bounds
        return affinity.translate(g, cx - (x0 + x1) / 2, cy - (y0 + y1) / 2)

    cards = [((54, 146), -7, "3"), ((128, 152), 4, "2"), ((202, 146), -5, "1")]
    fig = None
    for (cx, cy), r, ch in cards:
        c = rrect(cx - 32, cy - 36, cx + 32, cy + 36, 5)
        c = affinity.rotate(c.difference(num(ch, cx, cy + 6, 44)), r, origin=(cx, cy))
        fig = c if fig is None else fig.union(c)
    line = [(0, 96), (54, 109), (128, 115), (202, 109), (256, 96)]
    string = U(
        stroke(line, 4),
        *[rrect(x - 5, y - 12, x + 5, y + 14, 2) for x, y in [(54, 109), (128, 115), (202, 109)]],
    )
    marks = U(
        taper([(24, 200), (56, 226)], 6, 1),
        taper([(30, 222), (48, 236)], 4, 1),
        taper([(200, 30), (232, 44)], 6, 1),
    )
    return build(TILE, fig, string, INK, CREAM, RED, halo=3, seed=61, marks=marks)


if __name__ == "__main__":
    for name, fn in [("hand-note", hand_note), ("photo", photo), ("backwards", backwards)]:
        c, m = fn()
        (OUT / f"{name}.svg").write_text(c)
        (OUT / f"{name}-mono.svg").write_text(m)
        print(name, len(c.encode()), len(m.encode()))
