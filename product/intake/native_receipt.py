"""Build a private, offline human-review page. Never sign for a reviewer."""
import argparse,base64,binascii,hashlib,html,json,struct,zlib,zipfile
from pathlib import Path
from datetime import datetime,timezone,timedelta
BASE=Path(__file__).resolve().parent
SLOTS={'erc':'原理图 ERC 四类均为 0','first':'首次 DRC 126 项，无问题',
       'closed':'已关闭原理图和 PCB 标签','reopened':'同一工程重开两个标签',
       'second':'重开后 DRC 126 项，无问题','nets':'飞线 0，计数清晰可见'}
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(name):return json.loads((BASE/name).read_bytes())
def png(raw):
    need(raw[:8]==b'\x89PNG\r\n\x1a\n' and len(raw)<=18000000,'PNG signature/size')
    chunks=[];offset=8;payload=[]
    while offset<len(raw):
        need(offset+12<=len(raw),'short PNG')
        length,tag=struct.unpack_from('>I4s',raw,offset)
        end=offset+8+length
        need(end+4<=len(raw) and binascii.crc32(raw[offset+4:end])==int.from_bytes(raw[end:end+4],'big'),'PNG CRC')
        data=raw[offset+8:end]
        if tag==b'IHDR':
            need(not chunks and length==13,'IHDR')
            w,h,bits,mode,comp,filt,interlace=struct.unpack('>IIBBBBB',data)
            need(w>=600 and h>=360 and w*h<=18000000 and bits==8 and mode in (2,6)
                 and not(comp or filt or interlace),'需要原始 RGB/RGBA 8 位非隔行 PNG')
        if tag==b'IDAT':payload.append(data)
        if tag==b'IEND':need(not length and end+4==len(raw),'PNG trailing data')
        chunks.append(tag);offset=end+4
        need(len(chunks)<6000,'too many chunks')
    need(chunks and chunks[0]==b'IHDR' and chunks[-1]==b'IEND' and payload,'PNG incomplete')
    stride=1+w*(4 if mode==6 else 3)
    stream=zlib.decompressobj()
    decoded=stream.decompress(b''.join(payload),stride*h+1)
    need(len(decoded)==stride*h and stream.eof and not stream.unused_data
         and all(b<5 for b in decoded[::stride]),'PNG data')
    return sha(decoded)

def register(key,path):
    prev=load('Native_evidence.json')
    boards=load('Evidence/JointRun.json')['boards']
    banned={b['pngSHA256'] for b in boards.values()}
    original=key=='Eight'
    if original:
        project=prev['record']['project']
        link=prev['readback']
        digest=prev['record']['sourceSHA256']
        if path.suffix.lower()=='.html':
            import re
            need(path.stat().st_size<=2500000,'核图文件过大')
            raw=re.findall(r'data:image/png;base64,([A-Za-z0-9+/=]+)"',path.read_text('utf8'))
            need(len(raw)==6,'核图页图像数不符')
            files={k+'.png':base64.b64decode(x,validate=True) for k,x in zip(SLOTS,raw)}
            need(all(sha(v)==prev['files'][k] for k,v in files.items()),'核图页图像摘要不符')
        else:
            need(path.is_file() and path.stat().st_size<20000000 and sha(path.read_bytes())==prev['returnedNativeSHA256'],'八模块原始 NativeReview.zip 摘要不符')
            with zipfile.ZipFile(path) as z:
                need(sorted(z.namelist())==sorted(prev['files']),'文件清单不符')
                files={k:z.read(k) for k in z.namelist()}
            need({k:sha(v) for k,v in files.items()}==prev['files'],'原件摘要不符')
    else:
        board=boards[key];project=board['board'].split('.')[0]
        digest=board['sourceSHA256'];link=board['readback']
        banned.update(v for k,v in prev['files'].items() if k.endswith('.png'))
        files={}
        for k in SLOTS:
            f=path/(k+'.png')
            need(not f.is_symlink() and f.is_file() and f.stat().st_size<=18000000,'缺少或无效 '+f.name)
            files[f.name]=f.read_bytes()
    source=BASE/('Mixed' if original else 'Cases')/(project+'.epro2')
    need(sha(source.read_bytes())==digest and link['status']=='MATCH','工程摘要不符')
    photos={k:files[k+'.png'] for k in SLOTS}
    ids={k:sha(v) for k,v in photos.items()}
    need(not banned.intersection(ids.values()) and len({png(v) for v in photos.values()})==6,
         '重复截图、其他工程或单纯 PCB 渲染图')
    return dict(project=project,inputSHA256=digest,readback=link,panels=ids,release=False),photos

