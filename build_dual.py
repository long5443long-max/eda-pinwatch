"""Build the two-port regression set from the included four-pin reference."""
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from eda_bridge import OPEN, session, invoke, export, project_files
from make_cases import unpack

# Only the isolated copies created by this script are edited. Reuse J1's symbol.
CHANGE = OPEN + """
const ok=r=>{if(!r.ok) throw Error(JSON.stringify(r.error));return r.value};
const put=async(line,net)=>ok(await eda.sch_SourcePrimitiveWire.add({...ident,line,net}));
const op=__CLI__.args.op;
let count=0;
if(op==="dual"){
 const part="PZ254V-11-04P";
 const lib=(await eda.lib_Device.search(part)).find(v=>v.name===part);
 if(!lib)throw Error("本地器件库缺少 PZ254V-11-04P");
 const c=ok(await eda.sch_SourcePrimitiveComponent.add({...ident,libraryUuid:lib.libraryUuid,
   name:lib.name,designator:"J2",x:450,y:-510}));
 const pins=ok(await eda.sch_SourcePin.getGeometry({...ident,primitiveId:c.primitiveId}));
 for(const p of pins){
   const name=["3V3","UART_TX","UART_RX","GND"][Number(p.pinNumber)-1];
   if(p.x!==430 || !name) throw Error("J2 geometry");
   await put([p.x,p.y,350,p.y],name);
   count++;
 }
}else if(op==="restored"){
 await put([720,-400,640,-400],"3V3");
 count++;
}else{
 for(const w of wires){
   const line=w.getState_Line(), net=w.getState_Net();
   const [x,y]=line;
   const drop=op==="branch" && x===720 && y===-400 && net==="3V3";
   const swap=op==="port-swap" && x===430 && y< -450 && ["UART_TX","UART_RX"].includes(net);
   const merge=op==="merge" && net==="UART_RX";
   if(!(drop||swap||merge))continue;
   ok(await eda.sch_SourcePrimitiveWire.remove({...ident,primitiveId:w.getState_PrimitiveId()}));
   if(swap||merge) await put(line,net==="UART_RX"?"UART_TX":"UART_RX");
   count++;
 }
}
ok(await eda.sch_SourceDocument.waitForPersistReady({projectId:project.uuid}));
return count;
"""


def build(directory):
    unpack(directory, "base")
    captures = {}
    for name, expected in [("dual",4), ("branch",1), ("restored",1), ("port-swap",2), ("merge",3)]:
        parent = {"dual":"base","restored":"branch"}.get(name,"dual")
        folder = directory / name
        shutil.copytree(directory / parent, folder)
        project = next(folder.glob("*.eprj3"))
        with session(project) as sid:
            count = invoke(sid, CHANGE, board="Board1", op=name)
        if count != expected:
            raise ValueError((name,count))
        log = {}
        evidence = export(project, "Board1", ["J1","J2"], log)
        captures[name] = dict(evidence=evidence,log=log)
        print(name,log["net_sha256"][:12],evidence["netlist"].rsplit("]",1)[-1],flush=True)
    with ZipFile("dual.zip","w",compression=ZIP_DEFLATED) as z:
        for name in captures:
            for path in project_files(next((directory/name).glob("*.eprj3"))):
                z.write(path,path.relative_to(directory))
    Path("dual.json").write_text(json.dumps(captures,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        build(Path(d))
