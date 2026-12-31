"""Strict subset of Protel 2 plus single-sheet JLCEDA geometry."""
from collections import Counter
from math import isfinite


def parse(text, models=None):
    rows = [r.strip() for r in text.splitlines()]
    if not rows or rows.pop(0) != "PROTEL NETLIST 2.0":
        raise ValueError("不支持的网表头")
    parts, nets, by_pin = {}, {}, {}
    i = 0
    while i < len(rows):
        token = rows[i]
        i += 1
        if not token:
            continue
        if token not in ("[", "("):
            raise ValueError("网表分段错误")
        end = rows.index("]" if token == "[" else ")", i)
        block, i = rows[i:end], end+1
        if token == "[":
            if block[:1] != ["DESIGNATOR"] or block[2:3] != ["FOOTPRINT"] or len(block)<4:
                raise ValueError("器件缺少位号或封装字段")
            ref = block[1]
            if not ref or ref in parts:
                raise ValueError("空位号或位号重复")
            if models is not None:
                if len(block)<6 or block[4]!="PARTTYPE" or not block[5]:
                    raise ValueError("器件型号字段缺失："+ref)
                models[ref] = block[5]
            parts[ref] = block[3]
            continue
        if len(block)<2 or not block[0] or block[0] in nets:
            raise ValueError("网络为空或重名")
        name = block[0]
        members = nets[name] = set()
        for row in block[1:]:
            ref, _, number = row.split()[0].rpartition("-")
            key = (ref, number)
            if ref not in parts or not number or key in by_pin:
                raise ValueError("端点重复或无法定位："+row)
            members.add(key)
            by_pin[key] = name
    if not nets or not parts:
        raise ValueError("网表缺少器件或网络")
    return parts, nets, by_pin


def hits(point, wire):
    if not isinstance(wire,list) or len(wire)<4 or len(wire)%2:
        raise ValueError("线段坐标不完整")
    x,y = point
    for i in range(0, len(wire)-2, 2):
        a,b,c,d = wire[i:i+4]
        if (x-a)*(d-b) == (y-b)*(c-a) and (x-a)*(x-c)<=0 and (y-b)*(y-d)<=0:
            return True
    return False


def coordinates(values):
    return all(type(v) in (int,float) and abs(v)<1e12 and isfinite(v) for v in values)


class Circuit:
    def __init__(self, evidence, board):
        if evidence["board"] != board:
            raise ValueError("板名与规则不一致")
        self.models = {}
        self.parts, self.nets, self.index = parse(evidence["netlist"],self.models)
        self.pins, self.lines = evidence["pins"], evidence["lines"]
        for group in self.pins.values():
            for number,x,y in group:
                if not number or not coordinates([x,y]):
                    raise ValueError("无效引脚坐标或针号")
        if any(not coordinates(line) or len(line)<4 or len(line)%2 for line in self.lines):
            raise ValueError("无效导线坐标")
        self.pin_counts = Counter((ref,n) for ref,group in self.pins.items() for n,_,_ in group)
        self.points = Counter((x,y) for pins in self.pins.values() for _,x,y in pins)

    def locate(self, ref, number):
        points = [(x,y) for n,x,y in self.pins.get(ref,[]) if n==number]
        point = points[0] if len(points)==1 else None
        isolated = bool(point and self.lines and (ref,number) not in self.index
                        and self.points[point]==1 and not any(hits(point,w) for w in self.lines))
        return dict(pin=ref+"."+number,xy=list(point) if point else None,
                    net=self.index.get((ref,number)),isolated=isolated)

    def read(self, ref, number, footprint):
        key = (ref, number)
        name = self.index.get(key)
        peers = sorted(self.nets.get(name, set()) - {key})
        xy = [[x,y] for n,x,y in self.pins.get(ref,[]) if n==number]
        note = ""
        if ref not in self.parts:
            note = "位号缺失，请核对并提供 --map 旧位号=新位号"
        elif not footprint or self.parts[ref]!=footprint:
            note = "封装不符，请先确认物理针号"
        elif len(xy)!=1:
            note = "几何引脚缺失或重复，请核对符号"
        elif any(self.pin_counts[p] != 1 for p in peers):
            missing = [".".join(p) for p in peers if self.pin_counts[p] != 1]
            note = "对端引脚坐标缺失或重复，请核实 " + "、".join(missing)
        elif not peers:
            if not self.locate(ref,number)["isolated"]:
                note = "端点缺项或仍有连线，请检查原理图并重新导出"
        return dict(pin=ref+"."+number, net=name, peers=sorted(".".join(p) for p in peers),
                    xy=xy, footprint=self.parts.get(ref), note=note)


