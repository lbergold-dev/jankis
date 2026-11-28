import pathlib, re, base64

K = pathlib.Path(__file__).parent.parent / "kit-board"


def sv(name, **a):
    s = re.sub(r"<style>.*?</style>", "", (K / name).read_text().strip())
    at = " ".join(f'{k}="{v}"' for k, v in a.items())
    return s.replace("<svg ", f"<svg {at} ", 1)


panels = ""
for label, bg, fg, logo in [
    ("Light", "#FAF8F3", "#1B1A17", "jankis-logo.svg"),
    ("Dark", "#15171C", "#F3EAD8", "jankis-logo-dark.svg"),
]:
    cells = "".join(
        f"<figure>{sv('jankis-mark-16.svg' if n <= 32 else 'jankis-mark.svg', width=n, height=n)}<figcaption>{n} px</figcaption></figure>"
        for n in (16, 32, 64, 512)
    )
    panels += f'<div class="panel" style="background:{bg};color:{fg}"><span class="tag">{label}</span><div class="sizes">{cells}</div><div class="lock">{sv(logo, height=84)}</div></div>'
monos = "".join(
    f'<div class="m" style="color:{c};background:{b}">{sv("jankis-mark-mono.svg", width=64, height=64)}{sv("jankis-logo-mono.svg", height=44)}</div>'
    for c, b in [("#1B1A17", "#fff"), ("#fff", "#C8372D"), ("#F3EAD8", "#15171C")]
)
tabs = f'<div class="tabmock"><span class="tab">{sv("jankis-mark-16.svg", width=16, height=16)}<b>Jankis</b></span><span class="tab dim">{sv("jankis-mark-16.svg", width=16, height=16)}<b>Jankis · notes</b></span></div>'
soc = base64.b64encode((K / "social-preview.png").read_bytes()).decode()
t180 = base64.b64encode((K / "png/jankis-mark-180.png").read_bytes()).decode()
html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Jankis — logo kit (board)</title><style>
body{{margin:0;font:15px/1.5 system-ui,sans-serif;background:#EDEAE2;color:#1B1A17}} main{{max-width:1240px;margin:0 auto;padding:40px 24px 80px}}
h1{{font-size:28px;margin:0 0 4px}} h2{{font-size:18px;margin:32px 0 8px}} .lead{{color:#555;margin:0 0 18px}}
.panel{{border-radius:12px;padding:26px;margin-top:12px;position:relative}} .tag{{position:absolute;top:10px;left:14px;font-size:12px;opacity:.6}}
.sizes{{display:flex;align-items:flex-end;gap:40px;flex-wrap:wrap}} figure{{margin:0;display:flex;flex-direction:column;align-items:center;gap:6px}}
figcaption{{font-size:12px;opacity:.6}} .sizes svg[width="512"]{{max-width:60vw;height:auto}} .lock{{margin-top:28px}}
.monos{{display:flex;gap:12px;flex-wrap:wrap}} .m{{display:flex;align-items:center;gap:20px;padding:20px 28px;border-radius:12px}}
.tabmock{{background:#DEE1E6;border-radius:8px;padding:6px 6px 0;display:inline-flex;gap:2px}} .tab{{display:flex;align-items:center;gap:8px;background:#fff;border-radius:8px 8px 0 0;padding:7px 12px;font-size:12px}}
.tab.dim{{background:#35363A;color:#ddd}} img{{max-width:100%;border-radius:12px;display:block}} .row{{display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap}}
</style></head><body><main><h1>Jankis — logo kit</h1><p class="lead">Notes pinned to a board, linked by threads: a hand-printed knowledge graph. 16 and 32 px use the simplified three-note drawing.</p>
{panels}<h2>Single color</h2><div class="monos">{monos}</div><h2>Browser tabs and touch icon</h2><div class="row">{tabs}<img src="data:image/png;base64,{t180}" width="90" alt="180 px touch icon"></div>
<h2>Social preview (1280 × 640)</h2><img src="data:image/png;base64,{soc}" alt="Jankis social preview"></main></body></html>"""
(K / "preview.html").write_text(html)
