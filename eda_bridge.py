"""Isolated CLI sessions for JLCEDA Pro folder projects. No network client."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def digest(data):
    return sha256(data).hexdigest()


def project_files(project):
    root = project.parent
    if project.is_symlink() or not project.is_file() or project.suffix != ".eprj3":
        raise ValueError("需要本地 .eprj3 工程文件")
    if len(list(root.glob("*.eprj3"))) != 1:
        raise ValueError("同目录有多个工程，请拆分副本")
    if not (root / "sch").is_dir():
        raise ValueError("未找到 sch 目录，请复制整个工程")
    yield project
    for name in ("sch", "panel", "pcb"):
        folder = root / name
        if folder.is_symlink():
            raise ValueError("工程目录不允许符号链接")
        for f in sorted(folder.rglob("*")):
            if f.is_symlink():
                raise ValueError("工程中存在符号链接")
            if f.is_file() and f.suffix in {".ecfg", ".esch2", ".epcb2", ".epan2"}:
                yield f


def fingerprint(project):
    return digest(json.dumps([(p.relative_to(project.parent).as_posix(),
                               digest(p.read_bytes())) for p in project_files(project)],
                             separators=(",", ":")).encode())


def cli_path():
    mac = Path("Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro")
    return (os.environ.get("PINWATCH_EDA") or shutil.which("lceda-pro")
            or next((str(root / mac) for root in (Path.home(), Path("/"))
                     if (root / mac).is_file()), "lceda-pro"))


def call(*args):
    p = subprocess.run([cli_path(), *args], capture_output=True, timeout=100)
    try:
        payload = json.loads(p.stdout)
    except (ValueError, UnicodeError):
        raise ValueError(f"CLI {args[0]} 没有返回有效 JSON") from None
    if p.returncode or not payload.get("ok"):
        error = payload.get("error", {})
        raise ValueError(f"CLI {args[0]} 失败：{error.get('code')} {error.get('message','')[:160]}")
    return payload["value"]


@contextmanager
def session(project):
    result = call("open", "--path", str(project.resolve()), "--headless", "true", "--mode", "offline")
    sid = result["sessionId"]

    try:
        if not result.get("headless") or str(result.get("mode")).lower() != "offline":
            raise ValueError("未建立独立离线会话")
        if Path(result["path"]).resolve() != project.resolve():
            raise ValueError("会话路径与副本不符")
        import time
        for _ in range(10):
            if invoke(sid, "return Boolean((await eda.dmt_Project.getCurrentProjectInfo())?.uuid)"):
                break
            time.sleep(0.6)
        else:
            raise ValueError("离线工程载入超时")
        yield sid
    finally:
        call("session", "close", "--session", sid, "--destroy")


OPEN = """
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project?.uuid || !(await eda.dmt_Project.waitForReady(project.uuid,30000)))
  throw Error("工程未就绪");
const boards = await eda.dmt_Board.getAllBoardsInfo();
const matches = boards.filter(b=>b.name===__CLI__.args.board);
if(matches.length!==1) throw Error("板名未匹配，请核实 Board 名称");
const sch = matches[0].schematic;
if(!sch || sch.page.length!==1) throw Error("目前仅支持每板一张原理图页");
const page=sch.page[0], ident={projectId:project.uuid,schematicName:sch.name,pageName:page.name};
const tab=await eda.dmt_EditorControl.openDocument(page.uuid);
if (!tab || !await eda.dmt_EditorControl.activateDocument(tab)
    || !await eda.dmt_EditorControl.waitForDocumentReady(tab,30000))
  throw Error("图页未就绪");
const sync = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
if(!sync.ok) throw Error("画布尚未同步");
const comps=await eda.sch_PrimitiveComponent.getAll();
const wires=await eda.sch_PrimitiveWire.getAll();
"""
READ = OPEN + """
const pins={};
for (const c of comps) {
  const ref=c.getState_Designator();
  if (!ref) continue;
  if (Object.hasOwn(pins,ref)) throw Error("位号重复："+ref);
  const g=await eda.sch_SourcePin.getGeometry({...ident,primitiveId:c.getState_PrimitiveId()});
  if (!g.ok) throw Error("无法核实引脚："+ref);
  pins[ref]=g.value.map(p=>[p.pinNumber,p.x,p.y]);
}
const netlist=await eda.sch_Netlist.getNetlist("Protel2");
if(!netlist || typeof netlist!=="string") throw Error("空网表");
return {board:matches[0].name, sheet:sch.name+"/"+page.name, pins,
        lines:wires.map(w=>w.getState_Line()),netlist};
"""


def invoke(sid, code, **params):
    return call("invoke", "--session", sid, "--code", code,
                "--args", json.dumps(params, ensure_ascii=False))


def export(project, board, refs, log):
    """Never open the user's source tree. Validate both source and copy."""
    project = Path(project)
    before = fingerprint(project)
    log.update(project=project.name, source_sha256=before, board=board, step="版本检查")
    try:
        doctor = call("doctor")
        if not doctor.get("connected") or not doctor.get("versionMatch"):
            raise ValueError("请先打开嘉立创专业版并确认 CLI doctor 版本匹配")
        log.update(version=doctor["bridgeVersion"], step="复制工程")
        with tempfile.TemporaryDirectory(prefix="pinwatch-") as root:
            for p in project_files(project):
                dest = Path(root) / p.relative_to(project.parent)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dest)
            clone = Path(root) / project.name
            if fingerprint(clone) != before:
                raise ValueError("副本不完整，停止导出")
            log["step"] = "打开离线副本"
            with session(clone) as sid:
                log["step"] = "图页就绪、同步与导出"
                evidence = invoke(sid, READ, board=board, refs=sorted(set(refs)))
        log.update(step="已导出", sheet=evidence["sheet"],
                   net_sha256=digest(evidence["netlist"].encode()))
        return evidence
    finally:
        log["original_unchanged"] = fingerprint(project) == before
        if not log["original_unchanged"]:
            raise ValueError("比对期间工程内容发生变化，请保存并重试")
