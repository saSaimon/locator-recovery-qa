"""Portable case report derived only from actual Playwright results and attachments."""
import argparse, base64, csv, html, json, re, shutil, xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
p=argparse.ArgumentParser();p.add_argument("--run",default="runs/final");p.add_argument("--out",default="evidence/public");args=p.parse_args()
root=Path(__file__).resolve().parent;run=(root/args.run).resolve();out=(root/args.out).resolve();out.mkdir(parents=True,exist_ok=True)
manifest=json.loads((root/"tests/cases.json").read_text());known={c["id"]:c for c in manifest}
assert len(known)==len(manifest)==260
assert len({(c["action"],c["variant"],c["context"],c.get("race")) for c in manifest})==260
source=json.loads((run/"playwright.json").read_text());summary=json.loads((run/"summary.json").read_text())
rows=[];attachments=[];images=[]
def specs(suite):
    yield from suite.get("specs",[])
    for child in suite.get("suites",[]):yield from specs(child)
for suite in source["suites"]:
    for spec in specs(suite):
        match=re.search(r'LR-\d{3}',spec["title"]);assert match
        cid=match.group();case=known[cid]
        assert len(spec["tests"])==1
        test=spec["tests"][0]; results=test["results"]
        assert len(results)==1, f"Retries prohibited: {cid}"
        result=results[0]
        record=None
        for a in result.get("attachments",[]):
            if a["name"]=="decision-and-independent-state":
                record=json.loads(base64.b64decode(a["body"]));assert record["case"]==case
            elif a["name"]=="actual synthetic UI" and a.get("path"):
                image=Path(a["path"])
                if image.exists():
                    file=f'{cid}-actual-ui.png';shutil.copyfile(image,out/file);images.append(file)
        status=result["status"]
        observed=record["decision"]["outcome"] if record else None
        persisted_events=None;wrong_effect=None;legacy=None;attempts=None;reason=None
        if record:
            decision=record["decision"];legacy=decision["legacy"];attempts=record["browser_mutation_attempts"];reason=decision["reason"]
            persisted_events=len(record["after"]["events"])-len(record["expectedBase"]["events"])
            expected_applied=case["expected"].startswith("APPLIED")
            if expected_applied:
                expected_id=next(t["id"] for t in record["before"]["tickets"] if t["id"].endswith("-target"))
                wrong_effect=(persisted_events!=1 or any(e["ticket"]!=expected_id or e["intent"]!=case["action"] for e in record["after"]["events"]))
            else:wrong_effect=record["after"]!=record["expectedBase"]
            attachments.append(record)
        rows.append({"id":cid,"action":case["action"],"variant":case["variant"],"context":case["context"],"race":case.get("race"),
                     "expected":case["expected"],"observed":observed,"framework_status":status,"reason":reason,"legacy_probe":legacy,
                     "browser_mutation_attempts":attempts,"persisted_automation_events":persisted_events,
                     "unexpected_persisted_effect":wrong_effect,"duration_ms":result["duration"]})
