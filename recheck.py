"""Re-evaluate two PinWatch reports against the same baseline, scope and roles."""
import argparse
import json
from pathlib import Path
import re

from circuit import compare
from eda_bridge import digest
from pinwatch import evidence_digest, load, write
from report import CSS, connection, e


def validate(record):
    if record.get("error") or record["code"] not in (0, 1):
        raise ValueError("含未确认针位或导出失败，请补齐证据后重跑")
    if record["mode"] not in ("CLI 实时导出", "实测快照回放"):
        raise ValueError("未知的导出方式")
    rules = record["rules"]
    evidence = []
    for side in ("旧版", "新版"):
        src = record["sources"][side]
        ev, log = src["evidence"], src["log"]
        if (log.get("original_unchanged") is not True or not log.get("version")
                or log["sheet"] != ev["sheet"] or log["board"] != ev["board"]
                or not re.fullmatch("[0-9a-f]{64}", log["source_sha256"])
                or log["net_sha256"] != digest(ev["netlist"].encode())
                or log.get("evidence_sha256") != evidence_digest(ev)):
            raise ValueError(side+"证据不全或摘要不符，请使用相同版本重新导出")
        if side == "旧版" and rules.get("baseline_sha256",log["source_sha256"]) != log["source_sha256"]:
            raise ValueError("规则未绑定当前基准")
        evidence.append(ev)
    actual = compare(*evidence, rules, record["mapping"])
    if any(record[k] != value for k, value in actual.items()):
        raise ValueError("重新计算的针位结论与报告不一致")
    return {r["pin"]: r for r in actual["rows"]}


def reconcile(before, candidate):
    first, second = validate(before), validate(candidate)
    if before["code"] != 1:
        raise ValueError("首份报告没有已确认的风险，无需修复复验")
    if any(before[k] != candidate[k] for k in ("rules", "mapping", "mode")) or first.keys() != second.keys():
        raise ValueError("两次的规则、位号映射或导出方式不同，无法比较")
    base, issue, fix = [doc["sources"][side]["log"] for doc,side in
                        ((before,"旧版"), (before,"新版"), (candidate,"新版"))]
    other = candidate["sources"]["旧版"]["log"]
    if any(base[k] != other[k] for k in ("source_sha256","evidence_sha256","version")):
        raise ValueError("两次的基准工程、导出证据或版本不同")
    if len({s["version"] for s in (base, issue, fix)}) != 1:
        raise ValueError("请统一 CLI 版本后重试")
    result = dict(code=candidate["code"], mode=before["mode"], rows=[],
                  resolved=[], introduced=[], remaining=[], shared=[],
                  sources={"基准":base,"改动版":issue,"候选版":fix})
    for pin, a in first.items():
        b = second[pin]
        state = {(1,0):"resolved",(0,1):"introduced",(1,1):"remaining",(0,0):"stable"}[a["code"],b["code"]]
        if state != "stable":
            result[state].append(pin)
        if b.get("impact") == "shared":
            result["shared"].append(pin)
        result["rows"].append(dict(pin=pin, state=state, base=a["old"], before=a["new"],
                                   after=b["new"], initial=a["label"], final=b["label"],
                                   advice=b["advice"]))
    return result


LABELS = {"resolved":"已恢复","introduced":"新增风险","remaining":"仍有风险","stable":"未见风险"}
STYLE = """
.score{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}
.score div{flex:1;min-width:115px;background:white;padding:16px;border:1px solid #d9e4e1;border-radius:12px}
.score b{font:700 30px Menlo,monospace;display:block}
.score small{color:#445d61}.ok{color:#12725d}.bad{color:#a93820}
td .mono,td small{font-size:13px}td{vertical-align:top}td:last-child{max-width:245px}
td small{margin-top:5px}th,td{padding:11px 13px}
.resolved{background:#ecf8f3}.introduced,.remaining{background:#fff3ea}
.resolved .pill{color:#12725d}.introduced .pill,.remaining .pill{color:#a93820}
h1{font-size:29px} .hero strong{color:#9be3d5} .hero .alert{color:#ffc09f}
"""


