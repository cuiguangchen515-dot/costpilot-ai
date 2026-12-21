from audit84 import *
import base64,shutil
def polygons(p,stack):
    out=[]
    for layer in stack:
        g=gerber(p/'cam'/('review-'+layer['layer'].replace('.','_')+'.gbr'))
        path=''
        for region in re.findall(r'G36\*(.*?)G37\*',g,re.S):
            check(not re.search(r'G0[23]\*',region),'REGION_ARC')
            for x,y,c in re.findall(r'X(-?\d+)Y(-?\d+)D0([12])\*',region):
                path+=('M' if c=='2' else 'L')+str(round(int(x)/1e6,3))+' '+str(round(int(y)/1e6,3))
            path+='Z'
        out.append(path)
    return out
def publish(root,out,ui):
    shutil.copytree(root,out/'proof')
    (out/'projects').mkdir()
    matrix=[];examples=[]
    for n in CASES:
        p=out/'proof'/n;row=checkcase(p)
        name='CP84_'+n
        file=out/'projects'/(name+'.zip')
        with zipfile.ZipFile(file,'x',8) as z:
            for f in sorted(p.rglob('*')):
                if f.is_file() and (f.suffix.startswith('.kicad_') or f.name in ['sym-lib-table','fp-lib-table']):
                    dest=f.relative_to(p).as_posix()
                    raw=f.read_bytes()
                    if dest.startswith('review.kicad_'):
                        dest=dest.replace('review.',name+'.');raw=rename(raw,name)
                    z.writestr(zipfile.ZipInfo(dest,(2026,12,18,0,0,0)),raw,compress_type=zipfile.ZIP_DEFLATED)
        row.update(file=file.name,sha256=sha(file));matrix.append(row)
        d=read(p/'routes.json');b=d['board']
        examples.append(dict(**row,w=b['width'],h=b['height'],traces=d['traces'],drills=d['vias'],
            planes=polygons(p,row['stack']),pads=d['pads'],labels=d['labels'],bom=[[a['ref'],a['mpn']] for a in b['parts']],zip=base64.b64encode(file.read_bytes()).decode()))
    (out/'matrix.json').write_text(json.dumps(matrix,indent=2))
    (ui/'examples.json').write_text(json.dumps(examples,separators=(',',':')))
if __name__=='__main__':publish(*map(Path,sys.argv[1:]))
