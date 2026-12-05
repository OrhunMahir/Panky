"""Build the report PDF (A4, ≤ 6 pages) and the pitch deck PDF (16:9, 10 slides) from content.py.

    python3 docs/deliverables/build.py B    # theme B: out/Panky_Report_B_qrbill.pdf, out/Panky_Pitch_B_qrbill.pdf

Needs Google Chrome (headless print to PDF). Panky_Report.pdf and Panky_Pitch.pdf in the repository root are the B
files. Themes A (Elsinore) and C (case file) were the other two designs we chose between.
"""

import subprocess
import sys
from pathlib import Path

from content import report_body, slides

HERE = Path(__file__).parent
OUT = HERE / "out"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

BASE_REPORT = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html, body { margin: 0; }
body { font-size: 9.9pt; line-height: 1.42; }
.page-pad { padding: 12mm 14mm 11mm; -webkit-box-decoration-break: clone; box-decoration-break: clone; background: var(--paper); min-height: 297mm; }
p { margin: 0 0 5pt; } ul { margin: 0 0 5pt; padding-left: 12pt; } li { margin-bottom: 2.5pt; }
code { font-size: 0.92em; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 6pt; font-size: 0.94em; }
th, td { text-align: left; padding: 2.2pt 5pt; vertical-align: top; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7pt; margin-top: 10pt; }
.kpi b { display: block; } .kpi span { display: block; font-weight: 600; } .kpi small { display: block; opacity: .75; }
.pipeline { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4pt; margin: 6pt 0 8pt; }
.step b { display: block; margin-bottom: 2pt; } .step span { display: block; font-size: .88em; }
figure { margin: 4pt 0 6pt; } figcaption { font-size: .86em; opacity: .85; margin-top: 2pt; }
svg.journey { width: 100%; height: auto; display: block; }
.shots2 { display: grid; grid-template-columns: 1fr 1fr; gap: 6pt; } .shots2 img { width: 100%; border: .6pt solid var(--ink); } .shots2 figcaption { grid-column: 1 / 3; }
.faq td:first-child { font-weight: 700; white-space: nowrap; }
svg .grid { stroke: var(--rule); stroke-width: .6; } svg .axis, svg .lab { font-size: 8.5px; fill: var(--muted); }
svg .line { fill: none; stroke: var(--accent); stroke-width: 2; }
svg .pt { fill: var(--accent); } svg .pt.dropped { fill: var(--paper); stroke: var(--muted); stroke-width: 1.3; }
svg .pt.final { fill: var(--accent2); stroke: var(--ink); stroke-width: 1; }
svg .val { font-size: 9px; font-weight: 700; fill: var(--ink); } svg .val.dropped { fill: var(--muted); font-weight: 400; }
.small { font-size: .86em; opacity: .9; }
mark { padding: 0 3pt; }
section { break-inside: auto; } h2 { break-after: avoid; } table, figure, .pipeline { break-inside: avoid; }
.cover { position: relative; } .qr { position: absolute; right: 0; top: 30mm; width: 25mm; text-align: center; }
.qr img { width: 25mm; height: 25mm; display: block; } .qr span { display: block; font-size: 6.5pt; margin-top: 2pt; line-height: 1.2; }
.sub, .meta { max-width: 138mm; }
pre.prompt { font-family: Menlo, monospace; font-size: 7.1pt; line-height: 1.45; white-space: pre-wrap; margin: 4pt 0 7pt;
  padding: 6pt 8pt; break-inside: avoid; }
