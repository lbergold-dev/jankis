"""'Jankis' in Bricolage Grotesque ExtraBold (SIL OFL 1.1), turned into polygons and roughened like a print."""

import io, sys, pathlib
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen
from shapely.geometry import Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lino import roughen, path_d

FONT = "/tmp/fontpkg/brico/package/files/bricolage-grotesque-latin-{w}-normal.woff2"


class FlatPen(BasePen):
    def __init__(self, gs, tf):
        super().__init__(gs)
        self.tf = tf
        self.contours = []
        self.cur = []

    def _moveTo(self, p):
        self.cur = [self.tf(p)]

    def _lineTo(self, p):
        self.cur.append(self.tf(p))

    def _curveToOne(self, p1, p2, p3):
        p0 = self._getCurrentPoint()
        for i in range(1, 17):
            t = i / 16
            u = 1 - t
            self.cur.append(
                self.tf(
                    (
                        u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
                    )
                )
            )

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        for i in range(1, 13):
            t = i / 12
            u = 1 - t
            self.cur.append(
                self.tf(
                    (
                        u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
                    )
                )
            )

    def _closePath(self):
        if len(self.cur) > 2:
            self.contours.append(self.cur)
        self.cur = []

    _endPath = _closePath


def word(text="Jankis", size=100, x=0, y=0, tracking=0, rough=0.7, seed=5, weight=800):
    tt = TTFont(FONT.format(w=weight))
    tt.flavor = None
    b = io.BytesIO()
    tt.save(b)
    data = b.getvalue()
    tt = TTFont(io.BytesIO(data))
    font = hb.Font(hb.Face(data))
    upem = tt["head"].unitsPerEm
    s = size / upem
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True})
    gs = tt.getGlyphSet()
    order = tt.getGlyphOrder()
    cx = 0
    glyphs = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        ox = x + (cx + pos.x_offset) * s
        pen = FlatPen(gs, lambda p, ox=ox: (ox + p[0] * s, y - p[1] * s))
        gs[order[info.codepoint]].draw(pen)

        # Outer contours and counters run in opposite directions; overlapping outers must be unioned.
        def signed(c):
            return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1])) / 2

        cs = [c for c in pen.contours if abs(signed(c)) > 1e-6]
        if cs:
            outer_sign = signed(max(cs, key=lambda c: abs(signed(c)))) > 0
            outer = unary_union([Polygon(c).buffer(0) for c in cs if (signed(c) > 0) == outer_sign])
            holes = unary_union([Polygon(c).buffer(0) for c in cs if (signed(c) > 0) != outer_sign])
            glyphs.append(outer.difference(holes))
        cx += pos.x_advance + tracking
    shape = unary_union(glyphs)
    if rough:
        shape = roughen(shape, amp=rough, step=2, seed=seed, simplify=0.3)
    return shape, cx * s


if __name__ == "__main__":
    g, adv = word(size=100, y=100)
    print(adv, len(path_d(g)))