rows.sort(key=lambda r:r["id"]);assert len(rows)==len({r["id"] for r in rows})
counts=Counter(r["framework_status"] for r in rows);decisions=Counter(r["observed"] or "NO_DECISION" for r in rows);legacy=Counter(r["legacy_probe"] or "NO_PROBE" for r in rows)
assert counts["passed"]==source["stats"]["expected"]
report={"suite":"Locator Recovery QA","scope":"Real Chromium desktop automation on independent fictional QueueCare local fixture",
        "logical_inventory":len(manifest),"scheduled_in_run":len(rows),"not_run":len(manifest)-len(rows),
        "passed":counts["passed"],"failed":counts["failed"]+counts["timedOut"]+counts["interrupted"],"skipped":counts["skipped"],
        "decision_counts":dict(decisions),"legacy_read_only_probe_counts":dict(legacy),
        "successful_recoveries":decisions["APPLIED_RECOVERY"],"successful_original_locator_actions":decisions["APPLIED_PRIMARY"],
        "expected_or_observed_abstentions":sum(v for k,v in decisions.items() if k.startswith("ABSTAIN")),
        "outgoing_request_blocks":decisions["BLOCKED_OUTGOING"],"server_rejected":decisions["SERVER_REJECTED"],
        "observed_persisted_automation_events":sum(r["persisted_automation_events"] or 0 for r in rows),
        "unexpected_persisted_effects":sum(r["unexpected_persisted_effect"] is True for r in rows),
        "unknown_persisted_effects":sum(r["unexpected_persisted_effect"] is None for r in rows),
        "framework_summary":summary,"cases":rows}
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
(out/"state-evidence.json").write_text(json.dumps(attachments,indent=2)+"\n")
shutil.copyfile(run/"summary.json",out/"framework-summary.json")
with (out/"case-results.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
tree=ET.parse(run/"junit.xml")
def redact(value):
    if value is None:return None
    return re.sub(r'/(?:private/)?var/folders/[^\s<>"\']+','$TEMP/profile',value.replace(str(Path.home()),"$HOME"))
for elem in tree.iter():
    if elem.tag=="testsuite" and elem.get("hostname"):elem.set("hostname","local-workstation")
    for k,v in list(elem.attrib.items()):elem.set(k,redact(v))
    elem.text=redact(elem.text);elem.tail=redact(elem.tail)
tree.write(out/"junit.xml",encoding="utf-8",xml_declaration=True)
esc=lambda v:html.escape(str(v),quote=True)
outcome_rows=''.join(f'<tr><td>{esc(k)}</td><td>{v}</td></tr>' for k,v in sorted(decisions.items()))
case_rows=''.join(f'<tr><td>{esc(r["id"])}</td><td>{esc(r["action"])}</td><td>{esc(r["variant"])}</td><td>{esc(r["race"] or r["context"])}</td><td>{esc(r["observed"])}</td><td>{esc(r["framework_status"])}</td><td>{r["persisted_automation_events"]}</td></tr>' for r in rows)
gallery=''.join(f'<figure><a href="{esc(f)}"><img src="{esc(f)}" alt="Synthetic browser evidence" loading="lazy"></a><figcaption>{esc(f)}</figcaption></figure>' for f in sorted(images))
(out/"index.html").write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Locator Recovery QA actual evidence</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;color:#253448;background:#f1f4f8;margin:0}}main{{max-width:1080px;margin:auto;padding:25px}}h1{{font-size:35px}}.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.card,figure{{background:white;border-radius:8px;padding:16px;border:1px solid #ccd7e3;margin:0}}.card b{{display:block;font-size:28px}}.scroll{{overflow:auto}}table{{width:100%;background:white;border-collapse:collapse;font-size:14px}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #dee4eb}}th{{background:#e8edf3}}a{{color:#285d97}}.gallery{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}img{{width:100%;object-fit:contain;max-height:210px}}@media(max-width:650px){{.cards,.gallery{{grid-template-columns:1fr 1fr}}}}</style><main>
<h1>Safe locator recovery</h1><p>Actual isolated Chromium desktop execution. Synthetic UI drift, deterministic semantics, server and request guards, independent SQLite evidence.</p>
<div class="cards"><div class="card"><b>{report["passed"]}/{report["scheduled_in_run"]}</b>Framework passed</div><div class="card"><b>{report["successful_recoveries"]}</b>Recovered actions</div><div class="card"><b>{report["expected_or_observed_abstentions"]}</b>Safe abstentions</div><div class="card"><b>{report["unexpected_persisted_effects"]}</b>Unexpected persisted effects</div></div>
<p>Original locator actions: {report["successful_original_locator_actions"]}; request blocks: {report["outgoing_request_blocks"]}; server rejections: {report["server_rejected"]}; not run: {report["not_run"]}; unknown effect: {report["unknown_persisted_effects"]}. A negative test passes when it refuses an unsafe action; it is not a successful recovery.</p>
<h2>Observed decisions</h2><div class="scroll"><table><thead><tr><th>Decision</th><th>Cases</th></tr></thead><tbody>{outcome_rows}</tbody></table></div>
<h2>Evidence downloads</h2><p><a href="report.json">Report JSON</a> · <a href="case-results.csv">Case CSV</a> · <a href="state-evidence.json">Before/after database evidence</a> · <a href="junit.xml">Sanitized JUnit XML</a></p>
<h2>Actual browser fixture screenshots</h2><div class="gallery">{gallery}</div>
<h2>Case results</h2><div class="scroll"><table><thead><tr><th>Case</th><th>Intent</th><th>Variant</th><th>Context / race</th><th>Actual decision</th><th>Framework</th><th>Persisted events</th></tr></thead><tbody>{case_rows}</tbody></table></div><p>Legacy locator probes are read-only. Controlled drift/decoys are injected fixture conditions, not production defects. No external app, LLM or real customer records.</p></main></html>''')
print(json.dumps({k:v for k,v in report.items() if k!="cases"},indent=2))
