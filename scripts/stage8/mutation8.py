"""In-memory negative controls for all six S8 design families."""
from audit8 import variant,verify,contract,validate_table,Path,sys
def reject(label,fn):
    try:fn()
    except ValueError as e:
        if not str(e).startswith(label):raise
        return
    raise RuntimeError('Missed mutation '+label)
def run(root):
    for n in contract:
        for fault in ['PAD_CONTRACT','MUST_FIT','CORE','TVS','TARGET']:
            b=variant(n,'guard')
            p=next(p for p in b['parts'] if not p['ref'].startswith(('J','TVS')))
            if fault=='PAD_CONTRACT':b['parts'][-1]['pads'][0]['net']='GND'
            if fault=='MUST_FIT':p['dnp']=True
            if fault=='CORE':p['value']='0'
            if fault=='TVS':b['parts'][-1]['mpn']='?'
            if fault=='TARGET':b['request']['id']='OTHER'
            reject(fault,lambda:verify(b,n,'guard'))
        d=root/'direct'/n
        reject('ASSEMBLY_SET',lambda:validate_table(variant(n,'direct'),(root/'standard'/n/'Fitted_BOM.csv').read_bytes(),(d/'Fitted_CPL.csv').read_bytes()))
        print(n,'6/6 rejected')
    print('PASS 36/36 mutations rejected, release=false')
if __name__=='__main__':run(Path(sys.argv[1]))
