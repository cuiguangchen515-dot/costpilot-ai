"""C5.1: read the single-sheet BOM format observed in JLC Pro V4.1.128."""
import csv
import hashlib
import io
import xml.etree.ElementTree as ET
import zipfile
import engineering as eng

NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
HEADER=('No.', 'Quantity', 'Comment', 'Designator', 'Footprint', 'Value',
        'Manufacturer Part', 'Manufacturer', 'Supplier Part', 'Supplier',
        'Add into BOM', 'Convert to PCB')


def check(ok,code):
    if not ok:
        raise ValueError('C5_BOM_'+code)


def read_rows(blob, title):
    check(0<len(blob)<=500000,'SIZE')
    def xml(z,name):
        raw=z.read('xl/'+name+'.xml')
        check(b'<!' not in raw and b'\x00' not in raw,'XML')
        return ET.fromstring(raw.decode('utf-8-sig'))
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            keys=z.namelist()
            check(len(keys)==len(set(keys))<=40 and sum(i.file_size for i in z.infolist())<2000000,'PACKAGE')
            check([k for k in keys if k.startswith('xl/worksheets/') and not k.endswith('/')]
                  ==['xl/worksheets/sheet1.xml'],'SHEETS')
            book=xml(z,'workbook')
            sheets=book.findall('.//'+NS+'sheet')
            check(len(sheets)==1 and sheets[0].get('state','visible')=='visible'
                  and sheets[0].get('name','').startswith('BOM_'+title+'_'),'PROJECT')
            ss=xml(z,'sharedStrings')
            strings=[]
            for item in ss.findall(NS+'si'):
                check(len(item)==1 and item[0].tag==NS+'t','TEXT')
                strings.append(item[0].text or '')
            page=xml(z,'worksheets/sheet1')
            check(page.find('.//'+NS+'f') is None,'FORMULA')
            rows=[]
            for i,row in enumerate(page.findall(NS+'sheetData/'+NS+'row'),1):
                check(i<=6 and row.get('r')==str(i) and row.get('hidden','0')=='0','ROW')
                values=[]
                for j,cell in enumerate(row):
                    check(j<12 and cell.tag==NS+'c' and cell.get('r')==chr(65+j)+str(i)
                          and len(cell)==1 and cell[0].tag==NS+'v','CELL')
                    value=cell[0].text or ''
                    kind=cell.get('t','n')
                    check(kind in ('n','s') and value.isascii() and value.isdigit() and len(value)<6,'TYPE')
                    if kind=='s':
                        check(int(value)<len(strings),'INDEX')
                        value=strings[int(value)]
                    values.append(value)
                if i==1:check(tuple(values)==HEADER,'HEADER')
                elif i==6:check(values==[''],'TRAILER')
                else:
                    check(len(values)==len(HEADER),'WIDTH')
                    rows.append(dict(zip(HEADER,values)))
            check(len(rows)==4,'COUNT')
            return rows
    except (ET.ParseError, KeyError, zipfile.BadZipFile, RuntimeError, UnicodeError) as exc:
        raise ValueError('C5_BOM_FORMAT') from exc


def reconcile(doc, rows):
    expected={'J1','J2','C1','R1'}
    check(len(rows)==4 and {x['Designator'] for x in rows}==expected,'REFS')
    normalized=[]
    for row in rows:
        ref=row['Designator']
        part=eng.slot(doc,ref)[0]
        check(row['Quantity']=='1' and row['Convert to PCB']==row['Add into BOM']=='yes','QTY '+ref)
        check(row['Comment']==part['Name'] and row['Footprint']==part['Origin Footprint'],'FOOTPRINT '+ref)
        check(row['Value']==part['Value'] and row['Supplier']==part['Supplier'],'PART '+ref)
        bound=part['Supplier']!='UNBOUND'
        mpn=part['Value'] if bound else ''
        code=part['Supplier'] if bound else ''
        check(row['Manufacturer Part'] in ('',mpn) and row['Supplier Part'] in ('',code),'CONFLICT '+ref)
        check(not row['Manufacturer'],'UNREVIEWED_MANUFACTURER '+ref)
        normalized.append(dict(designator=ref,quantity=1,nominal=part['Nominal'],
                         footprint=part['Origin Footprint'],manufacturer_part=mpn,
                         supplier_part=code,source_value=row['Value'],source_supplier=row['Supplier'],
                         mpn_origin=('Manufacturer Part' if row['Manufacturer Part'] else 'Value') if bound else '',
                         code_origin=('Supplier Part' if row['Supplier Part'] else 'Supplier') if bound else '',
                         status='DESIGN_ONLY' if bound else 'UNBOUND'))
    return normalized


def audit(path,doc,title):
    check(path.is_file() and not path.is_symlink() and path.stat().st_size<=500000,'INPUT')
    raw=path.read_bytes()
    rows=read_rows(raw,title)
    return dict(sha256=hashlib.sha256(raw).hexdigest(),rows=reconcile(doc,rows),
                missingManufacturerPart=[x['Designator'] for x in rows if not x['Manufacturer Part']],
                missingSupplierPart=[x['Designator'] for x in rows if not x['Supplier Part']],
                release=False,allowPurchase=False,verifiedSavingsCNY=None)


def legacy_binding(doc):
    """Separate unused imported library definitions from the active component."""
    core=eng.core
    attrs,sch,_,_=eng.slot(doc,'C1')
    device=sch['Device']['value']
    board=core.attrs(core.bridge.pcb_of(doc))['C1'][1]
    check(device==board['Device'] and eng.triple(attrs)==eng.c5_part(),'ACTIVE_C1')
    old='GRM188R72A153MAC4D'
    hits=[(u,i) for (kind,u),records in doc.items() if kind=='SYMBOL'
          for i,attr in core.items(records,'ATTR') if attr.get('value')==old]
    unused=[]
    for sym,_ in hits:
        check(sym!=attrs['Symbol'],'STALE_SYMBOL')
        linked=[u for (kind,u),rows in doc.items() if kind=='DEVICE' for _,v in core.items(rows,'META')
                if v.get('attributes',{}).get('Symbol')==sym]
        for (kind,_),rows in doc.items():
            if kind in ('SCH_PAGE','PCB'):
                check(all(key not in str(rows) for key in [sym]+linked),'STALE_INSTANCE')
        unused.append(dict(symbol=sym,libraryDevices=linked,model=old))
    return dict(activeDevice=device,activeSymbol=attrs['Symbol'],unusedLegacySymbols=unused)


def export_csv(result):
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=list(result['rows'][0]))
    writer.writeheader()
    writer.writerows(result['rows'])
    return stream.getvalue().encode('utf-8-sig')