def classify(old, new, role, roles):
    if old["note"] or new["note"]:
        return 2, "待核实", old["note"] or new["note"]
    a, b = old["net"], new["net"]
    if not a or roles.get(a)!=role:
        return 2, "基准不明", "请核实旧板接线和规则中的角色"
    if not b:
        return 1, "引脚悬空", "原有连接消失，针位无导线或重叠引脚，请补线后复验"
    if a!=b and (role in ("power","ground") or roles.get(b) in ("power","ground")):
        return 1, "供电或地变化", "请复核电源标识、地和实测电压"
    if old["peers"]!=new["peers"]:
        return 1, "去向变化", "核实增减的端点和线束接法"
    if a==b:
        return 0, "一致", "角色和对端保持一致"
    if not roles.get(b):
        return 2, "角色未知", "请先在规则中核实新网名的信号角色"
    if roles[b]!=role:
        return 1, "角色冲突", "请核实信号方向"
    return 0, "仅改名", "信号角色相同，全部对端一致"


def continuity(old, a, b, mapping):
    # A pin designation can survive a device substitution. Do not infer equivalence.
    changed = []
    for pin in [old["pin"], *old["peers"]]:
        ref, number = pin.rsplit(".",1)
        ref2 = mapping.get(ref,ref)
        if (a.models.get(ref),a.parts.get(ref))!=(b.models.get(ref2),b.parts.get(ref2)):
            changed.append(ref)
    if changed:
        return "器件型号或封装变化，请核对 " + "、".join(sorted(set(changed))) + " 的引脚定义"


def diagnose(rows, a, b, mapping):
    """Distinguish a net merge from a swap. Group a shared lost branch once."""
    origins = {}
    for r in rows:
        if r["old"]["net"] and r["new"]["net"] and not (r["old"]["note"] or r["new"]["note"]):
            # Require all endpoints of both original networks to survive in one net.
            # A moved tap on a shared signal alone cannot establish a merge.
            old_net,new_net = r["old"]["net"],r["new"]["net"]
            members = {(mapping.get(ref,ref),pin) for ref,pin in a.nets[old_net]}
            if members <= b.nets[new_net]:
                origins.setdefault(new_net,set()).add(old_net)
    findings = {}
    for r in rows:
        if r["code"]!=1:
            continue
        old, new = r["old"]["net"], r["new"]["net"]
        sources = origins.get(new,set())
        if len(sources)>1:
            r.update(label="网络合并",advice="原来分离的 " + "、".join(sorted(sources)) +
                     " 现同网，请核查并网位置和信号方向")
            r.pop("partner",None)
        elif r["label"]=="去向变化" and r["lost"] and not r["gained"] and r["canonical"]:
            r.update(label="支路减少",advice="核对移出的端点 " + "、".join(r["lost"]))
        key = (old,new,r["label"],tuple(r["lost"]),tuple(r["gained"]))
        if key not in findings:
            locations = []
            for pin in r["lost"]:
                ref,num = pin.rsplit(".",1)
                locations.append(b.locate(mapping.get(ref,ref),num))
            findings[key] = dict(old=old,new=new,label=r["label"],pins=[],
                                 lost=r["lost"],gained=r["gained"],locations=locations)
        findings[key]["pins"].append(r["pin"])
    return list(findings.values())


