"""Bounded readers for local engineering documents. No macros, execution of office code or external relationships."""
import base64, csv, hashlib, io, json, os, re, subprocess, sys, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMIT = 16 * 1024 * 1024


class InputError(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise InputError(why)


def decode(b):
    for charset in (('utf16',) if b[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-8-sig', 'gb18030')):
        try:
            text = b.decode(charset)
            need('\x00' not in text, '所选文件不是可读文本')
            return text
        except UnicodeError:
            continue
    raise InputError('请将文本另存为 UTF-8 编码')


def xml(data):
    need(len(data) < 12_000_000 and b'<!DOCTYPE' not in data.upper() and b'\0' not in data, '文档 XML 格式不支持')
    return ET.fromstring(data)


def plain(node):
    return ''.join(e.text or '' for e in node.iter() if e.tag.endswith('}t'))


def checked_zip(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    need(0 < len(z.infolist()) <= 1800 and len(set(z.namelist())) == len(z.infolist())
         and sum(i.file_size for i in z.infolist()) <= 64_000_000
         and not any(i.flag_bits & 1 or '..' in i.filename.split('/') for i in z.infolist()),
         '压缩文档加密、重复或解压后超过限制')
    return z


def workbook(z, warnings):
    table = []
    if 'xl/sharedStrings.xml' in z.namelist():
        table = [plain(v) for v in xml(z.read('xl/sharedStrings.xml'))]
    rel = {e.get('Id'):e.get('Target','') for e in xml(z.read('xl/_rels/workbook.xml.rels'))}
    for s in xml(z.read('xl/workbook.xml')).findall('.//{*}sheet'):
        link = next((v for k,v in s.attrib.items() if k.endswith('}id')), '')
        loc = rel.get(link,'').lstrip('/')
        if not loc.startswith('xl/'):
            loc='xl/'+loc
        if not loc.startswith('xl/worksheets/'):
            continue
        sheet = xml(z.read(loc))
        for row in sheet.findall('.//{*}row'):
            cells=[]
            for c in row.findall('{*}c'):
                column=0
                for ch in re.match('[A-Z]*',c.get('r',''))[0]:
                    column=26*column+ord(ch)-64
                need(column<=256,'表格列数超过 256，请导出选区 CSV')
                cells.extend(['']*max(0,column-1-len(cells)))
                val=c.findtext('{*}v','')
                if c.find('{*}f') is not None:
                    warnings.add('公式不执行，仅使用表内缓存值。请核对数量。')
                if c.get('t')=='s':
                    val=table[int(val)]
                elif c.get('t')=='inlineStr':
                    val=plain(c)
                cells.append(val)
            yield s.get('name','Sheet'),row.get('r','?'),cells


def circuit(z, warnings):
    names=[n for n in z.namelist() if n.endswith('.epru')]
    need(len(names)==1,'请导入包含单个 .epru 的嘉立创专业版 .epro2')
    refs, nets, pins, attrs, parts = {},set(),[],{},[]
    meta=json.loads(z.read('project2.json'))
    mode=''
    boards=0
    for line in z.read(names[0]).splitlines():
        if not line.strip():
            continue
        h,x=line.split(b'||',1)
        h=json.loads(h)
        typ=h.get('type')
        if typ=='DOCHEAD':
            mode=json.loads(x.removesuffix(b'|')).get('docType')
            boards+=int(mode=='PCB')
            continue
        if mode!='PCB' or typ not in ('ATTR','PAD_NET','NET'):
            continue
        if typ=='NET':
            nets.add(str(json.loads(h['id'])[1]))
            continue
        v=json.loads(x.removesuffix(b'|'))
        if typ=='ATTR':
            key=v.get('key')
            if key in ('Designator','Manufacturer Part','Supplier Part','Nominal','Name','Value','Manufacturer Part Number'):
                attrs.setdefault(v.get('parentId'),{})[key]=str(v.get('value',''))
        else:
            key=json.loads(h['id'])
            pins.append((key[1],str(key[2]),str(v.get('padNet') or '')))
    need(boards==1 and pins,'需要含一张 PCB 和 PAD_NET 记录的工程')
    for k,a in attrs.items():
        if a.get('Designator'):
            refs[k]=a['Designator']
            parts.append(' '.join([a['Designator']]+[v for n,v in a.items() if n!='Designator' and v]))
    need(refs,'未找到器件位号')
    if any(k not in refs for k,_,_ in pins):
        warnings.add('部分焊盘未能定位位号，请对照原工程')
    warnings.add('只读提取现有 PCB 的器件、网络和焊盘。未验证原理图一致性，未执行 DRC。')
    yield '工程',f"{meta.get('title','未命名')} · {len(refs)} 件 · {len(pins)} 脚 · {len(nets)} 网"
    for i,s in enumerate(parts,1):
        yield '器件 '+str(i),s
    for k,num,net in pins:
        yield '焊盘',f"{refs.get(k,'?')}.{num} → {net or '未连接'}"


def ocr(data, pages=()):
    if sys.platform!='win32':
        return ''
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','PATH','TEMP','TMP','LOCALAPPDATA','USERPROFILE','APPDATA','PROGRAMDATA','PROGRAMFILES','PSMODULEPATH')}
    env['CP_OCR_PAGES']=','.join(map(str,pages))
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        res=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',(HERE/'intake_ocr.ps1').read_text('utf8')],
                           env=env,input=data,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        if res.returncode==0:
            return re.sub(r'(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])','',res.stdout.decode('utf8').replace('\r',''))
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        pass
    return ''


def pdf_worker():
    sys.path.insert(0,str(HERE/'pdf_reader.zip'))
    from pypdf import PdfReader
    pdf=PdfReader(io.BytesIO(sys.stdin.buffer.read(LIMIT+1)))
    if pdf.is_encrypted:
        raise InputError('encrypted')
    pages=[]
    for page in pdf.pages[:80]:
        try:
            pages.append(page.extract_text()[:24000])
        except Exception:
            pages.append('')
    print(json.dumps([len(pdf.pages),pages]))


def pdf_rows(data,warnings):
    try:
        res=subprocess.run([sys.executable,'-I','-S','-B',str(Path(__file__).resolve()),'pdf'],
                           env={k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','TEMP','TMP')},
                           input=data,capture_output=True,timeout=38)
        need(res.returncode==0,'PDF 无法解析，请先解除加密或另存 PDF')
        total,pages=json.loads(res.stdout)
    except subprocess.TimeoutExpired:
        raise InputError('PDF 读取超时，请按页拆分')
    if total>80 or any(len(s)>=24000 for s in pages):
        warnings.add('PDF 最多提取前 80 页，每页 24000 字。请拆分长文档并核对原件。')
    empty=[i for i,s in enumerate(pages) if not s.strip()]
    if empty:
        warnings.add('扫描页尝试本机 OCR，最多 6 页。请核对数字、符号和单位。')
        text=ocr(data,empty[:6])
        for num,s in re.findall(r'@@PAGE@@(\d+)\n(.*?)(?=@@PAGE@@|\Z)',text,re.S):
            if int(num) in empty:
                pages[int(num)]=s
    for i,s in enumerate(pages):
        if not s.strip():
            warnings.add('部分页面无可用文字，需补录或上传清晰截图。')
        for line in s.splitlines():
            yield f'P{i+1}'+(' OCR' if i in empty else ''),line


def extract(name,data):
    need(isinstance(name,str) and 0<len(name)<=200 and '/' not in name and '\\' not in name,'文件名无效')
    need(0<len(data)<=LIMIT,'单个资料需为 1 字节至 16 MB')
    suffix=Path(name).suffix.lower()
    warnings=set()
    rows=[]
    role='需求'
    def add(loc,val):
        s=' '.join(str(val).split())
        if s:
            if len(s)>1600:
                warnings.add('超长行已分段，请核对上下文。')
            for i in range(0,len(s),1600):
                rows.append([str(loc)[:80],s[i:i+1600]])
                if len(rows)>12000:
                    raise InputError('行数太多，请按章节拆分')
    def tab(items):
        nonlocal role
        for sheet,n,cells in items:
            if not any(cells):
                continue
            s=' | '.join(str(v).strip() for v in cells).rstrip(' |')
            if re.search(r'位号|料号|物料|器件型号|designator|\bmpn\b|\bqty\b|part number',s,re.I):
                role='BOM'
            add(sheet+' 行'+str(n),s)
    if suffix in ('.txt','.md','.markdown'):
        for n,s in enumerate(decode(data).splitlines(),1):
            add('行'+str(n),s)
    elif suffix in ('.csv','.tsv'):
        text=decode(data)
        sep=max([',','\t',';'],key=text.partition('\n')[0].count)
        tab(('表',n,row) for n,row in enumerate(csv.reader(io.StringIO(text),delimiter=sep),1))
    elif suffix in ('.docx','.xlsx','.epro2'):
        with checked_zip(data) as z:
            if suffix=='.docx':
                tree=xml(z.read('word/document.xml'))
                # Keep labels and adjacent values together in Word tables.
                def walk(node):
                    if node.tag.endswith('}tr'):
                        values=[plain(c) for c in node if c.tag.endswith('}tc')]
                        add('表行'+str(len(rows)+1),' | '.join(values))
                    elif node.tag.endswith('}p'):
                        add('段'+str(len(rows)+1),plain(node))
                    else:
                        for child in node:
                            walk(child)
                walk(tree)
                if any(x.startswith('word/media/') for x in z.namelist()):
                    warnings.add('仅提取正文和表格文字。嵌入图片请单独导入。')
            elif suffix=='.xlsx':
                tab(workbook(z,warnings))
            else:
                role='旧工程'
                for loc,s in circuit(z,warnings):
                    add(loc,s)
    elif suffix=='.pdf':
        for loc,s in pdf_rows(data,warnings):
            add(loc,s)
    elif suffix in ('.png','.jpg','.jpeg','.bmp'):
        need(data.startswith((b'\x89PNG\r\n',b'\xff\xd8\xff',b'BM')),'图片格式无效')
        role='图纸'
        warnings.add('OCR 和草图标注只作线索，请对照原图校正。未自动认定引脚连接。')
        for n,line in enumerate(ocr(data).splitlines(),1):
            add('OCR '+str(n),line)
        if not rows:
            warnings.add('未读出文字，请使用看图标注。可检查 Windows OCR 语言包。')
    else:
        raise InputError('仅支持 DOCX、XLSX、PDF、TXT、MD、CSV、TSV、图片与 EPRO2。旧 DOC 或 XLS 请先另存为新版格式。')
    need(rows or role=='图纸','没有可读取的文字，请检查文件或使用图片标注')
    if role=='需求' and re.search(r'data\s*sheet|数据手册|absolute maximum ratings|electrical characteristics|绝对最大额定',name+' '+str(rows[:65]),re.I):
        role='手册'
    if len(rows)>4500 or sum(len(s) for _,s in rows)>200000:
        warnings.add('超过 4500 行或 20 万字，末尾已截断。请拆分文件。')
        total=0
        for n,(_,s) in enumerate(rows[:4500]):
            total+=len(s)
            if total>200000:
                rows=rows[:n]
                break
        rows=rows[:4500]
    return dict(name=name,sha=hashlib.sha256(data).hexdigest(),role=role,rows=rows,warnings=sorted(warnings),annotation='')


if __name__=='__main__' and sys.argv[1:]==['pdf']:
    pdf_worker()
