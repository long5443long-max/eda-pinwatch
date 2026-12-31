"""Single-file, script-free comparison of three real candidates for the same change."""
from recheck import page, panel, reconcile
from report import e

STYLES = """
body{background:#f3f6f5}main{max-width:1110px}header{margin:0 0 10px}
.intro{padding:8px 0 18px}.intro h1{font-size:clamp(24px,4vw,35px);margin:0 0 8px}
.intro p{margin:0;color:#436269}
.pick{position:absolute;opacity:0;width:1px;height:1px}
.tabs{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:15px}
.tabs label{border-radius:10px;border:1px solid #c6d7d5;cursor:pointer;padding:11px 15px;color:#30535b;background:white;font-weight:650}
.tabs label:hover{border-color:#157865}.tabs span{font:14px Menlo,monospace;margin-right:10px}
.choice{display:none}.card{display:grid;grid-template-columns:40% 60%;border-radius:16px;background:#0d333c;
color:#effafa;align-items:center;padding:18px 20px;gap:0}
.card h2{font-size:23px;line-height:1.35;margin:9px 0}.card p{margin:0;color:#d1e3e4;font-size:15px}
.card small{color:#76e1c3;letter-spacing:1px;font-weight:bold}.card .warn{color:#ffb48e}
.card svg{width:100%;max-width:none}.card svg text{font:14px Menlo,monospace}
.card article{padding:0 8px}.key{display:block;color:#537076;font-size:13px;margin-top:8px}
.score{margin:12px 0}.score div{padding:10px 16px}.score b{display:inline-block;margin-left:10px;font-size:22px}
.score small{display:block;margin-top:3px;font:13px Menlo,monospace}
.choice .hero{display:none}
@media(max-width:760px){.card{grid-template-columns:1fr;padding:16px 12px}.card svg{margin-top:14px}
.tabs label{padding:9px;font-size:14px}.tabs span{display:block}.score{gap:5px}
.score div{min-width:0;padding:9px;font-size:13px}.score small{font-size:11px}.score b{font-size:18px;margin-left:3px}}
"""


def traces(d):
    """Draw actual memberships. Curves stand for shared nets, never PCB routing."""
    out=['<svg viewBox="0 0 520 185" role="img" aria-label="候选版信号和模拟供电连接，详细对端见下表">']
    for x,name in ((61,"J1"),(260,"U1"),(459,"J2")):
        out.append(f'<text x="{x}" y="19" text-anchor="middle" style="fill:#96b5bd">{name}</text>')
    pins = {"U1.5":50,"U1.8":105,"U1.9":160}
    boxes = [(260,y,pin,"#b5dce0") for pin,y in pins.items()]
    for row in d["rows"]:
        pin = row["pin"]
        if pin.endswith(".4"):
            continue
        left = pin.startswith("J1.")
        y = 50+55*(int(pin[-1])-1)
        start,end = (105,214) if left else (415,306)
        for peer in row["after"]["peers"]:
            if peer not in pins:
                continue
            target = pins[peer]
            color = "#63dfbd" if target==y else "#ff976e"
            out.append(f'<path d="M{start} {y} C{start*.45+end*.55} {y} {end*.45+start*.55} {target} {end} {target}" '
                       f'fill="none" stroke="{color}" stroke-width="3.2"/>')
        boxes.append((61 if left else 459,y,pin,"#ffac87" if row["state"]=="introduced" else "#7de2c8"))
    for x,y,label,color in boxes:
        out.append(f'<rect x="{x-45}" y="{y-17}" width="90" height="34" rx="8" fill="#174651" stroke="{color}"/>'
                   f'<text x="{x}" y="{y+5}" text-anchor="middle">{e(label)}</text>')
    return "".join(out)+"</svg>"


def experiment(records):
    examples = [
        ("port-swap","补线后换针","供电恢复，J2 收发接反",
         "先看右侧的交叉线。J2.2 现在接 U1.9，J2.3 接 U1.8。左侧 J1 到芯片的去向未变，但同网上的 J2 针号变了。",
         ["J1.2","J1.3","J2.2","J2.3"],["J1.2","J1.3"]),
        ("merge","补线后并网","供电恢复，收发信号并网",
         "沿任一信号针都能走到 U1.8 和 U1.9。原先分开的两个网络合成了一个。只调换插针不能恢复网络隔离。",
         ["J1.2","J1.3","J2.2","J2.3"],[]),
        ("restored","只补回支路","八针与基准一致",
         "J1.1 和 J2.1 重新接到 U1.5，原有 U1.16 也保留。两路收发和地线均与基准一致。仍需核对实物方向和电平。",
         [],[])]
    styles,buttons,labels,articles = [STYLES],[],[],[]
    results = {}
    for i,(key,name,title,text,new,shared) in enumerate(examples):
        d = results[key] = reconcile(records["branch"],records[key])
        if (d["code"]!=int(bool(new)) or d["resolved"]!=["J1.1","J2.1"]
                or d["introduced"]!=new or d["shared"]!=shared or d["remaining"]):
            raise ValueError("候选版不符合预期："+key)
        styles.append(f"#v{i}:checked ~ #case{i}{{display:block}}"
                      f"#v{i}:checked ~ .tabs [for=v{i}]{{background:#116858;color:white;border-color:#116858}}"
                      f"#v{i}:focus-visible ~ .tabs [for=v{i}]{{outline:3px solid #3673b8}}")
        buttons.append(f'<input class="pick" type="radio" name="candidate" id="v{i}"'+
                       (' checked' if i==0 else '')+'>')
        labels.append(f'<label for="v{i}"><span>0{i+1}</span>{name}</label>')
        code = d["code"]
        articles.append(f'<div id="case{i}" class="choice"><div class="card"><article>'
                        f'<small class="{"warn" if code else ""}">EXIT 0{code}　/　{e(d["mode"])}</small>'
                        f'<h2>{title}</h2><p>{text}</p></article>{traces(d)}</div>'
                        '<small class="key">按候选版网表连线。橙线标出偏离基准的连接。图中省略地线和 U1.16，完整对端见下表。</small>'
                        +panel(d, compact=True)+'</div>')
    content = ('<style>'+"".join(styles)+'</style><div class="intro"><h1>补好供电线，就能沿用旧线束吗？</h1>'
               '<p>改动版丢了 U1.5 供电支路，影响两个接口。切换三个候选版，看看还要查哪一针。</p></div>'
               +"".join(buttons)+'<div class="tabs">'+"".join(labels)+'</div>'+"".join(articles))
    return page(content),results
