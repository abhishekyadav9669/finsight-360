"""Produce a self-contained, aggregate-only report from local manifests."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
def read(name):
    return json.loads((root/"data/manifests"/(name+".json")).read_text())

cc,bm,demo = map(read,("UCI-CC","UCI-BM","demo"))


def study(source, label, title, positive, note):
    pct = source["positive_percent"]
    return f"""<article><small>{label}</small><h2>{title}</h2>
    <strong>{pct:.2f}%</strong>
    <div class="track"><div style="width:{pct}%"></div></div>
    <p><b>{source['counts'][positive]:,}</b> of {source['rows']:,} records · {source['columns']} columns</p>
    <p>{note}</p><a href="https://doi.org/{source['doi']}">{source['authors']} ↗</a></article>"""


bank = "".join(f'<tr><td>{label}</td><td>{n:,}</td><td>{100*n/bm["rows"]:.1f}%</td></tr>'
               for label,n in sorted(bm["unknown"].items(),key=lambda x:-x[1]))
synthetic = "".join(f'<div><b>{demo["tables"][k]["rows"]:,}</b>{k.replace("_"," ").title()}</div>'
                    for k in ("customers","loan_applications","loans","repayment_schedules",
                              "repayments","website_events"))
html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FinSight 360 · Data audit</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#eff3f5;color:#102f44;font:16px/1.5 system-ui}}
main{{max-width:1040px;margin:auto;padding:32px 5%}}header,footer{{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}}
header{{border-bottom:1px solid #bacbd3;padding-bottom:16px}}
small,a{{color:#00665b;font-weight:650}}small{{letter-spacing:.08em}}a{{text-underline-offset:4px}}
h1{{font-size:clamp(30px,5vw,48px);letter-spacing:-.045em;line-height:1.1;margin:36px 0 10px}}
h2{{font-size:21px;line-height:1.3;margin:10px 0}}p,footer{{color:#445d6d}}section{{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:24px 0}}
article,aside{{border:1px solid #d5dfe6;border-radius:16px;background:white;padding:24px;break-inside:avoid}}
strong{{font-size:40px;letter-spacing:-.03em}}.track{{height:10px;background:#e6edf1;border-radius:6px;overflow:hidden}}
.track div{{background:#008374;height:100%}}article:nth-child(2) .track div{{background:#3368ab}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}td,th{{padding:8px;text-align:right;border-bottom:1px solid #ddd}}
td:first-child,th:first-child{{text-align:left}}aside{{background:#103346;color:white;margin:18px 0}}aside small{{color:#8fe4cf}}
.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;font-size:14px}}.stats b{{display:block;font-size:24px}}
footer{{font-size:13px}}@media(max-width:660px){{section{{grid-template-columns:1fr}}.stats{{grid-template-columns:1fr 1fr}}}}
@media print{{body{{background:white;font-size:12px}}main{{padding:0}}aside{{background:white;color:#103346}}aside small{{color:#00665b}}}}
</style><main><header><b>FinSight 360</b><span>Research note &nbsp; / &nbsp; 15 December 2026</span></header>
<h1>What the two datasets measure</h1>
<p>These rates describe historical outcomes. Neither is a prediction score. The two populations stay separate from the Indian demo.</p>
<section>{study(cc,'TAIWAN · UCI 350','Next-month credit default','1',
'After removing the client ID, '+str(cc["duplicates_excluding_id"])+' rows repeat an earlier profile including its outcome. Check feature groups before splitting.')}
{study(bm,'PORTUGAL · UCI 222','Term deposit subscription','yes',
'Call duration becomes known after contact. Exclude it when predicting before a call. A subscription is not a loan approval.')}</section>
<article><small>DATA QUALITY &nbsp; / &nbsp; BANK MARKETING</small><h2>Zero blank cells still leaves unanswered questions</h2>
<p>The source stores “unknown” as text. Counts overlap across columns. A missing previous outcome can mean no previous campaign.</p>
<table><tr><th>Field</th><th>Unknown</th><th>Share</th></tr>{bank}</table></article>
<aside><small>SEPARATE SYNTHETIC PORTFOLIO &nbsp; / &nbsp; SEED 57</small><h2>Demo records as of 1 December 2026</h2>
<div class="stats">{synthetic}</div></aside>
<footer>UCI datasets · CC BY 4.0 · Aggregate summaries by FinSight 360 <a href="https://creativecommons.org/licenses/by/4.0/">License ↗</a></footer></main></html>"""
(root/"docs"/"FinSight_Data_Audit.html").write_text(html,encoding="utf-8")