pre.prompt .who { font-weight: 700; } pre.prompt i { font-family: inherit; opacity: .75; }
figure.pen img { width: 100%; display: block; }
.models td:nth-child(3), .models td:first-child { white-space: nowrap; }
.steps td:nth-child(2), .steps td:nth-child(3), .steps th:nth-child(2), .steps th:nth-child(3) { text-align: right; white-space: nowrap; }
.steps tr:last-child td { font-weight: 700; }
.flow { margin: 4pt 0 6pt; break-inside: avoid; } .fence { position: relative; padding: 12pt 6pt 6pt; }
.fence-label { position: absolute; top: -6pt; left: 8pt; padding: 0 4pt; font-size: 7.4pt; font-weight: 700; }
.fsteps { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4pt; }
.f { padding: 4pt; font-size: .86em; } .f b, .f span { display: block; }
"""

BASE_DECK = """
@page { size: 13.333in 7.5in; margin: 0; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html, body { margin: 0; }
.slide { width: 13.333in; height: 7.5in; padding: 0.7in 0.85in; position: relative; overflow: hidden;
  page-break-after: always; display: flex; flex-direction: column; }
.slide:last-child { page-break-after: auto; }
.slide h2 { margin: 0 0 .35in; }
.cols3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: .35in; }
.cols2 { display: grid; grid-template-columns: 1.2fr 1fr; gap: .5in; align-items: center; flex: 1; }
.cols3 > div b, .cols3 > div span { display: block; }
.pillars { flex: 1; align-content: center; } .pillars span { font-size: 26px !important; line-height: 1.35; }
.s-problem .cols3 { margin-top: .3in; }
.pipeline { display: grid; grid-template-columns: repeat(6, 1fr); gap: 22px; margin: .25in 0; align-items: stretch; counter-reset: st; }
.pipeline .step { position: relative; counter-increment: st; min-height: 3.4in; }
.pipeline .step::before { content: counter(st); display: block; font-size: 44px; font-weight: 700; opacity: .35; margin-bottom: 6px; }
.pipeline .step:not(:last-child)::after { content: "→"; position: absolute; right: -21px; top: 46%; font-size: 22px; opacity: .6; }
.shots { flex: 1; align-content: center; } .split { flex: 1; }
.step b { display: block; margin-bottom: 8px; } .step span { display: block; }
.shots { display: grid; grid-template-columns: 1fr 1fr; gap: .3in; }
.shots img, .split img { width: 100%; display: block; }
figure { margin: 0; } figcaption { margin-top: 10px; font-size: 19px; }
.split { display: grid; grid-template-columns: 1.15fr 1fr; gap: .45in; align-items: center; }
.split ul, .cols2 ul { margin: 0; padding-left: 22px; } .split li, .cols2 li { margin-bottom: 14px; }
table { border-collapse: collapse; width: 100%; } th, td { text-align: left; padding: 7px 10px; }
.foot { margin-top: auto; font-size: 17px; opacity: .8; }
.chartbox { flex: 1; min-height: 0; margin-bottom: .3in; } svg.journey { width: 100%; height: 3.1in; }
svg .grid { stroke: var(--rule); stroke-width: .8; } svg .axis, svg .lab { font-size: 14px; fill: var(--muted); }
svg .line { fill: none; stroke: var(--accent); stroke-width: 3; }
svg .pt { fill: var(--accent); } svg .pt.dropped { fill: var(--paper); stroke: var(--muted); stroke-width: 1.6; }
svg .pt.final { fill: var(--accent2); stroke: var(--ink); stroke-width: 1.5; }
svg .val { font-size: 16px; font-weight: 700; fill: var(--ink); } svg .val.dropped { fill: var(--muted); font-weight: 400; }
.small3 b { font-size: 30px; } .small3 span { font-size: 20px; }
.end b, .end span, .end small { display: block; }
.end b { white-space: nowrap; } .end b img { height: .72em; margin-left: .15em; }
.s-title .paw { position: absolute; right: .85in; top: 2.99in; height: 2.64in; }
.num { display: none; }
.split.wide { grid-template-columns: 1.6fr 1fr; }
table.asked { margin-top: .3in; } table.asked td:first-child { font-weight: 700; white-space: nowrap; width: 3.2in; }
.end .qr { display: flex; gap: 16px; align-items: center; margin-top: 22px; } .end .qr img { width: 1.35in; height: 1.35in; }
.end .qr span { font-size: 15px; }
.msg { font-size: 30px; line-height: 1.25; margin: 0 0 .35in; max-width: 10.5in; }
.slide .fence { position: relative; padding: 26px 16px 14px; margin-top: .1in; }
.slide .fence-label { position: absolute; top: -12px; left: 18px; padding: 0 8px; font-size: 16px; font-weight: 700; }
.slide .fence .pipeline { margin: 0; }
"""

# ---------------------------------------------------------------- theme A: Elsinore (theatre, Hamlet)
A_VARS = """:root { --paper:#f3ecdf; --ink:#1d1a16; --accent:#7a1c1c; --accent2:#c79a3b; --muted:#7c7064; --rule:#d6cab5; }"""
A_REPORT = A_VARS + """
html, body { background: var(--paper); } body { color: var(--ink); font-family: "Iowan Old Style", "Palatino", Georgia, serif; }
.cover { border-top: 5pt double var(--accent); padding-top: 9pt; margin-bottom: 8pt; }
.kicker { font-variant: small-caps; letter-spacing: .14em; color: var(--accent); font-size: 9pt; }
.title { font-family: Didot, "Bodoni 72", serif; font-weight: 400; font-size: 44pt; line-height: 1; margin: 6pt 0 6pt; }
.title .q2 { font-style: italic; color: var(--accent); }
.sub { font-size: 11pt; } .sub em { color: var(--accent); }
.meta { font-size: 8.4pt; color: var(--muted); border-left: 2pt solid var(--accent2); padding-left: 7pt; }
mark { background: var(--accent2); color: var(--paper); }
.kpi { border-top: 1pt solid var(--ink); padding-top: 4pt; }
.kpi b { font-family: Didot, serif; font-size: 23pt; color: var(--accent); font-weight: 400; }
h2 { font-family: Didot, "Bodoni 72", serif; font-weight: 400; font-size: 17pt; margin: 9pt 0 4pt;
  border-bottom: .6pt solid var(--rule); padding-bottom: 2pt; }
h2::before { content: "Act " attr(data-n) " · "; font-variant: small-caps; font-size: 9pt; letter-spacing: .12em; color: var(--accent);
  vertical-align: middle; }
section:nth-of-type(1) h2::before { content: "Act I · "; } section:nth-of-type(2) h2::before { content: "Act II · "; }
section:nth-of-type(3) h2::before { content: "Act III · "; } section:nth-of-type(4) h2::before { content: "Act IV · "; }
section:nth-of-type(5) h2::before { content: "Act V · "; } section:nth-of-type(6) h2::before { content: "Epilogue · "; }
section:nth-of-type(7) h2::before { content: "Aside · "; } section:nth-of-type(8) h2::before { content: "Curtain · "; }
#s1 p:first-of-type::first-letter { font-family: Didot, serif; float: left; font-size: 33pt; line-height: .85; padding: 2pt 4pt 0 0; color: var(--accent); }
.step { border: .7pt solid var(--ink); padding: 5pt; background: #fbf7ef; }
.step.apertus { background: var(--accent); color: var(--paper); border-color: var(--accent); }
.step.human { background: var(--ink); color: var(--paper); }
th { font-variant: small-caps; letter-spacing: .06em; border-bottom: 1pt solid var(--ink); }
td { border-bottom: .4pt solid var(--rule); }
.rules td:first-child { color: var(--accent); font-family: Didot, serif; font-size: 11pt; }
code { font-family: Menlo, monospace; color: var(--accent); }
"""
A_DECK = A_VARS + """
body { font-family: "Iowan Old Style", Palatino, Georgia, serif; color: var(--ink); }
.slide { background: var(--paper); font-size: 25px; }
.slide::after { content: ""; position: absolute; left: .85in; right: .85in; bottom: .38in; border-top: 3px double var(--accent); }
.slide h2 { font-family: Didot, "Bodoni 72", serif; font-weight: 400; font-size: 46px; line-height: 1.05; }
.s-title { background: radial-gradient(ellipse at 50% 35%, #8b2222 0%, #4a0e0e 60%, #240606 100%); color: var(--paper); justify-content: center; text-align: center; }
.s-title::after { display: none; }
.s-title .kicker { font-variant: small-caps; letter-spacing: .25em; color: var(--accent2); font-size: 20px; }
.s-title .title { font-family: Didot, serif; font-weight: 400; font-size: 118px; line-height: .95; margin: 22px 0; }
.s-title .q2 { font-style: italic; color: var(--accent2); }
.s-title .tag { font-size: 25px; } .s-title .tag em { color: var(--accent2); }
.s-title .badge { margin: 18px auto 0; border: 1.5px solid var(--accent2); padding: 8px 22px; font-variant: small-caps; letter-spacing: .1em; font-size: 22px; }
.s-title .badge b { font-family: Didot, serif; font-size: 34px; color: var(--accent2); }
.s-title .team { margin-top: 26px; font-size: 16px; opacity: .8; }
.big { font-family: Didot, serif; font-weight: 400; font-size: 84px; color: var(--accent); line-height: 1; }
.cols3 span { font-size: 24px; margin-top: 10px; }
.lead { margin-top: auto; font-size: 27px; font-style: italic; border-left: 4px solid var(--accent); padding-left: 18px; }
.pillars > div { border-top: 2px solid var(--ink); padding-top: 14px; }
.pillars b { font-family: Didot, serif; font-weight: 400; font-size: 38px; color: var(--accent); }
.pillars span { margin-top: 10px; }
.step { border: 1.5px solid var(--ink); padding: 16px; font-size: 19px; background: #fbf7ef; }
.step b { font-size: 24px; } .step.apertus { background: var(--accent); color: var(--paper); } .step.human { background: var(--ink); color: var(--paper); }
.shots img, .split img { border: 1.5px solid var(--ink); box-shadow: 8px 8px 0 var(--rule); }
th { font-variant: small-caps; border-bottom: 2px solid var(--ink); font-size: 18px; } td { border-bottom: 1px solid var(--rule); font-size: 22px; padding: 7px 10px; }
.small3 > div { border-top: 2px solid var(--ink); padding-top: 8px; } .small3 b { font-family: Didot, serif; color: var(--accent); }
.end b { font-family: Didot, serif; font-size: 80px; font-weight: 400; color: var(--accent); }
.end span { font-size: 28px; font-style: italic; } .end small { margin-top: 18px; font-size: 14px; opacity: .75; }
code { font-family: Menlo, monospace; font-size: .9em; color: var(--accent); }
"""

# ---------------------------------------------------------------- theme B: QR-bill (Swiss typography)
B_VARS = """:root { --paper:#ffffff; --ink:#111111; --accent:#e30613; --accent2:#e30613; --muted:#8a8a8a; --rule:#dcdcdc; }"""
B_REPORT = B_VARS + """
@page { size: A4; margin: 13mm 15mm 15mm;
  @bottom-left { content: "Panky  ·  To pay, or not to pay  ·  Technical report"; font: 6.8pt "Helvetica Neue", Helvetica, sans-serif; color: #888; }
  @bottom-right { content: counter(page) " / " counter(pages); font: 700 6.8pt "Helvetica Neue", Helvetica, sans-serif; color: #e30613; } }
.page-pad { padding: 0; min-height: 0; background: none; }
.qr { top: 27mm; } .qr span { color: #444; }
pre.prompt { background: #f4f4f4; border-left: 3pt solid var(--accent); }
pre.prompt .who { color: var(--accent); text-transform: uppercase; font-size: 6.4pt; letter-spacing: .08em; }
.fence { border: 1.4pt dashed var(--ink); } .fence-label { background: #fff; color: var(--accent); text-transform: uppercase; letter-spacing: .06em; }
.f { border-top: 2.5pt solid var(--ink); background: #f6f6f6; } .f.gpu { border-color: var(--accent); } .f.gpu b { color: var(--accent); }
.f.human { background: var(--ink); color: #fff; }
.steps tr:last-child td { color: var(--accent); }
figure.pen { margin-top: 6pt; display: grid; grid-template-columns: 1.6fr 1fr; gap: 9pt; align-items: start; }
figure.pen img { border: .6pt solid #ccc; } figure.pen figcaption { margin: 0; font-size: 8pt; opacity: 1; }
.pentab { margin: 5pt 0; font-size: 7.8pt; } .pentab td { padding: 1.6pt 3pt; border-bottom: .5pt solid var(--rule); }
.pentab td:last-child { font-weight: 700; text-align: right; } .pentab td.no { color: var(--accent); }
.configs td:first-child, .faq td:first-child { font-weight: 700; }
body { background: var(--paper); color: var(--ink); font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
.cover { position: relative; padding-bottom: 10pt; margin-bottom: 9pt; border-bottom: 1.2pt dashed var(--ink); }
.cover::after { content: "✂"; position: absolute; left: -2pt; bottom: -7.5pt; font-size: 11pt; background: var(--paper); padding-right: 3pt; }
.kicker { font-size: 7.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: .12em; }
.kicker::before { content: ""; display: inline-block; width: 9pt; height: 9pt; margin-right: 6pt; vertical-align: -1.5pt;
  background: linear-gradient(var(--paper), var(--paper)) center/5.4pt 1.6pt no-repeat, linear-gradient(var(--paper), var(--paper)) center/1.6pt 5.4pt no-repeat, var(--accent); }
.title { font-size: 46pt; font-weight: 700; letter-spacing: -.035em; line-height: .95; margin: 8pt 0 7pt; }
.title .q2 { color: var(--accent); }
.sub { font-size: 11pt; max-width: 150mm; } .sub em { font-style: normal; font-weight: 700; }
.meta { font-size: 7.8pt; color: #444; }
mark { background: #ffe14d; }
.kpi { background: #f4f4f4; padding: 6pt 7pt; }
.kpi b { font-size: 25pt; font-weight: 700; letter-spacing: -.03em; color: var(--accent); }
.kpi span { font-size: 8pt; } .kpi small { font-size: 7pt; }
h2 { font-size: 7.5pt; text-transform: uppercase; letter-spacing: .14em; font-weight: 700; margin: 10pt 0 4pt;
  border-top: 1.5pt solid var(--ink); padding-top: 3pt; display: flex; gap: 8pt; }
h2::before { content: "0" attr(data-n); color: var(--accent); }
.step { border-top: 3pt solid var(--ink); padding: 4pt 2pt 0; }
.step.apertus { border-color: var(--accent); } .step.apertus b { color: var(--accent); }
.step.human { border-color: var(--ink); background: var(--ink); color: #fff; padding: 4pt 5pt; }
th { font-size: 7pt; text-transform: uppercase; letter-spacing: .08em; border-bottom: 1.2pt solid var(--ink); }
td { border-bottom: .5pt solid var(--rule); }
.rules td:first-child { color: var(--accent); font-weight: 700; }
code { font-family: Menlo, monospace; background: #f1f1f1; padding: 0 2pt; }
"""
B_DECK = B_VARS + """
.num { display: block; position: absolute; right: .85in; bottom: .42in; font-size: 13px; font-weight: 700; color: #bbb; letter-spacing: .1em; }
.s-deploy .big { font-size: 74px; } .s-deploy .cols3 span { font-size: 20px; }
table.asked td { font-size: 18px; padding: 8px 10px; border-bottom: 1px solid var(--rule); }
table.asked td:nth-child(2) { color: var(--ink) !important; font-weight: 400 !important; }
table.asked tr:first-child td { border-top: 3px solid var(--ink); }
.split ul li { font-size: 24px; }
.slide .fence { border: 2.5px dashed var(--ink); } .slide .fence-label { background: #fff; color: var(--accent); text-transform: uppercase; letter-spacing: .08em; }
.msg { font-weight: 700; } .s-results .small3 b { color: var(--accent); }
.pipeline .step { min-height: 2.9in; }
body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: var(--ink); }
.slide { background: var(--paper); font-size: 25px; }
.slide::before { content: ""; position: absolute; top: .45in; left: .85in; width: 30px; height: 30px;
  background: linear-gradient(#fff,#fff) center/18px 5px no-repeat, linear-gradient(#fff,#fff) center/5px 18px no-repeat, var(--accent); }
.slide::after { content: "✂";
  position: absolute; left: .85in; right: .85in; bottom: .32in; border-top: 1.5px dashed #bbb; color: #999; font-size: 16px; line-height: 0; padding-top: 0; }
.slide h2 { font-size: 50px; font-weight: 700; letter-spacing: -.03em; line-height: 1.02; margin-top: .3in; max-width: 10.5in; }
.s-title { justify-content: flex-end; }
.s-title .kicker { font-size: 16px; font-weight: 700; text-transform: uppercase; letter-spacing: .16em; }
.s-title .title { font-size: 150px; font-weight: 700; letter-spacing: -.05em; line-height: .86; margin: 18px 0 22px; }
.s-title .q2 { color: var(--accent); }
.s-title .tag { font-size: 25px; max-width: 9in; margin: 0; } .s-title .tag em { font-style: normal; font-weight: 700; }
.s-title .badge { position: absolute; top: .55in; right: .85in; background: var(--accent); color: #fff; padding: 18px 24px;
  font-size: 16px; text-transform: uppercase; letter-spacing: .1em; font-weight: 700; text-align: right; }
.s-title .badge b { display: block; font-size: 64px; letter-spacing: -.03em; }
.s-title .team { font-size: 15px; color: #666; margin: 22px 0 .2in; }
.big { font-size: 96px; font-weight: 700; letter-spacing: -.05em; color: var(--accent); line-height: 1; }
.cols3 > div { border-top: 4px solid var(--ink); padding-top: 12px; } .cols3 span { font-size: 24px; margin-top: 10px; }
.lead { margin-top: auto; font-size: 30px; font-weight: 500; letter-spacing: -.01em; max-width: 10in; margin-bottom: .2in; }
.pillars b { font-size: 36px; letter-spacing: -.02em; } .pillars > div:nth-child(1) b { color: var(--accent); }
.pillars span { margin-top: 12px; }
.step { border-top: 6px solid var(--ink); padding-top: 12px; font-size: 19px; }
.step b { font-size: 24px; } .step.apertus { border-color: var(--accent); } .step.apertus b { color: var(--accent); }
.step.human { background: var(--ink); color: #fff; padding: 12px; }
.shots img, .split img { border: 1px solid #ccc; }
th { font-size: 14px; text-transform: uppercase; letter-spacing: .08em; border-bottom: 3px solid var(--ink); }
td { border-bottom: 1px solid var(--rule); font-size: 22px; padding: 7px 10px; } td:nth-child(2) { color: var(--accent); font-weight: 700; }
.small3 b { font-size: 30px; letter-spacing: -.02em; }
.end b { font-size: 110px; letter-spacing: -.05em; color: var(--accent); line-height: 1; }
.end span { font-size: 28px; font-weight: 700; margin-top: 10px; } .end small { margin-top: 20px; font-size: 14px; color: #666; }
code { font-family: Menlo, monospace; background: #f1f1f1; padding: 0 4px; font-size: .9em; }
"""

# ---------------------------------------------------------------- theme C: Case file (forensic, stamps)
C_VARS = """:root { --paper:#efe6d2; --ink:#232019; --accent:#b3261e; --accent2:#2e7d32; --muted:#7d7360; --rule:#cfc2a4; }"""
STAMP = """position: absolute; font-family: "American Typewriter", "Courier New", monospace; font-weight: 700; letter-spacing: .12em;
  border: 3px solid currentColor; padding: 3px 12px; transform: rotate(-9deg); opacity: .82; border-radius: 4px;"""
C_REPORT = C_VARS + """
html, body { background: var(--paper); } body { color: var(--ink); font-family: "Charter", "Iowan Old Style", Georgia, serif; }
.cover { position: relative; border: 1.2pt solid var(--ink); padding: 9pt 10pt; background: #f6efdf; margin-bottom: 8pt; }
.cover::before { content: "CASE No. HA-BSL-2026 / PANKY"; position: absolute; top: -6pt; left: 10pt; background: var(--paper);
  font-family: "American Typewriter", monospace; font-size: 8pt; padding: 0 5pt; letter-spacing: .08em; }
.cover::after { content: "NOT PAY"; """ + STAMP + """ color: var(--accent); top: 22pt; right: 18pt; font-size: 15pt; }
.kicker { font-family: "American Typewriter", monospace; font-size: 8pt; letter-spacing: .06em; color: var(--muted); }
.title { font-family: "American Typewriter", "Courier New", monospace; font-size: 34pt; line-height: 1.02; margin: 6pt 0; font-weight: 700; }
.title .q { position: relative; } .title .q2 { color: var(--accent); }
.sub { font-size: 10.5pt; } .sub em { background: rgba(255,214,0,.45); font-style: normal; }
.meta { font-family: Menlo, monospace; font-size: 7.2pt; color: #4d463a; }
mark { background: rgba(255,214,0,.7); }
.kpi { border: .8pt dashed var(--ink); padding: 5pt 6pt; background: #fbf6ea; }
.kpi b { font-family: "American Typewriter", monospace; font-size: 20pt; color: var(--accent); }
.kpi:nth-child(2) b, .kpi:nth-child(3) b { color: var(--accent2); }
.kpi span { font-size: 8pt; } .kpi small { font-family: Menlo, monospace; font-size: 6.6pt; }
h2 { font-family: "American Typewriter", monospace; font-size: 12pt; margin: 9pt 0 4pt; display: flex; align-items: baseline; gap: 7pt; }
h2::before { content: "EXHIBIT " attr(data-n); font-size: 7pt; letter-spacing: .1em; background: var(--ink); color: var(--paper); padding: 1.5pt 4pt; }
.step { border: .8pt solid var(--ink); padding: 5pt; background: #fbf6ea; position: relative; }
.step.apertus { background: #fff3c4; } .step.human { background: var(--ink); color: var(--paper); }
th { font-family: Menlo, monospace; font-size: 7pt; text-transform: uppercase; border-bottom: 1pt solid var(--ink); background: rgba(0,0,0,.05); }
td { border-bottom: .4pt dashed var(--rule); }
.rules td:nth-child(3) { color: var(--accent); font-weight: 700; } .rules td:nth-child(4) { color: var(--accent2); font-weight: 700; }
code { font-family: Menlo, monospace; font-size: .88em; background: rgba(0,0,0,.06); padding: 0 2pt; }
"""
C_DECK = """:root { --paper:#12151a; --ink:#e9e4d6; --accent:#ff5a4e; --accent2:#4cd07d; --muted:#7f8794; --rule:#2a2f38; }
body { color: var(--ink); } .kicker, .foot, th, figcaption, .team, .end small { font-family: Menlo, monospace; }
.slide { background: var(--paper); font-size: 24px; font-family: "Helvetica Neue", Helvetica, sans-serif;
  background-image: linear-gradient(rgba(255,255,255,.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.025) 1px, transparent 1px);
  background-size: 32px 32px; }
.slide::before { content: "PANKY // CASE FILE"; position: absolute; top: .35in; right: .85in; font-size: 12px; color: var(--muted); letter-spacing: .2em; }
.slide h2 { font-family: "Charter", Georgia, serif; font-size: 48px; font-weight: 700; line-height: 1.05; }
.slide h2::before { content: "> "; color: var(--accent2); font-family: Menlo, monospace; }
.s-title { justify-content: center; }
.s-title .kicker { color: var(--muted); letter-spacing: .14em; font-size: 16px; text-transform: uppercase; }
.s-title .title { font-family: "Charter", Georgia, serif; font-size: 112px; line-height: 1; margin: 18px 0; font-weight: 700; }
.s-title .q { color: var(--accent2); } .s-title .tag, .s-title .tag em { font-family: Menlo, monospace; } .s-title .q2 { color: var(--accent); }
.s-title .tag { font-size: 22px; max-width: 9in; } .s-title .tag em { font-style: normal; color: var(--accent2); }
.s-title .badge { """ + STAMP + """ color: var(--accent2); top: 1.1in; right: 1.1in; font-size: 26px; padding: 10px 20px; }
.s-title .badge b { font-size: 40px; }
.s-title .team { color: var(--muted); font-size: 15px; margin-top: 30px; }
.big { font-family: "Charter", Georgia, serif; font-size: 86px; font-weight: 700; color: var(--accent2); line-height: 1; }
.cols3 > div:nth-child(3) .big { color: var(--accent); }
.cols3 > div { border: 1px solid var(--rule); padding: 20px; background: rgba(255,255,255,.03); } .cols3 span { margin-top: 12px; font-size: 23px; }
.lead { margin-top: auto; font-size: 24px; color: #cfc9b8; }
.pillars b { font-family: "Charter", Georgia, serif; font-size: 34px; color: var(--accent2); }
.pillars > div:nth-child(2) b { color: #ffd84d; } .pillars > div:nth-child(3) b { color: var(--ink); }
.step { border: 1px solid var(--rule); padding: 16px; font-size: 18px; background: rgba(255,255,255,.03); }
.step b { font-size: 23px; color: var(--ink); } .step span { color: #b9b3a3; }
.step.apertus { border-color: var(--accent2); } .step.apertus b { color: var(--accent2); }
.step.human { border-color: #ffd84d; } .step.human b { color: #ffd84d; }
.shots img, .split img { border: 1px solid var(--rule); }
figcaption { color: #b9b3a3; }
th { font-size: 13px; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); border-bottom: 1px solid var(--muted); }
td { border-bottom: 1px solid var(--rule); font-size: 21px; padding: 7px 10px; }
td:nth-child(2) { color: var(--accent); } td:nth-child(3) { color: var(--accent2); }
.small3 b { color: var(--accent2); font-family: "Charter", Georgia, serif; }
.end b { font-family: "Charter", Georgia, serif; font-size: 96px; color: var(--accent2); line-height: 1; }
.end span { font-size: 25px; margin-top: 12px; } .end small { margin-top: 20px; font-size: 13px; color: var(--muted); }
.end { position: relative; } .end::after { content: "PAID"; """ + STAMP + """ color: var(--accent2); top: -10px; right: 0; font-size: 30px; }
code { color: #ffd84d; }
.foot { color: var(--muted); }
"""

THEMES = {
    "A_elsinore": (A_REPORT, A_DECK),
    "B_qrbill": (B_REPORT, B_DECK),
    "C_casefile": (C_REPORT, C_DECK),
}


def page(css: str, body: str, title: str) -> str:
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>{css}</style></head><body>{body}</body></html>'


def pdf(html_path: Path, pdf_path: Path) -> None:
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                    f"--print-to-pdf={pdf_path}", html_path.as_uri()], check=True, capture_output=True)


def main(only: str = "") -> None:
    OUT.mkdir(exist_ok=True)
    for name, (rcss, dcss) in THEMES.items():
        if only and only not in name:
            continue
        r = HERE / f"report_{name}.html"
        r.write_text(page(BASE_REPORT + rcss, f'<div class="page-pad">{report_body()}</div>', "Panky_Report"))
        pdf(r, OUT / f"Panky_Report_{name}.pdf")
        slides_html = "".join(f'<div class="slide s-{k}">{h}<div class="num">{i:02d} / 10</div></div>'
                              for i, (k, h) in enumerate(slides(), 1))
        d = HERE / f"deck_{name}.html"
        d.write_text(page(BASE_DECK + dcss, slides_html, "Panky_Pitch"))
        pdf(d, OUT / f"Panky_Pitch_{name}.pdf")
        print("built", name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
