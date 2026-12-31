"""Generate a conservative, editable rule file from a trusted JLCEDA baseline."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from circuit import Circuit
from eda_bridge import export, fingerprint, digest
from make_cases import unpack


def generate(evidence, refs, power, ground, source_hash):
    circuit = Circuit(evidence,evidence["board"])
    if not refs or len(refs)!=len(set(refs)):
        raise ValueError("请提供不重复的连接器位号")
    if set(power) & set(ground):
        raise ValueError("同一网名不能同时指定为电源和地")
    connectors, roles = [], {}
    for ref in refs:
        footprint = circuit.parts.get(ref)
        pins = {}
        if not footprint or not circuit.pins.get(ref):
            raise ValueError(ref+" 缺位号、封装或引脚")
        for number,_,_ in circuit.pins[ref]:
            state = circuit.read(ref,number,footprint)
            net = state["net"]
            if not net or state["note"] or not state["peers"] or number in pins:
                raise ValueError(state["pin"]+" 无法确认接线，需手工制定规则")
            role = "power" if net in power else "ground" if net in ground else "net:"+net
            roles[net] = pins[number] = role
        connectors.append(dict(ref=ref,footprint=footprint,pins=pins))
    if (set(power)|set(ground))-set(roles):
        raise ValueError("指定的电源或地不在所选接口中，请核实拼写")
    return dict(board=evidence["board"],baseline_sha256=source_hash,
                connectors=connectors,roles=roles)


def main():
    parser = argparse.ArgumentParser(description="由可信旧版提取封装、针号与网名，绑定工程摘要")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--project",type=Path,help="完整的本地文件夹工程中的 .eprj3")
    src.add_argument("--sample",choices=("base","dual"),help="回放仓库所附旧版示例")
    parser.add_argument("--board",default="Board1")
    parser.add_argument("--refs",nargs="+",required=True)
    parser.add_argument("--power",nargs="+",required=True,help="已确认的电源网名")
    parser.add_argument("--ground",nargs="+",required=True,help="已确认的地网名")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.out.suffix.lower()!=".json":
            raise ValueError("输出应为新的 .json 文件")
        if args.sample:
            source = "dual.json" if args.sample=="dual" else "captures.json"
            item = json.loads(Path(__file__).with_name(source).read_text(encoding="utf8"))[args.sample]
            ev, log = item["evidence"], item["log"]
            with tempfile.TemporaryDirectory() as temp:
                identifier = fingerprint(unpack(Path(temp),args.sample))
            if (ev["board"]!=args.board or identifier!=log["source_sha256"]
                    or digest(ev["netlist"].encode())!=log["net_sha256"]):
                raise ValueError("示例摘要或板名不匹配")
        else:
            log = {}
            ev = export(args.project,args.board,args.refs,log)
        rules = generate(ev,args.refs,args.power,args.ground,log["source_sha256"])
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as f:
            json.dump(rules,f,ensure_ascii=False,indent=2)
            f.write("\n")
        for c in rules["connectors"]:
            print(c["ref"],c["footprint"],len(c["pins"]),"针")
        print("已保存",args.out,"。请核对角色。未声明等价的新信号名将要求复核。")
    except FileExistsError:
        parser.error("输出文件已存在，请另选文件名，原规则未改动")
    except (ValueError,KeyError,TypeError,IndexError,OSError,StopIteration,subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
