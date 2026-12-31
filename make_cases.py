"""Rebuild sample variants in new, disposable directories only."""
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from eda_bridge import OPEN, session, invoke, export, project_files

MODIFY = OPEN + """
const op=__CLI__.args.op;
const ok=r=>{if(!r.ok) throw Error(JSON.stringify(r.error));return r.value};
let changed=0;
if(op==="ref"){
  const c=comps.find(c=>c.getState_Designator()==="J1");
  ok(await eda.sch_SourcePrimitiveComponent.update({...ident,primitiveId:c.getState_PrimitiveId(),designator:"J7"}));
  changed++;
} else {
  for (const w of wires){
    const line=w.getState_Line(), name=w.getState_Net();
    const atJ=line[0]===430, id=w.getState_PrimitiveId();
    let net=name;
    if (op==="power" && name==="3V3") net="5V";
    if (op==="rename" && name==="UART_TX") net="DEBUG_TX";
    if (op==="swap" && atJ) net=({UART_TX:"UART_RX",UART_RX:"UART_TX"})[name]??name;
    if (op==="ground" && atJ && name==="GND") net=null;
    if (net===name) continue;
    ok(await eda.sch_SourcePrimitiveWire.remove({...ident,primitiveId:id}));
    if(net) ok(await eda.sch_SourcePrimitiveWire.add({...ident,line,net}));
    changed++;
  }
}
ok(await eda.sch_SourceDocument.waitForPersistReady({projectId:project.uuid}));
return changed;
"""

def build(folder):
    snapshots = {}
    for case in ["base","same","swap","ground","ref","rename","power","fixed"]:
        path = folder / case
        if case != "base":
            shutil.copytree(folder / ("swap" if case == "fixed" else "base"), path)
        src = next(path.glob("*.eprj3"))
        if case not in ("base","same"):
            op = "swap" if case == "fixed" else case
            with session(src) as sid:
                changed = invoke(sid, MODIFY, board="Board1", op=op)
            if changed != dict(swap=2,ground=1,ref=1,rename=2,power=3)[op]:
                raise ValueError((case,changed))
        log = {}
        evidence = export(src, "Board1", ["J1","J7"], log)
        print(case, evidence["netlist"].split("]")[-1].replace("\r\n"," ")[:450], flush=True)
        snapshots[case] = dict(log=log, evidence=evidence)
        (folder / (case+".json")).write_text(json.dumps(snapshots[case], ensure_ascii=False), encoding="utf8")
    with ZipFile("boards.zip","w",compression=ZIP_DEFLATED) as z:
        for case in snapshots:
            for f in project_files(next((folder/case).glob("*.eprj3"))):
                z.write(f,f.relative_to(folder))
    Path("captures.json").write_text(json.dumps(snapshots, ensure_ascii=False, indent=2)+"\n",encoding="utf8")


DUAL = ("branch", "restored", "port-swap", "merge")


def unpack(folder, case):
    archive = "dual.zip" if case in DUAL or case == "dual" else "boards.zip"
    with ZipFile(Path(__file__).with_name(archive)) as z:
        for member in z.infolist():
            if not member.filename.startswith(case+"/"):
                continue
            path = Path(member.filename)
            if ".." in path.parts or "\\" in member.filename or member.file_size > 2000000:
                raise ValueError("无效案例文件")
            out = folder / path
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as f:
                f.write(z.read(member))
    return next((folder / case).glob("*.eprj3"))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        unpack(Path(tmp),"base")
        build(Path(tmp))
