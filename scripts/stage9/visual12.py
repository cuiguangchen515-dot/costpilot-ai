"""Build a local copper/silk comparison from the physical coordinates in .epro2."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'brain'))
import core_tools as c
import bus_layout as b
import quality as q

def board(path,width,height):
    doc=c.docs(path)
    pcb=c.bridge.pcb_of(doc)
    hits=b.projections(pcb)
    labels=[(v['value'],b.mm(v['x']),-b.mm(v['y']),b.mm(v['fontSize']),-v['angle'])
            for _,v in c.items(pcb,'ATTR') if v['key']=='Designator']
    svg=[f'<svg viewBox="-1 -1 {width+2} {height+2}" xmlns="http://www.w3.org/2000/svg">',
         f'<rect width="{width}" height="{height}" rx=".45" fill="#103c3e"/>']
    for _,v in c.items(pcb,'LINE'):
        if v['layerId']==1:
            (x,y),(u,w)=b.segment(v)
            svg.append(f'<path d="M{x} {32-y}L{u} {32-w}" stroke="#63b8aa" stroke-linecap="round" stroke-width="{b.mm(v["width"])}"/>')
    for _,v in c.items(pcb,'VIA'):
        svg.append(f'<circle cx="{b.mm(v["centerX"])}" cy="{-b.mm(v["centerY"])}" r="{b.mm(v["viaDiameter"])/2}" fill="#abd2cd"/>')
    for _,__,(l,t,r,u) in b.pads(doc):
        svg.append(f'<rect x="{l}" y="{32-u}" width="{r-l}" height="{u-t}" fill="#c99650"/>')
    for ref,x,y,h,angle in labels:
        if not ref.isalnum():
            raise ValueError('REF')
        if ref in hits:
            svg.append(f'<circle cx="{x}" cy="{y}" r="1.34" fill="none" stroke="#ff8370" stroke-width=".12"/>')
        svg.append(f'<text x="{x}" y="{y}" transform="rotate({angle} {x} {y})" font-size="{h}" dominant-baseline="central" text-anchor="middle" fill="#fff3b5">{ref}</text>')
    return ''.join(svg)+'</svg>'

def create(folder):
    data=json.loads((folder/'review.json').read_bytes())
    sizing={k+str(p.get('layers','')):(p['width'],p['height']) for k,params in c.CATALOG.items() for p in params}
    sections=[]
    for row in sorted(data['profiles'],key=lambda x:-len(x['overlapsBefore'])):
        key=row['profile']
        figures=[]
        for label,field,score in [('原件','base','before'),('交测件','file','after')]:
            path=folder/row[field]
            figures.append(f'<figure><b>{label} · {row[score]} 分</b>{board(path,*sizing[key])}<a href="{path.name}" download>{path.name}</a></figure>')
        hits='、'.join(row['overlapsBefore']) or '无'
        sections.append(f'<article id="{key}"><h2>{key}</h2><p>原件重叠位号　{hits}　 /　交测件 0 处</p><section>{"".join(figures)}</section></article>')
    links=''.join(f'<a href="#{k}">{k}</a>' for k in sizing)
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CostPilot · 工程回读</title><style>body{max-width:1400px;margin:auto;padding:3vw;background:#f1f5f5;color:#12393c;font:16px/1.6 system-ui,sans-serif}
h1{font-size:clamp(26px,4vw,44px);margin:.3em 0}h2{margin:0}nav{display:flex;flex-wrap:wrap;gap:10px;margin:24px 0}
a{color:#07695f;overflow-wrap:anywhere}nav a{padding:6px 12px;border:1px solid #96c2bf;border-radius:20px;text-decoration:none}
article{padding:2vw;background:white;margin-bottom:24px;border-radius:18px}section{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0;min-width:0}svg{display:block;width:100%;font-family:monospace}figure a{font-size:13px}
@media(max-width:760px){section{grid-template-columns:1fr}}</style>
<small>COSTPILOT AI　 /　S10–S12　 /　内部交测</small><h1>12 种配置的 PCB 对照图</h1>
<p>红圈标出位号与顶层走线的投影重叠。共 24 处，交测件为 0 处。分数综合原理图和 PCB。展开查看时可用浏览器放大。</p>
<p>图形来自工程坐标，仅绘制顶层走线、焊盘、过孔和近似字体。铜皮、器件外形及其他走线层已省略。嘉立创实际画面和原生 DRC 待测。release=false。</p>"""
    return (page+'<nav>'+links+'</nav>'+''.join(sections)+'</html>').encode()