def panel(d, compact=False):
    code = d["code"]
    if code == 2:
        return '<div class="hero"><div><strong>EXIT 02</strong><h1>暂不能复验</h1><p>'+e(d["error"])+'</p></div></div>'
    title = ("检查范围内的风险已消除" if not code else
             "原问题已消除，但出现新风险" if d["introduced"] and not d["remaining"] else "仍有针位需要复核")
    mode = e(d["mode"])
    parts = [f'<div class="hero"><div><strong class="{"alert" if code else ""}">EXIT 0{code}　/　{mode}</strong>'
             f'<h1>{title}</h1><p>同一基准、同一套规则，逐一复查 {len(d["rows"])} 针。各项按受影响的针位计数。</p></div></div>',
             '<div class="score">']
    if compact:
        parts = [parts[-1]]
    for k in ("resolved","introduced","remaining"):
        color = "bad" if k!="resolved" and d[k] else "ok" if k=="resolved" else ""
        parts.append(f'<div>{LABELS[k]}<b class="{color}">{len(d[k])}</b><small>{e(" · ".join(d[k]) or "—")}</small></div>')
    parts.append('</div><h2>三版接线对照</h2><section><table><thead><tr><th>针位</th><th>基准</th>'
                 '<th>改动版</th><th>候选版</th><th>复验判断</th></tr></thead><tbody>')
    for r in sorted(d["rows"], key=lambda x:("introduced","remaining","resolved","stable").index(x["state"])):
        state = r["state"]
        label = r["pin"] if r["pin"]==r["after"]["pin"] else r["pin"]+" → "+r["after"]["pin"]
        parts.append(f'<tr class="{state}"><td><b class="mono">{e(label)}</b></td>'
                     f'<td>{connection(r["base"])}</td><td>{connection(r["before"])}<small>{e(r["initial"])}</small></td>'
                     f'<td>{connection(r["after"])}<small>{e(r["final"])}</small></td>'
                     f'<td><b class="pill">{LABELS[state]}</b><small>{e(r["advice"])}</small></td></tr>')
    parts.append('</tbody></table></section><details><summary>复核工程与证据摘要</summary>')
    for stage, log in d["sources"].items():
        parts.append(f'<h3>{stage}</h3><pre>'+e("\n".join(f"{k}   {v}" for k,v in log.items()))+'</pre>')
    parts.append('</details>')
    return "".join(parts)


def page(content):
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>改板哨兵 · 修复复验</title><style>{CSS+STYLE}</style><main>
<header><b>改板哨兵　<code>PINWATCH</code></b>修复复验　/　按原理图针位核对</header>
{content}<footer>始终与同一可信基准比较。只覆盖规则中列出的针位，不能代替实物、电压和机械配合检查。</footer></main></html>"""


def main():
    p = argparse.ArgumentParser(description="复查从同一基准导出的两份 report.json")
    p.add_argument("before",type=Path,help="有已知风险的改动版报告")
    p.add_argument("candidate",type=Path,help="候选修复报告")
    p.add_argument("--out",type=Path,default=Path("reports/recheck"))
    args = p.parse_args()
    try:
        d = reconcile(load(args.before),load(args.candidate))
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,OSError,OverflowError,RecursionError) as exc:
        d = dict(code=2, rows=[], error="报告无法核实，请重新生成。"+str(exc)[:200])
    try:
        args.out.mkdir(parents=True, exist_ok=True)
        write(args.out/"recheck.json",json.dumps(d,ensure_ascii=False,indent=2)+"\n")
        write(args.out/"recheck.html",page(panel(d)))
    except OSError as exc:
        p.error("无法写入报告，请勿沿用旧结果。"+str(exc))
    if d["code"] == 2:
        print(d["error"])
    else:
        for k in ("resolved","introduced","remaining"):
            print(LABELS[k],len(d[k]),"、".join(d[k]))
    print("EXIT",d["code"],args.out/"recheck.html")
    return d["code"]


if __name__ == "__main__":
    raise SystemExit(main())
