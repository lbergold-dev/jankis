import pathlib, re, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from concepts3 import board, board_small
from lino import COBALT, RED, CREAM, INK, smooth_d
from wordmark import word
from shapely import affinity

K = pathlib.Path(__file__).parent.parent / "kit-board"
P = K / "png"
P.mkdir(parents=True, exist_ok=True)
PAPER = "#EFE6D2"

mark, mono = board(COBALT, RED, tol=0.7)
small, _ = board_small(COBALT, RED, tol=0.6)
(K / "jankis-mark.svg").write_text(mark)
(K / "jankis-mark-mono.svg").write_text(mono)
(K / "jankis-mark-16.svg").write_text(small)
inner = lambda s: re.sub(r"^<svg[^>]*>|</svg>\s*$", "", s.strip())


def fit(g, height, x, y):
    x0, y0, x1, y1 = g.bounds
    k = height / (y1 - y0)
    return affinity.translate(affinity.scale(g, k, k, origin=(0, 0)), x - x0 * k, y - y0 * k), (
        x1 - x0
    ) * k


# horizontal lockup, 120 units high: mark 0..120, cap-high wordmark ~64 units
wm, _ = word("Jankis", size=100, tracking=-10, rough=0.8)
J = wm.bounds
jh = J[3] - J[1]
wmf, ww = fit(wm, 66, 140, 27)
W = round(140 + ww + 6)


def logo(text_fill, mk=mark, style=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 120">{style}<g transform="scale({120 / 256})">{inner(mk)}</g>'
        f'<path class="t" fill="{text_fill}" d="{smooth_d(wmf, prec=1, r=0.8)}"/></svg>\n'
    )


auto = f"<style>@media (prefers-color-scheme:dark){{.t{{fill:{CREAM}}}}}</style>"
(K / "jankis-logo.svg").write_text(logo(INK, style=auto))
(K / "jankis-logo-dark.svg").write_text(logo(CREAM))
(K / "jankis-logo-mono.svg").write_text(logo("currentColor", mk=mono))


def r(svg, w, h, out, bg=None):
    t = pathlib.Path("/tmp/_k.svg")
    t.write_text(svg)
    cmd = ["rsvg-convert", "-w", str(w), "-h", str(h), str(t), "-o", str(out)]
    if bg:
        cmd[1:1] = ["-b", bg]
    subprocess.run(cmd, check=True)


for n in (16, 32, 64, 512):
    r(small if n <= 32 else mark, n, n, P / f"jankis-mark-{n}.png")
r(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><rect width="256" height="256" fill="{PAPER}"/>'
    f'<g transform="translate(18 18) scale(.86)">{inner(mark)}</g></svg>',
    180,
    180,
    P / "jankis-mark-180.png",
)

# social preview 1280x640 on paper
ms = 250
gap = 50
bigw = word("Jankis", size=100, tracking=-10, rough=0.8)[0]
tagw = word("A shared knowledge base for all your AI agents", size=100, rough=0, weight=500)[0]
_, bw0 = fit(bigw, 108, 0, 0)
_, tw0 = fit(tagw, 30, 0, 0)
mx = round((1280 - (ms + gap + max(bw0, tw0))) / 2)
my = (640 - ms) // 2
tx = mx + ms + gap
big, bw = fit(bigw, 108, tx - 4, 232)
tag, tw = fit(tagw, 30, tx, 372)
print("social right edge", tx + tw)
soc = (
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640"><rect width="1280" height="640" fill="{PAPER}"/>'
    f'<g transform="translate({mx} {my}) scale({ms / 256})">{inner(mark)}</g>'
    f'<path fill="{INK}" d="{smooth_d(big, prec=1, r=1.5)}"/><path fill="#4A453C" d="{smooth_d(tag, prec=2, r=0.4)}"/></svg>'
)
(K / "social-preview.svg").write_text(soc)
r(soc, 1280, 640, K / "social-preview.png")
r(soc, 2560, 1280, K / "social-preview@2x.png")
for f in sorted(K.glob("*.svg")):
    print(f.name, f.stat().st_size)
