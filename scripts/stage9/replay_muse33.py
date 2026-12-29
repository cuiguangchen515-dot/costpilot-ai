"""Read the S33 delivery and Muse archive without executing anything from either."""
import sys,zipfile,tempfile,json,hashlib,io,re,base64
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
from check33 import check_tree
from accept33 import CASES,api
from reentry22 import normalized
import mixed31 as m
import market32

def sha(raw):return hashlib.sha256(raw).hexdigest()
def pdf(z,path):
    with pymupdf.open(stream=z.read(path),filetype='pdf') as doc:
        return ''.join(''.join(p.get_text().split()) for p in doc)

def members(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert len(z.namelist())==2
        return {n:z.read(n) for n in z.namelist()}

def run(sent_path,return_path,output=None):
    if not __debug__:raise RuntimeError('Do not run with -O')
    assert sha(sent_path.read_bytes())=='4216db1cdc34d3bd831185a6e4c6a8a42b7195cc9f8938be21d20b0ae3f0e6ac'
    assert sha(return_path.read_bytes())=='1eac4be71a586a5daac6ec49f0e9d2921dca2c210578ac635b76d4d9010db6f0'
    result={'release':False,'liveDeepSeek':'NOT_RUN','fullQuote':'INCOMPLETE','native':'MATCH',
            'cases':{},'returnedSHA256':sha(return_path.read_bytes()),'sentSHA256':sha(sent_path.read_bytes())}
    with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(sent_path) as sent,zipfile.ZipFile(return_path) as z:
        root=Path(tmp)
        assert len(set(z.namelist()))==len(z.infolist())==163 and z.testzip() is None
        copies=[n for n in z.namelist() if n.startswith('trio/workbench/')]
        assert len(copies)==69 and all(z.read(n)==z.read(n.replace('trio/','quad/',1)) for n in copies)
        for k,_,_,first,last,start,end in CASES:
            (root/k).mkdir()
            for name in ['before.epro2','after.epro2','pcb.enet','schematic.enet','pcb.png','schematic.png']:
                (root/k/name).write_bytes(z.read(k+'/'+name))
            info=json.loads(z.read(k+'/workbench/checks.json'))[k]
            failed=[n for n,v in info['checks'].items() if v is not True]
            assert set(failed)==({'extra_R11 R21 R23','extra_-0.57'} if k=='trio' else set())
            folder=k+'/workbench/'+k+'/'
            def page(name):return z.read(folder+name+'.txt').decode('utf8')
            for item in info['downloads']:
                data=z.read(folder+'downloads/'+item['filename'])
                assert sha(data)==item['sha256'] and len(data)==item['bytes']
            assert len(info['downloads'])==4
            report=dict(rawChecks=len(info['checks']),rawFalse=failed,versions=[])
            old=None
            for lanes,family in [(first,start),(last,end)]:
                spec=dict(lanes=lanes,family=family)
                title=m.title(spec)
                file=title+'.epro2'
                raw=z.read(folder+'downloads/'+file)
                same=sent.read('cases/'+file)
                assert members(raw)==members(same)
                imported=api(op='mix33_import',archive=base64.b64encode(raw).decode())
                assert imported['status']=='IMPORTED' and imported['release'] is False
                obj=imported['project']
                assert obj['spec']==spec and obj['sha256']==sha(raw)
                actual=json.loads(z.read(folder+'downloads/S33_'+file+'.json'))
                expected=json.loads(json.dumps(market32.compare(obj,old,100)))
                assert actual==dict(release=False,quote=expected,openedSHA256=sha(raw))
                assert expected['verifiedSavings'] is None and expected['current']['missing']=={'UNBOUND':'UNBOUND'}
                report['versions'].append(dict(file=file,sha256=sha(raw),zipBytesMatch=raw==same,
                    content='MATCH',apiReopen='IMPORTED',subtotalUSD=expected['current']['pricedSubtotal']/10000))
                old=obj
            if output:
                output.mkdir(exist_ok=True,parents=True)
                (output/file).write_bytes(raw)
                (output/(k+'_reopen.json')).write_text(json.dumps(imported),'utf8')
            ui=page('08_quote_v2')
            if k=='trio':
                assert expected['referenceDelta']==-5700 and all(t in ui and t not in page('07_v2') for t in ('R11 R21 R23','-0.57'))
            else:
                assert expected['referenceDelta'] is None and '电路已变，暂停降本比较' in ui
            for i,name in enumerate(['09_undo','10_redo']):
                assert report['versions'][i]['file'] in page(name)
            assert '未识别指令' in page('11_reject') and '确认生成原理图和 PCB' not in page('11_reject')
            assert page('11_reject')==page('12_reopen_v2')
            report['museReopenEvidence']='INCONCLUSIVE_IDENTICAL_PAGE_TEXT'
            baseline=root/file
            baseline.write_bytes(same)
            d=m.c.docs(baseline)
            pinmap=m.contract(spec)[0]
            for stage in ['before','after']:
                doc=m.c.docs(root/k/(stage+'.epro2'))
                assert normalized(doc)==normalized(d)
                pc=m.c.bridge.pcb_of(doc)
                assert len(m.items(pc,'POURED'))==(2 if stage=='after' else 0)
                assert m.c.pin_map(pc)==pinmap
                for side in [False,True]:m.b.connectivity(doc,None,side,expected=pinmap)
                m.b.native_frame(doc)
                m.b.check_labels(doc)
            for n in ['open','closed','reopened','schematic-drc']:
                s=pdf(z,k+'/'+n+'.pdf')
                assert title in s and (('工程基础属性' in s)==(n=='closed'))
                if n=='schematic-drc':assert '完成设计规则检查' in s and '致命错误：0,错误：0，警告：0' in s
            times=[]
            nets=set(pinmap.values())
            for n in ['drc1','drc2']:
                s=pdf(z,k+'/'+n+'.pdf')
                assert 'DRC检查完成，未发现问题检查项126项' in s and '全部(0)' in s
                assert '飞线(0)' in s and ('网络('+str(len(nets))+')') in s
                # The second report collapses the network tree but shows the whole project name.
                if n=='drc1':assert all(net+'(' in s for net in nets)
                else:assert title in s
                times.append(re.search(r'检查时间2026-12-24(\d+:\d+:\d+)',s)[1])
            assert times[0]<times[1]
            report.update(parts=len(pinmap)//2,pins=len(pinmap),nets=len(nets),normalizedNative='MATCH',
                fillsAfter=2,schematicIssues=0,pcbChecksPerRound=126,pcbIssues=[0,0],airwires=[0,0],times=times)
            result['cases'][k]=report
        assert not check_tree(root)
    return result

if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None),indent=2))
