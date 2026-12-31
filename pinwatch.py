"""改板哨兵 | CLI entry point. Python 3.10+, standard library."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
from zipfile import BadZipFile
import subprocess
import tempfile

from circuit import compare
from eda_bridge import digest, export, fingerprint
from make_cases import DUAL, unpack
from report import render, STATUS

ROOT = Path(__file__).resolve().parent
CASES = ("same","rename","swap","ground","power","ref","failure","fixed") + DUAL


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def evidence_digest(ev):
    """Include pin geometry and paths in the integrity check, not only the netlist."""
    return digest(json.dumps(ev, sort_keys=True, separators=(",",":"),
                             allow_nan=False).encode())


def write(path, content):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False) as f:
        f.write(content)
    os.replace(f.name, path)


def run(args):
    live = args.live or not args.case
    mode = "CLI 实时导出" if live else "实测快照回放"
    result = dict(case=args.case or "custom", mode=mode, code=2, rows=[], sources={},
                  time=datetime.now().astimezone().isoformat(timespec="seconds"))
    print("改板哨兵  / ", mode, " / ",result["case"], flush=True)
    stage = "读取规则"
    try:
        dual = args.case in DUAL
        rules = load(args.rules or ROOT / ("ports.json" if dual else "rules.json"))
        if not isinstance(rules,dict):
            raise ValueError("规则必须为 JSON 对象")
        result["rules"] = rules
        mapping = result["mapping"] = {}
        for pair in args.map:
            ref, target = pair.split("=")
            if not ref or not target or ref in mapping:
                raise ValueError("请用 --map J1=J7 指定唯一映射")
            mapping[ref] = target
        refs = [c["ref"] for c in rules["connectors"]]
        with tempfile.TemporaryDirectory() as tmp:
            for side, path, key in (("旧版",args.old,"dual" if dual else "base"),("新版",args.new,args.case)):
                stage = side+"导出"
                log = {}
                item = result["sources"][side] = dict(log=log)
                fail = key=="failure"
                if fail:
                    key = "same"
                if args.case:
                    path = unpack(Path(tmp),key)
                print("  "+side+"  "+(key if args.case else path.name), flush=True)
                if live:
                    ev = export(path, "MissingBoard" if fail else rules["board"], refs, log)
                else:
                    capture = load(ROOT / ("dual.json" if dual else "captures.json"))[key]
                    if fingerprint(path)!=capture["log"]["source_sha256"]:
                        raise ValueError("示例与快照摘要不一致，请重新导出")
                    if fail:
                        log.update(step="回放故障注入", board="MissingBoard",
                                   source_sha256=fingerprint(path))
                        raise ValueError("板名未匹配，请核实 Board 名称")
                    log.update(capture["log"])
                    ev = capture["evidence"]
                if digest(ev["netlist"].encode())!=log["net_sha256"]:
                    raise ValueError("网表摘要不一致")
                if (side=="旧版" and "baseline_sha256" in rules
                        and log["source_sha256"]!=rules["baseline_sha256"]):
                    raise ValueError("旧版与规则绑定的工程摘要不符，请选择原基准或重新核准规则")
                log["evidence_sha256"] = evidence_digest(ev)
                item["evidence"] = ev
                print("        "+log["version"]+"  "+ev["board"]+"  "+ev["sheet"]+
                      "  SHA256 "+log["net_sha256"][:12], flush=True)
        stage = "逐针比较"
        result.update(compare(*(item["evidence"] for item in result["sources"].values()), rules, mapping))
    except (BadZipFile,OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,StopIteration,
            subprocess.SubprocessError) as exc:
        detail = "CLI 超时" if isinstance(exc,subprocess.TimeoutExpired) else str(exc)[:260]
        result["error"] = stage+"失败 · "+(detail or "缺少案例文件")+"。请核实输入并重新导出。"
        print(result["error"])
    out = args.out or Path("reports")/result["case"]
    out.mkdir(exist_ok=True, parents=True)
    write(out/"report.json",json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    write(out/"report.html",render(result))
    if "added" in result:
        print("网名集合  新增",result["added"]," 消失",result["removed"])
    for r in result["rows"]:
        def link(side):
            obj = r[side]
            return (obj["net"] or "—")+" "+",".join(obj["peers"])
        print(" ", r["pin"],r["label"],link("old")," → ",link("new"))
    for issue in result.get("findings",[]):
        for loc in issue["locations"]:
            if loc["isolated"]:
                print("  复核",loc["pin"],loc["xy"],"针位无导线，影响",", ".join(issue["pins"]))
    print("EXIT",result["code"],STATUS[result["code"]]," · ",out/"report.html")
    return result["code"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",choices=CASES,help="随附案例，默认回放已导出的记录")
    p.add_argument("--live",action="store_true",help="通过已安装的嘉立创 CLI 重新导出")
    p.add_argument("--old",type=Path)
    p.add_argument("--new",type=Path)
    p.add_argument("--map",action="append",default=[],help="本次确认的位号变化，例如 J1=J7")
    p.add_argument("--rules",type=Path,help="规则文件，双接口示例默认使用 ports.json")
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    if (args.case and (args.old or args.new)) or (not args.case and not (args.old and args.new)):
        p.error("请选择 --case 或同时指定 --old 和 --new")
    return run(args)


if __name__=="__main__":
    raise SystemExit(main())
