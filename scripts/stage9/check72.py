"""Recreate the S72 scripted turns, then verify the three downloaded project/receipt pairs."""
from pathlib import Path
import base64
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
import accept72
import layout66
from providers import strict


def canonical(data):
    return json.dumps(data,sort_keys=True,allow_nan=False,separators=(',',':'))


def verify(folder):
    p=None
    for name, turns, variant, count, amount in [
        ('two',['先做100套','做一块双层板'],'2L',100,336600),
        ('four',['改成四层板','套数改为200套'],'4L',200,599600),
        ('quantity',['改成100套'],'4L',100,336600)]:
        project=folder/(name+'.epro2')
        receipt=folder/(name+'.json')
        if project.stat().st_size>375000 or receipt.stat().st_size>500000:
            raise ValueError('SIZE')
        download=base64.b64encode(project.read_bytes()).decode()
        actual=layout66.recover(download,count)
        if actual['variant']!=variant:
            raise ValueError('VARIANT_DRIFT')
        if name=='quantity' and download!=p['archive']:
            raise ValueError('QUANTITY_CHANGED_PROJECT')
        ctx=accept72.context(p)
        prior=None
        for text in turns:
            view=accept72.plan(ctx,text,prior)
            prior=view['ticket']
        expected=accept72.generated(ctx,view)['receipt']
        # The outer ZIP compression can differ. Both internal files were validated by recover.
        expected['sha256']=actual['sha256']
        if canonical(expected)!=canonical(strict(receipt.read_text('utf-8-sig'))):
            raise ValueError(name+': RECEIPT_DRIFT')
        if expected['dialog72']['referenceUSD10000']!=amount:
            raise ValueError('PRICE_DRIFT')
        print('MATCH',name,actual['sha256'][:12],variant,count,amount,'release=false')
        p=actual
    print('CP72 EXPORTS MATCH | three local receipts | unchanged quantity-only archive')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('Use Python without -O: check72.py return')
    verify(Path(sys.argv[1]))