def impact(row, refs, a, b, mapping):
    """Separate a change of other monitored taps from a local change of destination."""
    if (row["label"] not in ("去向变化","支路减少")
            or row["old"]["net"] != row["new"]["net"]
            or continuity(row["old"],a,b,mapping)):
        return "direct"
    own = row["pin"].rsplit(".",1)[0]
    changed = {pin.rsplit(".",1)[0] for pin in row["lost"]+row["gained"]}
    # Only infer shared impact if a stable non-port endpoint still anchors this net.
    anchored = any(pin.rsplit(".",1)[0] not in refs for pin in row["old"]["peers"])
    if anchored and changed and changed <= refs-{own}:
        return "shared"
    return "direct"


def compare(before, after, rules, mapping):
    if not isinstance(rules,dict) or not isinstance(rules.get("board"),str) or not rules["board"]:
        raise ValueError("请指定唯一板名")
    if not isinstance(rules.get("roles"),dict) or not isinstance(rules.get("connectors"),list):
        raise ValueError("规则缺少角色表或连接器清单")
    for c in rules["connectors"]:
        if not isinstance(c["pins"],dict) or not all(isinstance(v,str) and v.strip() for v in
                [c["ref"],c["footprint"],*c["pins"],*c["pins"].values(),*rules["roles"].values()]):
            raise ValueError("位号、封装、针号和角色需使用非空字符串")
    a, b = (Circuit(e,rules["board"]) for e in (before,after))
    cons, roles = rules["connectors"], rules["roles"]
    refs = [c["ref"] for c in cons]
    target = [mapping.get(ref,ref) for ref in refs]
    if (not refs or len(set(refs))!=len(refs) or len(set(target))!=len(refs)
            or set(mapping)-set(refs) or any(k!=v and (k in b.parts or v in a.parts)
                                            for k,v in mapping.items())):
        raise ValueError("接口映射为空、歧义或冲突，请提供一一对应的位号")
    rows = []
    reverse = dict(zip(target, refs))
    for c, other in zip(cons, target):
        group = []
        if not c["pins"]:
            raise ValueError("针号清单不能为空")
        for pin, role in c["pins"].items():
            old = a.read(c["ref"],pin,c["footprint"])
            new = b.read(other,pin,c["footprint"])
            canonical = sorted(reverse.get(r,r)+"."+p for r,p in
                               (x.rsplit(".",1) for x in new["peers"]))
            code, label, advice = classify(old,dict(new,peers=canonical),role,roles)
            if code==0:
                warning = continuity(old,a,b,mapping)
                if warning:
                    code,label,advice = 2,"器件变化",warning
            lost = sorted(set(old["peers"])-set(canonical)) if code==1 else []
            gained = sorted(set(canonical)-set(old["peers"])) if code==1 else []
            group.append(dict(lost=lost, gained=gained, pin=old["pin"], role=role, old=old, new=new,
                              canonical=canonical, code=code, label=label, advice=advice))
        for row in group:
            if row["label"]!="去向变化":
                continue
            matches = [q for q in group if q["code"]==1 and
                       row["canonical"]==q["old"]["peers"] and
                       q["canonical"]==row["old"]["peers"] and q["role"] not in ("power","ground")]
            if len(matches)==1 and row["role"] not in ("power","ground"):
                row.update(label="疑似互换", partner=matches[0]["pin"],
                           advice="与 "+matches[0]["pin"]+" 互换，请核对线束并复验")
        rows.extend(group)
    findings = diagnose(rows,a,b,mapping)
    monitored = set(refs)
    for row in rows:
        if row["code"] == 1:
            row["impact"] = impact(row, monitored, a, b, mapping)
            if row["impact"] == "shared":
                row["advice"] = "同网连带变化。非接口对端未变，请先查另一接口的针号"
    return dict(rows=rows,findings=findings,code=max(r["code"] for r in rows),
                added=sorted(b.nets.keys()-a.nets.keys()),removed=sorted(a.nets.keys()-b.nets.keys()))
