"""Portable, offline reports with escaped model output and no external assets."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path


def _pct(value) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _groups_table(groups: dict) -> str:
    rows = "".join(
        f"<tr><th scope='row'>{escape(str(name))}</th><td>{data['correct']} / {data['total']}</td>"
        f"<td>{_pct(data['accuracy'])}</td></tr>"
        for name, data in sorted(groups.items())
    )
    return "<table><thead><tr><th>Slice</th><th>Correct / total</th><th>Success</th></tr></thead><tbody>" + rows + "</tbody></table>"


def render_html(report: dict) -> str:
    summary = report["summary"]
    demo = report.get("metadata", {}).get("evidence_type") == "simulated_fixture"
    banner = (
        "SIMULATED DEMO — these are test fixtures, not outputs from any AI model."
        if demo else "SEED REGRESSION REPORT — this small, unreviewed set does not establish general model ability."
    )
    cards = [("Task success", _pct(summary["accuracy"])),
             ("Coverage", _pct(summary["coverage"])),
             ("Valid JSON objects", _pct(summary["valid_format_rate"])),
             ("Prompt instances", str(summary["total"]))]
    cards_html = "".join(f"<div class='metric'><span>{a}</span><strong>{b}</strong></div>" for a, b in cards)
    details = []
    for item in report["per_item"]:
        passed = item["correct"]
        status = "PASS" if passed else "FAIL"
        expected = json.dumps(item["expected"], ensure_ascii=False, indent=2, allow_nan=False)
        response = item.get("response")
        if response is None:
            response = "(no response)"
        details.append(
            f"<details><summary><span class='{status.lower()}'>{status}</span> "
            f"{escape(item['id'])} <small>{escape(str(item.get('reason', '')))}</small></summary>"
            f"<div class='response'><div><h4>Expected</h4><pre>{escape(expected)}</pre></div>"
            f"<div><h4>Observed</h4><pre>{escape(str(response))}</pre></div></div></details>"
        )
    robustness = escape(json.dumps(report.get("robustness", {}), ensure_ascii=False, indent=2))
    metadata = escape(json.dumps(report.get("metadata", {}), ensure_ascii=False, indent=2))
    label = escape(str(report.get("run_label", "Evaluation report")))
    digest = escape(str(report.get("dataset_sha256", "")))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Uzbek AI Eval — {label}</title>
<style>
:root{{color-scheme:light;--ink:#162d3a;--muted:#526979;--line:#d6e2e9;--accent:#006e66}}
*{{box-sizing:border-box}}body{{margin:0;background:#f3f7fa;color:var(--ink);font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1120px;margin:auto;padding:32px 24px 72px}}header{{border-top:5px solid var(--accent);padding-top:22px}}
.eyebrow{{font-size:12px;font-weight:750;letter-spacing:.18em;color:var(--accent)}}h1{{font-size:clamp(30px,5vw,52px);line-height:1.12;margin:8px 0 14px}}h2{{margin-top:34px;font-size:23px}}
.subtitle{{color:var(--muted);max-width:740px}}.banner{{border:1px solid #dca84a;border-left:5px solid #b17b1d;background:#fff8e8;padding:14px 18px;margin:24px 0}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}}.metric{{background:white;border:1px solid var(--line);padding:20px;border-radius:12px}}
.metric span{{display:block;font-size:13px;color:var(--muted)}}.metric strong{{font-size:33px;display:block;line-height:1.5}}
.columns,.response{{display:grid;grid-template-columns:1fr 1fr;gap:24px}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}
th,td{{padding:12px;text-align:left;border-bottom:1px solid var(--line)}}thead th{{background:#e4eef3;font-weight:650}}tbody th{{font-weight:500}}
details{{margin:8px 0;border:1px solid var(--line);border-radius:8px;background:#fff}}summary{{cursor:pointer;padding:13px 16px;overflow-wrap:anywhere}}
summary small{{display:inline-block;margin-left:8px;color:var(--muted)}}.pass,.fail{{font-size:11px;font-weight:750;margin-right:8px;padding:3px 7px;border-radius:4px}}
.pass{{background:#e4f4ed;color:#135f38}}.fail{{background:#fbe9e6;color:#a03225}}.response{{padding:0 16px 16px}}h4{{margin:8px 0}}
pre{{font:12px/1.55 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f5f8;padding:14px;border-radius:6px}}
.note,footer{{color:var(--muted);font-size:13px}}footer{{margin-top:36px;padding-top:20px;border-top:1px solid var(--line)}}code{{overflow-wrap:anywhere}}
@media(max-width:700px){{.metrics{{grid-template-columns:1fr 1fr}}.columns,.response{{grid-template-columns:1fr}}main{{padding:20px 14px}}th,td{{padding:9px}}}}
@media print{{body{{background:white}}main{{max-width:none}}details{{break-inside:avoid}}.banner{{border-color:#555}}}}
</style></head><body><main><header><div class="eyebrow">UZBEK AI EVAL / v0.1.0</div>
<h1>How reliable is the answer?</h1><p class="subtitle">{label}<br>Auditable checks across Uzbek scripts, orthography and structured tasks.</p></header>
<div class="banner" role="note">{banner}</div><section class="metrics" aria-label="Summary">{cards_html}</section>
<p class="note">Missing and errored outputs count as failures. Prompt variants are correlated; count independent base scenarios separately.</p>
<div class="columns"><section><h2>By task category</h2>{_groups_table(report['by_category'])}</section>
<section><h2>By input variant</h2>{_groups_table(report['by_variant'])}</section></div>
<h2>All-variant robustness</h2><p class="note">A group passes only when every script/orthography variant is correct. Agreement alone is not correctness.</p><pre>{robustness}</pre>
<h2>Inspect every result</h2>{''.join(details)}
<h2>Run provenance</h2><pre>{metadata}</pre><footer>Dataset SHA-256: <code>{digest}</code><br>
Original AI-assisted synthetic seed cases. Independent native-Uzbek review pending. No leaderboard or production-safety claim.</footer>
</main></body></html>"""


def write_reports(report: dict, output_dir: Path) -> None:
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output_dir / "report.html").write_text(render_html(report), encoding="utf-8")
