"""Self-contained report. No JavaScript, remote fonts or network requests."""
from html import escape

STATUS = ["范围内未发现风险", "发现接线风险", "证据不足"]
COLORS = ["#197761","#bb4529","#955e00"]
CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f3f5f3;color:#112f38;font:16px/1.55 -apple-system,'PingFang SC','Microsoft YaHei',sans-serif}
main{max-width:1180px;margin:auto;padding:20px 28px 44px} header,.spread{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
header{margin:0 0 18px;color:#426169;font-size:14px}header b{font-size:20px;color:#0f3840}
code,.mono{font-family:Menlo,Consolas,monospace}header code{font-size:14px;letter-spacing:2px}
.hero{background:#10373e;border-radius:18px;color:white;display:flex;padding:26px 34px;gap:16px;align-items:center}
.lead{flex:1;min-width:0}.hero p{color:#d8e8e8;margin:0}.hero small{letter-spacing:1px;font-weight:bold}
h1{font-size:34px;line-height:1.2;margin:14px 0} h2{font-size:19px;margin:18px 0 12px}
svg{width:42%;max-width:460px}svg text{font:14px Menlo,monospace;fill:#f0fcfb}
section,details{background:white;border:1px solid #d8e2df;border-radius:14px;overflow:auto}
table{width:100%;border-collapse:collapse;text-align:left;min-width:840px}
td,th{padding:12px 16px;border-bottom:1px solid #e2e9e6}th{font-size:14px;color:#46616a;background:#e9f0ee}
tr:last-child td{border:0}td{font-size:15px}td b{display:block;font-size:16px}
td small{display:block;font-size:14px;color:#4c6870}tr.r1{background:#fff4ed}tr.r2{background:#fff9eb}
.pill{font-weight:bold;white-space:nowrap}summary{cursor:pointer;font-weight:bold}
details{margin:14px 0;padding:13px 18px}pre{white-space:pre-wrap;font-size:13px}*{overflow-wrap:anywhere}
footer,.spread{font-size:14px;color:#4d696b}footer{margin-top:12px}
@media(max-width:760px){main{padding:14px}.hero{flex-direction:column;align-items:stretch;padding:22px}svg{width:100%}h1{font-size:27px}}
section.focus{padding:18px 20px;margin:18px 0;border-left:5px solid #bd492b}
.focus h2{margin:0 0 4px}.focus p{margin:4px 0 8px}.focus small{color:#536d72}
.twins{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}
.twins svg{width:100%;max-width:none;border:1px solid #e1e8e5;border-radius:10px;background:#f7faf8}
.twins svg text{font-size:13px;fill:#405d63}
.diff{font:13px Menlo,monospace;color:#994024;margin-top:6px}
@media(max-width:650px){.twins{grid-template-columns:1fr}td,th{padding:9px}}
@media print{body{background:white}*{print-color-adjust:exact}main{padding:0}table{min-width:0}td,th{padding:6px}}
"""


def e(s):
    return escape(str(s))


def diagram(rows):
    # Right column is the NEW connector position reached by each OLD destination.
    if not rows or len(rows)>8 or any(r["code"]==2 for r in rows):
        return ""
    labels = [r["pin"] for r in rows]
    parts = ['<text x="0" y="15">旧版针位</text><text x="302" y="15">新版针位</text>']
    for i,r in enumerate(rows):
        dest = labels.index(r.get("partner",r["pin"]))
        y,t = 38+i*26,38+dest*26
        col = "#ffa178" if r["code"] else "#72dfc3"
        if "partner" in r or r["old"]["peers"]==r["canonical"]:
            parts.append(f'<path d="M94 {y} C173 {y},205 {t},280 {t}" fill="none" stroke="{col}" stroke-width="3"/>')
        else:
            parts.append(f'<path d="M94 {y}h65 M215 {y}h65" stroke="{col}" stroke-dasharray="6 4" stroke-width="3"/><text x="182" y="{y+4}">×</text>')
        parts.append(f'<circle cx="94" cy="{y}" r="5" fill="{col}"/><circle cx="280" cy="{y}" r="5" fill="{col}"/>'
                     f'<text x="0" y="{y+5}">{e(r["pin"])}</text><text x="302" y="{y+5}">{e(r["new"]["pin"])}</text>')
    return f'<svg viewBox="0 0 390 {32+26*len(rows)}" aria-label="两版相同对端的针位对应图，断线表示对端变化">'+"".join(parts)+"</svg>"


def connection(obj):
    return (f'<b class="mono">{e(obj["net"] or "—")}</b>'
            f'<small class="mono">{e(" · ".join(obj["peers"]) or "—")}</small>')


def window(ev,pin,coords,caption,is_lost):
    """Draw only a cropped area of the exported single sheet, in the CLI coordinate frame."""
    x,y = coords
    def point(a,b):
        return 240+(a-x)*4,85-(b-y)*4
    items = [f'<svg viewBox="0 0 480 160" role="img" aria-label="{e(caption)} {e(pin)}">',
             f'<text x="14" y="21">{e(caption)} · {e(pin)} ({x}, {y})</text>',
             '<svg x="0" y="30" width="480" height="130" viewBox="0 30 480 130" overflow="hidden">']
    for wire in ev["lines"]:
        xy = [point(a,b) for a,b in zip(wire[::2],wire[1::2])]
        if min(t[0] for t in xy)>480 or max(t[0] for t in xy)<0:
            continue
        if min(t[1] for t in xy)>160 or max(t[1] for t in xy)<30:
            continue
        pts = " ".join(f"{a},{b}" for a,b in xy)
        items.append(f'<polyline points="{pts}" fill="none" stroke="#28846c" stroke-width="3"/>')
    for ref,pins in ev["pins"].items():
        for n,a,b in pins:
            u,v=point(a,b)
            if not (0<=u<=480 and 30<=v<=160):
                continue
            name=ref+"."+n
            col="#bd492b" if is_lost and pin==name else "#175867"
            items.append(f'<circle cx="{u}" cy="{v}" r="5" fill="{col}"/>'
                         f'<text x="{u+16}" y="{v+4}">{e(name)}</text>')
    ring="#bd492b" if is_lost else "#175867"
    items.append(f'<circle cx="240" cy="85" r="11" fill="none" stroke="{ring}" stroke-width="2"/></svg></svg>')
    return "".join(items)


def focus(data):
    snippets=[]
    for f in data.get("findings",[]):
        for loc in f["locations"]:
            if not loc["isolated"]:
                continue
            idx=f["locations"].index(loc)
            old_pin=f["lost"][idx]
            ref,number=old_pin.rsplit(".",1)
            before,after=[data["sources"][s]["evidence"] for s in ("旧版","新版")]
            coords=[(x,y) for n,x,y in before["pins"].get(ref,[]) if n==number]
            if len(coords)!=1:
                continue
            xy=loc["xy"]
            snippets.append(f'<section class="focus"><h2>优先核对 {e(loc["pin"])} · {e(f["old"])}</h2>'
                f'<p>新版针位没有导线或重叠引脚。影响 {e("、".join(f["pins"]))}。</p>'
                f'<small>{e(after["sheet"])}　·　新版坐标 ({xy[0]}, {xy[1]})　·　按导出的几何数据绘制，仅显示针位和导线</small>'
                '<div class="twins">'+window(before,old_pin,coords[0],"旧版",False)+
                window(after,loc["pin"],xy,"新版",True)+'</div></section>')
    return "".join(snippets)


def difference(row):
    changes = []
    for field,verb in (("lost","移出"),("gained","移入")):
        if row.get(field):
            changes.append(verb+" "+" · ".join(row[field]))
    return "".join(f'<div class="diff">{e(line)}</div>' for line in changes)


def render(data):
    rows,code = data["rows"],data["code"]
    risks = [r["pin"] for r in rows if r["code"]==1]
    unknown = sum(r["code"]==2 for r in rows)
    summary = data.get("error") or f"已查 {len(rows)} 针　风险 {len(risks)}　待核实 {unknown}"
    if risks:
        summary += "　/　"+", ".join(risks)
    ink = ["#7ae2c5","#ffa178","#ffd181"][code]
    pieces = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>改板哨兵 · {STATUS[code]}</title><style>{CSS}</style><main>
<header><b>改板哨兵　<code>PINWATCH</code></b><span>{e(data["mode"])}　/　{e(data["case"])}　·　{e(data["time"][:19].replace("T"," "))}</span></header>
<div class="hero"><div class="lead"><small style="color:{ink}">EXIT 0{code}　 /　{e(data.get("rules",{}).get("board",""))}　·　接口复核</small>
<h1>{STATUS[code]}</h1><p>{e(summary)}</p></div>{diagram(rows)}</div>"""]
    if rows:
        pieces.append(focus(data))
        pieces.append(f"""<div class="spread"><h2>物理针号与完整对端</h2><span>全板网名　新增 {e("、".join(data["added"]) or "0")}　消失 {e("、".join(data["removed"]) or "0")}</span></div>
<section><table><thead><tr><th>旧版针号</th><th>旧网名 / 对端</th><th>新网名 / 对端</th><th>判断</th><th>复核建议</th></tr></thead><tbody>""")
        for r in rows:
            tint = COLORS[r["code"]]
            pin = r["pin"] if r["new"]["pin"]==r["pin"] else r["pin"]+" → "+r["new"]["pin"]
            pieces.append(f"""<tr class="r{r["code"]}"><td class="mono"><b>{e(pin)}</b></td>
<td>{connection(r["old"])}</td><td>{connection(r["new"])}</td>
<td class="pill" style="color:{tint}">{e(r["label"])}</td><td>{e(r["advice"])}{difference(r)}</td></tr>""")
        pieces.append("</tbody></table></section>")
    pieces.append("<details><summary>查看工程摘要、导出日志与原始网表</summary>")
    for side,src in data["sources"].items():
        info = "\n".join(f"{k}   {v}" for k,v in src["log"].items())
        net = src.get("evidence",{}).get("netlist","本次没有网表")
        pieces.append(f"<h3>{e(side)}</h3><pre>{e(info)}</pre><details><summary>Protel 2</summary><pre>{e(net)}</pre></details>")
    pieces.append("</details><footer>连线表示两版中对端相同的针位，断开表示对端发生变化。仅核对已配置的原理图连接。插头方向、实物接线和实际电压需另行验证。</footer></main></html>")
    return "".join(pieces)
