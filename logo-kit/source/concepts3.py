"""Evidence board: notes pinned to a board, linked by threads - a hand-printed knowledge graph."""

import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lino import *
from concepts2 import scribble
from shapely import affinity

OUT = pathlib.Path(__file__).parent / "out"
TILE = rrect(8, 8, 248, 248, 30)
NOTES = [
    ((24, 30, 94, 96), -8),
    ((124, 22, 198, 84), 6),
    ((190, 104, 238, 158), -5),
    ((32, 132, 104, 200), 5),
    ((122, 150, 212, 228), -4),
]
PINS = [(59, 44), (161, 35), (214, 116), (68, 145), (167, 164)]
EDGES = [(0, 1), (0, 3), (1, 2), (1, 4), (3, 4), (2, 4)]


def board(tile_c, thread_c, seed=71, small=False, tol=0.4):
    notes = None
    cuts = []
    for i, ((x0, y0, x1, y1), r) in enumerate(NOTES):
        n = rrect(x0, y0, x1, y1, 3)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not small and i == 0:  # two plain written lines
            n = n.difference(
                U(
                    taper([(x0 + 12, cy - 4), (x1 - 14, cy - 5)], 3.4, 2.2),
                    taper([(x0 + 12, cy + 10), (x1 - 26, cy + 9)], 3.4, 2.2),
                )
            )
        if not small and i in (3, 4):  # carved scribbles
            lines = U(
                scribble(x0 + 12, x1 - 14, cy + 2, h=4.5, loops=3, w=3.4),
                taper([(x0 + 12, cy + 18), (x1 - 22, cy + 17)], 3.4, 2.2),
            )
            n = n.difference(lines)
        n = affinity.rotate(n, r, origin=(cx, cy))
        notes = n if notes is None else notes.union(n)
    w = 5 if small else 3.6
    threads = U(
        *[stroke([PINS[a], PINS[b]], w * (2.2 if small else 1)) for a, b in EDGES],
        *[circle(x, y, 15 if small else 6.5) for x, y in PINS],
    )
    marks = (
        None
        if small
        else U(taper([(18, 214), (40, 236)], 5, 1), taper([(222, 196), (238, 220)], 5, 1))
    )
    return build(
        TILE,
        notes,
        threads,
        tile_c,
        CREAM,
        thread_c,
        halo=(7 if small else 3.5),
        seed=seed,
        marks=marks,
        tol=tol,
    )


if __name__ == "__main__":
    for name, tc, ac in [
        ("board-cobalt", COBALT, RED),
        ("board-cork", "#B9772E", RED),
        ("board-ink", INK, RED),
    ]:
        c, m = board(tc, ac)
        (OUT / f"{name}.svg").write_text(c)
        (OUT / f"{name}-mono.svg").write_text(m)
        print(name, len(c.encode()))


def board_small(tile_c, thread_c, seed=71, tol=0.4):
    """Simplified drawing for 16-32 px: three big notes, three threads."""
    global NOTES, PINS, EDGES
    keep = NOTES, PINS, EDGES
    NOTES = [((22, 28, 116, 116), -7), ((140, 40, 234, 128), 6), ((70, 140, 172, 232), -4)]
    PINS = [(66, 50), (188, 62), (122, 162)]
    EDGES = [(0, 1), (1, 2), (0, 2)]
    try:
        return board(tile_c, thread_c, seed=seed, small=True, tol=tol)
    finally:
        NOTES, PINS, EDGES = keep


if __name__ == "__main__":
    for name, tc, ac in [
        ("board-cobalt", COBALT, RED),
        ("board-cork", "#B9772E", RED),
        ("board-ink", INK, RED),
    ]:
        c, m = board_small(tc, ac)
        (OUT / f"{name}-16.svg").write_text(c)
