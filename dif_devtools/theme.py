"""
The DIF design system as a report needs it: tokens from ds-tokens.css, and its fonts embedded so the file
opens the same anywhere with no network. Chart order follows the logo: coral, charcoal, grey, teal, coral tint.
"""
import base64
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "assets", "fonts")

CORAL, CHARCOAL, GREY, TEAL, CORAL_TINT = "#E07A5F", "#2D3142", "#8C8E97", "#3D5A80", "#F2A98F"
SERIES = (CORAL, CHARCOAL, GREY, TEAL, CORAL_TINT)
OTHER_COLOR, UNOWNED_COLOR = "#D4C7A8", "#5A5A5A"
CLOUDS = {"AWS": "#FF9900", "Amazon Web Services": "#FF9900", "Microsoft": "#0078D4", "Azure": "#0078D4",
          "Google Cloud": "#4285F4", "GCP": "#4285F4"}


def _font(name: str) -> str:
    with open(os.path.join(FONTS, name), "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def font_faces() -> str:
    faces = (("DM Sans", "dm-sans.woff2", "400 700"), ("Newsreader", "newsreader.woff2", "400 500"),
             ("JetBrains Mono", "jetbrains-mono.woff2", "400 500"))
    return "".join(f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:normal;"
                   f"src:url(data:font/woff2;base64,{_font(file)}) format('woff2')}}"
                   for family, file, weight in faces)


CSS = """
:root{--cream:#FAF6F1;--paper:#FFFFFF;--border:#E8DFD0;--border-strong:#D4C7A8;--text:#2D3142;--text-2:#5A5A5A;--text-3:#8C8E97;
--coral:#E07A5F;--coral-soft:rgba(224,122,95,.10);--teal:#3D5A80;--teal-soft:rgba(61,90,128,.08);--bg-deep:#1E2334;
--green:#27AE60;--green-soft:rgba(39,174,96,.10);--amber:#D4A24E;--red:#E74C3C;
--font-ui:'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
--font-serif:'Newsreader',Georgia,'Times New Roman',serif;--font-mono:'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace;
--r-sm:6px;--r-md:10px;--r-lg:14px;--r-pill:999px}
*{box-sizing:border-box}
body{margin:0;background:var(--cream);color:var(--text);font:400 15px/1.55 var(--font-ui);-webkit-font-smoothing:antialiased}
.topbar{height:52px;background:var(--text);display:flex;align-items:center;gap:14px;padding:0 20px;color:#fff}
.topbar-divider{width:1px;height:20px;background:rgba(255,255,255,.14)}
.topbar-section{font:500 11px var(--font-mono);letter-spacing:.08em;text-transform:uppercase;color:rgba(255,255,255,.62)}
.topbar-spacer{flex:1}
.logo-tile{--tile-size:30px;width:var(--tile-size);height:var(--tile-size);border-radius:8px;background:var(--bg-deep);position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden;flex-shrink:0}
.glyphs{font:700 13px/1 var(--font-ui);letter-spacing:-.06em;transform:translateY(-2px);display:flex;align-items:baseline}
.g-d{color:var(--coral)}.g-i{color:#fff}.g-f{color:var(--text-3)}
.logo-tile::after{content:'';position:absolute;left:18%;right:18%;bottom:17%;height:2px;border-radius:2px;background:var(--coral)}
.logo-word{font:700 16px/1 var(--font-ui);letter-spacing:-.03em;white-space:nowrap}
.logo-word .drop{color:var(--coral)}.logo-word .in{color:#fff}.logo-word .finops{color:var(--text-3)}
main{max-width:860px;margin:0 auto;padding:28px 20px 40px}
h1{font:500 30px/1.2 var(--font-serif);letter-spacing:-.015em;margin:0 0 4px}
.lede{font:400 19px/1.45 var(--font-serif);margin:10px 0 20px;color:var(--text)}
.as-of{font:500 11px var(--font-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--text-3)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0 0 18px}
.stat{background:var(--paper);border:1px solid var(--border);border-radius:var(--r-md);padding:12px 14px}
.stat .k{font:500 10.5px var(--font-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--text-3)}
.stat .v{font:500 25px/1.2 var(--font-serif);letter-spacing:-.01em;margin-top:4px;font-variant-numeric:tabular-nums}
.stat .d{font-size:12.5px;color:var(--text-2);margin-top:1px}
.chart-card{background:var(--paper);border:1px solid var(--border);border-radius:var(--r-lg);padding:20px 22px;margin:0 0 16px;break-inside:avoid}
.chart-card h4{font:500 18px/1.3 var(--font-serif);letter-spacing:-.01em;margin:0 0 2px}
.chart-card .sub{font:400 11px var(--font-mono);color:var(--text-3);letter-spacing:.05em;text-transform:uppercase;margin-bottom:6px}
.chart-card .say{font-size:14px;color:var(--text-2);margin:0 0 10px}
.chart-legend{display:flex;gap:6px 16px;flex-wrap:wrap;margin-top:10px;padding-top:10px;border-top:1px solid var(--border);font:400 11px var(--font-mono);color:var(--text-2)}
.chart-legend .key{display:inline-flex;align-items:center;gap:6px}.chart-legend .dot{width:10px;height:10px;border-radius:2px;display:inline-block}
svg{width:100%;height:auto;display:block}
.grid{stroke:var(--border);stroke-width:1}.tick{fill:var(--text-3);font:400 10.5px var(--font-mono)}
.peak{fill:var(--text);font:500 11px var(--font-mono)}.end{fill:var(--text);font:500 10.5px var(--font-ui)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{text-align:left;font:500 10.5px var(--font-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--text-3);border-bottom:1px solid var(--border);padding:4px 10px 6px 0}
td{border-bottom:1px solid var(--border);padding:7px 10px 7px 0;vertical-align:top}tr:last-child td{border-bottom:0}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.why{color:var(--text-2);font-size:12.5px}.none{color:var(--text-3)}
.why-button{display:none;margin-left:6px;border:1px solid var(--border-strong);background:var(--paper);color:var(--text);border-radius:var(--r-pill);padding:1px 9px;font:600 11px var(--font-ui);cursor:pointer}
.why-button:hover{border-color:var(--coral);color:#B4553D}.in-editor .why-button{display:inline-block}
.badge{display:inline-flex;padding:2px 9px;border-radius:var(--r-pill);font:700 10px var(--font-mono);letter-spacing:.06em;text-transform:uppercase;white-space:nowrap}
.b-coral{background:var(--coral-soft);color:#B4553D}.b-teal{background:var(--teal-soft);color:var(--teal)}.b-green{background:var(--green-soft);color:#1E8449}.b-grey{background:#F1EEE8;color:var(--text-2)}
.note{font-size:12.5px;color:var(--text-2);margin:8px 0 0}
footer{font-size:12.5px;color:var(--text-2);padding:14px 2px 0;border-top:1px solid var(--border-strong);margin-top:6px}
footer .ok{color:#1E8449;font-weight:600}footer .bad{color:var(--red);font-weight:600}
@page{margin:12mm}
@media (max-width:640px){.stats{grid-template-columns:repeat(2,1fr)}main{padding:20px 16px}}
@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}body{background:#fff}main{max-width:none;padding:12px 0}.stats{gap:8px}.topbar{border-radius:8px}}
"""


def stylesheet() -> str:
    return font_faces() + CSS