def verify(meta,record):
    need(set(record)==set(meta)|{'reviewer','checked','date','statement'}
         and all(record[k]==v for k,v in meta.items()) and record['release'] is False,'签收与工程不符')
    need(record['checked']==list(SLOTS) and record['statement']=='HUMAN_PANEL_REVIEW_ONLY','未逐一核图')
    who=record['reviewer']
    need(type(who)==str and 2<=len(who.strip())<=60 and who.isprintable() and
         who.strip().lower() not in ('unknown','none','n/a','pending','待定','未签收'),'审核人不完整')
    d=datetime.strptime(record['date'],'%Y-%m-%d').date()
    need('2026-12-31'<=d.isoformat()<=datetime.now(timezone(timedelta(hours=8))).date().isoformat(),'日期不符')
    print('记录与原图摘要相符。人工声明，未验证签字人身份，未批准发布。')

def page(meta,photos):
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>CostPilot · 原生面板核图</title>
<style>body{margin:auto;max-width:1080px;padding:24px;background:#f2f6fa;color:#152e43;font:16px/1.7 system-ui}small{overflow-wrap:anywhere;color:#4f6576}article,aside{background:white;border:1px solid #c6d8df;border-radius:14px;margin:22px 0;padding:20px}section{overflow:auto}img{max-width:100%;cursor:zoom-in}img.big{max-width:none;cursor:zoom-out}input,button{font:inherit;padding:8px;margin:8px}input[type=checkbox]{transform:scale(1.4)}button{background:#075c54;color:white;border:0;border-radius:6px}button:disabled{background:#758690}h1{font-size:26px}b{color:#075c54}</style>
<b>COSTPILOT　/　仅本机 · 待人工核图</b><h1>"""+html.escape(meta['project'])+"""</h1>
<p>点图看原尺寸。请按工程名、检查范围、时间先后及结果逐项核对。看不清或无法关联到本工程时，请保持未选。签收仅覆盖六张原图，不含导入瞬间、报价、器件或发布许可。含私有工程截图，请勿上传公开仓库。</p>
<small>输入工程 SHA-256　"""+meta['inputSHA256']+'</small>'
    for j,(k,title) in enumerate(SLOTS.items(),1):
        src=base64.b64encode(photos[k]).decode()
        page+=f'<article><b>0{j} / 06　{title}</b><section><img alt="{title}" src="data:image/png;base64,{src}"></section><small>{k}.png　{meta["panels"][k]}</small><p><label><input type="checkbox" disabled value="{k}">我已核实工程、画面与此项结论</label></p></article>'
    return page+"""<aside><p id="hint">正在核对 PNG 摘要…</p>
<label>审核人<input id="who" maxlength="60" placeholder="本人填写"></label>
<label>核图日期<input id="day" type="date" min="2026-12-31"></label>
<button disabled id="save">导出本人核图记录</button><p>只下载本地 JSON，不联网、不代签。记录不具备身份认证功能。</p></aside>
<script>const meta="""+json.dumps(meta,ensure_ascii=True)+""";
const boxes=[...document.querySelectorAll('input[type=checkbox]')], imgs=[...document.images];
const pick=id=>document.getElementById(id),save=pick('save'),who=pick('who'),day=pick('day'),hint=pick('hint');
day.max=new Date(Date.now()+28800000).toISOString().slice(0,10);
let checked=false;
function state(){
const count=boxes.filter(b=>b.checked).length;
hint.textContent=checked?'原图摘要一致，已人工核对 '+count+' / 6':'原图尚未验证';
save.disabled=!(checked&&count===6&&who.value.trim().length>=2&&day.value&&day.validity.valid);
}
document.addEventListener('input',state);
Promise.all(imgs.map(async (im,i)=>{
im.onclick=()=>im.classList.toggle('big');await im.decode();
const bytes=Uint8Array.from(atob(im.src.split(',')[1]),c=>c.charCodeAt(0));
const sum=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
if(sum!==meta.panels[boxes[i].value])throw Error('PNG');
})).then(()=>{checked=true;boxes.forEach(b=>{b.checked=false;b.disabled=false});state()}).catch(()=>hint.textContent='无法验证，请用最新版 Edge 或 Chrome 打开完整文件。');
save.onclick=()=>{state();if(save.disabled)return;
const a=document.createElement('a');a.download=meta.project+'_review.json';
const rec={...meta,reviewer:who.value.trim(),date:day.value,checked:boxes.map(b=>b.value),statement:'HUMAN_PANEL_REVIEW_ONLY'};
a.href=URL.createObjectURL(new Blob([JSON.stringify(rec,null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)};
</script></html>"""

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('board',choices=['Eight','V33','Nine'])
    ap.add_argument('originals',type=Path)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--out',type=Path);g.add_argument('--verify',type=Path)
    a=ap.parse_args()
    meta,pics=register(a.board,a.originals)
    if a.verify:verify(meta,json.loads(a.verify.read_bytes()))
    else:
        need(not a.out.resolve().is_relative_to(BASE),'输出到补验包外部')
        with a.out.open('x',encoding='utf8') as f:f.write(page(meta,pics))
        print('6 PNG hashes registered. Pending human review.')
