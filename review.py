"""Run all acceptance commands in a clean folder. Only expected findings count as passes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from lab import experiment
from pinwatch import ROOT, load, write
from report import e, CSS, render
from test_pinwatch import TRUTH

# Numbering continues at 5 = J2.1. Results are never derived from the diff itself.
CASES = {
    **TRUTH,
    "branch": (1,{1:"支路减少",5:"支路减少"},False),
    "restored": (0,{},False),
    "port-swap": (1,{2:"去向变化",3:"去向变化",6:"疑似互换",7:"疑似互换"},False),
    "merge": (1,{i:"网络合并" for i in (2,3,6,7)},True)
}
NAMES = ["原样重开","仅改名","两针互换","断地","供电变化","缺位号映射","补齐映射","导出失败","换回复验",
         "共享供电支路脱落","恢复共享支路","仅第二接口换针","收发网络合并"]


def check(name, directory, live):
    code,labels,baseline=CASES[name]
    args = ["--case",name] if name!="mapped" else ["--case","ref","--map","J1=J7"]
    if live:
        args.append("--live")
    # Force the failed run to reuse a directory containing a valid report.
    if name=="failure":
        folder=directory/"reports"/"mapped"
    else:
        folder=directory/"reports"/name
    cmd = [sys.executable,str(ROOT/"pinwatch.py"),*args,"--out",str(folder.relative_to(directory))]
    proc = subprocess.run(cmd,cwd=directory,capture_output=True,text=True)
    result=load(folder/"report.json")
    expected = []
    if name!="failure":
        for i in range(1,5 if name in TRUTH else 9):
            expected.append((f"J{1+(i-1)//4}.{1+(i-1)%4}",code if i in labels else 0,labels.get(i,"一致")))
    rows=result["rows"]
    actual=[(r["pin"],r["code"],r["label"]) for r in rows]
    passed=(proc.returncode==result["code"]==code and actual==expected and
            result["case"]==args[1] and result["mode"]==("CLI 实时导出" if live else "实测快照回放"))
    if live:
        passed &= all(s["log"].get("original_unchanged") for s in result["sources"].values())
    if name=="failure":
        passed &= "新版导出失败" in result.get("error","") and "evidence" not in result["sources"]["新版"]
    else:
        passed &= bool(result.get("added") or result.get("removed"))==baseline
    if name=="branch":
        passed &= any(f["lost"]==["U1.5"] and f["pins"]==["J1.1","J2.1"]
                      and f["locations"][0]["isolated"] for f in result.get("findings",[]))
    if not passed:
        raise ValueError(f"{name} 未通过，请单独运行 python3 pinwatch.py {' '.join(args)} 检查")
    truth=[p for p,v,_ in expected if v==1]
    delta=set(result.get("added",[])+result.get("removed",[]))
    by_name=[r["pin"] for r in rows if delta & {r["old"]["net"],r["new"]["net"]}]
    metric=dict(case=name,exit=code,expected=expected,
                truth=truth if code!=2 else None,net_names_only=by_name if code!=2 else None,
                pinwatch=[p for p,v,_ in actual if v==1] if code!=2 else None,
                command="python3 pinwatch.py "+" ".join(cmd[2:]))
    return metric,result,proc.stdout


def tally(metrics,field):
    tp=fp=fn=tn=0
    for m in metrics:
        if m["exit"]==2:
            continue
        a,b=set(m["truth"]),set(m[field])
        tp+=len(a&b)
        fp+=len(b-a)
        fn+=len(a-b)
        tn+=len(m["expected"])-len(a|b)
    return tp,fp,fn,tn


def gallery(metrics,results):
    extra = """
    .cover{background:#10373e;color:white;padding:30px;border-radius:16px}
    .cover h1{margin:10px 0}.cover small{color:#80e0cb;letter-spacing:1px}
    .cover p{color:#e2f5f1;margin:4px 0}summary span{float:right;color:#367162;font-weight:500}
    .sample{background:#fff;padding:16px;border:1px solid #dce7e5}
    .sample[open]>summary{margin-bottom:20px}
    .cmd{color:#13545a;background:#edf5f3;padding:12px;border-radius:8px;font-size:15px}
    @media(max-width:680px){summary span{float:none;display:block}.sample{padding:10px}main{padding:9px}}
    """
    parts=['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           '<title>改板哨兵 · 复现实验</title><style>'+CSS+extra+'</style><main>',
           '<div class="cover"><small>PINWATCH　/　'+e(results[0]["mode"])+'</small>',
           f'<h1>{len(metrics)} 组与预期一致</h1><p>先看共享支路，再看单口换针与网络合并。展开任意案例，可查命令、逐针结果及原始证据。</p></div>',
           '<h2>同一批样板，两种检查方法</h2><section><table style="min-width:490px"><tr><th>检查方法</th><th>命中</th><th>误报</th><th>漏报</th><th>正确排除</th></tr>']
    for label,field in (("只看网名","net_names_only"),("改板哨兵","pinwatch")):
        parts.append("<tr><td>"+label+"</td>"+"".join(f"<td>{n}</td>" for n in tally(metrics,field))+"</tr>")
    parts.append("</table></section><p>按针次计数。缺映射和导出失败预期返回 2，两组均不参加计数。结果仅覆盖随附样板。</p>")
    for i in [9,11,12,10,*range(9)]:
        m,r=metrics[i],results[i]
        body=render(r).split("<main>",1)[1].split("</main>",1)[0]
        parts.append('<details class="sample"'+(' open' if i==9 else '')+'>'
                     f'<summary>{NAMES[i]}　·　{m["case"]}<span>预期 {m["exit"]}　实测 {r["code"]}</span></summary>'
                     f'<pre class="cmd">{e(m["command"])}</pre>{body}</details>')
    return "".join(parts)+"</main></html>"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true")
    p.add_argument("--out",type=Path,default=Path("reports/review"))
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    metrics,results=[],[]
    with tempfile.TemporaryDirectory() as d:
        work=Path(d)
        with ZipFile(work/"verification.zip","w",compression=ZIP_DEFLATED) as z:
            for key in CASES:
                m,r,stdout=check(key,work,args.live)
                metrics.append(m)
                results.append(r)
                z.writestr(key+"/report.json",json.dumps(r,ensure_ascii=False,indent=2))
                z.writestr(key+"/report.html",render(r))
                z.writestr(key+"/stdout.txt",m["command"]+"\n"+stdout)
                print("PASS",key,"exit",m["exit"],flush=True)
            z.writestr("metrics.json",json.dumps(metrics,ensure_ascii=False,indent=2))
            lab,checks=experiment(dict(zip(CASES,results)))
            z.writestr("lab.html",lab)
            z.writestr("rechecks.json",json.dumps(checks,ensure_ascii=False,indent=2))
            page=gallery(metrics,results)
            z.writestr("review.html",page)
        write(args.out/"lab.html",lab)
        write(args.out/"review.html",page)
        (args.out/"verification.zip").write_bytes((work/"verification.zip").read_bytes())
    print("TP FP FN TN",tally(metrics,"net_names_only"),tally(metrics,"pinwatch"))
    print("PASS recheck  port-swap=1  merge=1  restored=0",args.out/"lab.html")
    print(args.out/"review.html")


if __name__=="__main__":
    main()
