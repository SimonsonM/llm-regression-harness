# One self-contained dark HTML file: per-model summary, then a case x model grid.
from __future__ import annotations

from html import escape
from pathlib import Path

from .runner import Run


def model_stats(run: Run) -> list[dict]:
    out = []
    for m in run.models:
        rs = [r for r in run.results if r.model == m]
        lat = sorted(r.latency_ms for r in rs if not r.error)
        out.append({
            "model": m,
            "passed": sum(r.passed for r in rs),
            "total": len(rs),
            "p50": lat[len(lat) // 2] if lat else 0,
            "p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else 0,
            "cost": sum(r.cost_usd for r in rs),
            "regressions": sum(r.status == "regression" for r in rs),
        })
    return out


def write_html(run: Run, path: Path, diff: dict | None = None) -> None:
    stats = model_stats(run)
    cards = ""
    for s in stats:
        pct = s["passed"] / s["total"] * 100 if s["total"] else 0
        col = "#9ece6a" if pct >= 90 else "#f7d154" if pct >= 70 else "#ff5c6c"
        reg = f'<div class="reg">{s["regressions"]} regression{"s" * (s["regressions"] != 1)}</div>' if s["regressions"] else ""
        cards += f"""<div class="card"><div class="mname">{escape(s['model'])}</div>
<div class="big" style="color:{col}">{pct:.0f}%</div><div class="muted">{s['passed']}/{s['total']} passed</div>
<div class="meta">p50 {s['p50']} ms · p95 {s['p95']} ms · ${s['cost']:.4f}</div>{reg}</div>"""

    cases = list(dict.fromkeys(r.case for r in run.results))
    idx = {(r.case, r.model): r for r in run.results}
    head = "".join(f"<th>{escape(m)}</th>" for m in run.models)
    body = ""
    for c in cases:
        cells = ""
        for m in run.models:
            r = idx.get((c, m))
            if not r:
                cells += "<td></td>"
                continue
            cls = "pass" if r.passed else "fail"
            tag = {"regression": "<span class='tag treg'>regressed</span>",
                   "fixed": "<span class='tag tfix'>fixed</span>"}.get(r.status, "")
            fails = "".join(f"<li><b>{escape(x['name'])}</b>: {escape(x['msg'])}</li>" for x in r.checks if not x["passed"])
            cells += (f"<td class='{cls}'><details><summary>{'✓' if r.passed else '✗'} <span class='ms'>{r.latency_ms} ms</span>{tag}</summary>"
                      f"{'<ul>' + fails + '</ul>' if fails else ''}<pre>{escape(r.output[:1500])}</pre></details></td>")
        body += f"<tr><td class='case'>{escape(c)}</td>{cells}</tr>"

    banner = ""
    if diff is not None:
        banner = (f"<div class='banner'>vs baseline: <b class='r'>{diff['regression']} regressed</b> · "
                  f"<b class='f'>{diff['fixed']} fixed</b> · {diff['new']} new</div>")

    path.write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(run.suite)} · llmreg</title>
<style>
body{{margin:0;background:#0f1117;color:#d7dae0;font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1200px;margin:0 auto;padding:32px 24px}}h1{{font-size:22px;margin:0}}
.muted,.meta,.ms{{color:#8b90a0}}.meta{{font-size:12.5px;margin-top:6px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin:20px 0}}
.card{{background:#171a23;border:1px solid #262a36;border-radius:10px;padding:16px}}
.mname{{font-family:ui-monospace,monospace;font-size:13px}}.big{{font-size:30px;font-weight:650}}
.reg{{margin-top:8px;color:#ff5c6c;font-size:12.5px;font-weight:600}}
.banner{{background:#171a23;border:1px solid #262a36;border-radius:8px;padding:10px 14px;margin-top:16px}}
.r{{color:#ff5c6c}}.f{{color:#9ece6a}}
table{{width:100%;border-collapse:collapse;margin-top:8px}}th,td{{border-bottom:1px solid #262a36;padding:8px 10px;text-align:left;vertical-align:top}}
th{{color:#8b90a0;font-weight:500;font-family:ui-monospace,monospace;font-size:12px}}
td.case{{font-family:ui-monospace,monospace;font-size:12.5px;white-space:nowrap}}
td.pass summary{{color:#9ece6a}}td.fail summary{{color:#ff5c6c}}summary{{cursor:pointer}}
.tag{{margin-left:8px;font-size:11px;padding:1px 6px;border-radius:4px;color:#111;font-weight:600}}
.treg{{background:#ff5c6c}}.tfix{{background:#9ece6a}}
ul{{margin:6px 0;padding-left:18px;color:#ff9f43;font-size:12.5px}}
pre{{white-space:pre-wrap;background:#0b0d12;border:1px solid #262a36;border-radius:6px;padding:8px;font-size:12px;max-height:240px;overflow:auto;color:#c0c4ce}}
</style></head><body><main>
<h1>{escape(run.suite)}</h1><div class="muted">{run.started} · {len(cases)} cases × {len(run.models)} models</div>
{banner}<div class="cards">{cards}</div>
<table><thead><tr><th>case</th>{head}</tr></thead><tbody>{body}</tbody></table>
</main></body></html>""", encoding="utf-8")
