"""Strict subset of Protel 2 plus single-sheet JLCEDA geometry."""
from collections import Counter


def parse(text):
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


class Circuit:
    def __init__(self, evidence, board):
        if evidence["board"] != board:
            raise ValueError("板名与规则不一致")
        self.parts, self.nets, self.index = parse(evidence["netlist"])
        self.pins, self.lines = evidence["pins"], evidence["lines"]
        self.points = Counter((x,y) for pins in self.pins.values() for _,x,y in pins)

    def read(self, ref, number, footprint):
        key = (ref, number)
        name = self.index.get(key)
        peers = sorted(self.nets.get(name, set()) - {key})
        xy = [(x,y) for n,x,y in self.pins.get(ref,[]) if n==number]
        note = ""
        if ref not in self.parts:
            note = "位号缺失，请核对并提供 --map 旧位号=新位号"
        elif not footprint or self.parts[ref]!=footprint:
            note = "封装不符，请先确认物理针号"
        elif len(xy)!=1:
            note = "几何引脚缺失或重复，请核对符号"
        elif not peers:
            if (name or not self.lines or self.points[xy[0]]!=1 or
                any(hits(xy[0], wire) for wire in self.lines)):
                note = "端点缺项或仍有连线，请检查原理图并重新导出"
        return dict(pin=ref+"."+number, net=name, peers=[".".join(p) for p in peers],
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
            group.append(dict(pin=old["pin"], role=role, old=old, new=new,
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
    return dict(rows=rows,code=max(r["code"] for r in rows),
                added=sorted(b.nets.keys()-a.nets.keys()),removed=sorted(a.nets.keys()-b.nets.keys()))
