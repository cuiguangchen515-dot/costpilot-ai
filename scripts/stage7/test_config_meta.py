"""Regression fixtures for the terminal configuration record in Web 4.1.128."""
import json,sys,tempfile,zipfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage4'))
from extract import docs

def rec(k,v='',i='META'):
    return json.dumps(dict(type=k,ticket=1,id=i))+'||'+v

def head(k,uid=None):
    return rec('DOCHEAD',json.dumps(dict(docType=k,uuid=uid or k))+'|')

def read(*lines):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.epro2'
        with zipfile.ZipFile(p,'w') as z:z.writestr('test.epru','\n'.join(lines))
        return docs(p)

class ConfigMeta(unittest.TestCase):
    def test_bodyless_config(self):
        self.assertEqual(read(head('CONFIG'),rec('META')),{('CONFIG','CONFIG'):[]})
    def test_regular_meta(self):
        self.assertEqual(read(head('CONFIG'),rec('META','{"defaultSheet":"xyz"}|'))[('CONFIG','CONFIG')][0][2],{'defaultSheet':'xyz'})
    def test_not_global(self):
        for kind in ('PCB','SCH','SCH_PAGE','SYMBOL','DEVICE','FOOTPRINT','BOARD'):
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,'EPRU_EMPTY META'):
                read(head('CONFIG'),head(kind),rec('META'))
    def test_wrong_identity(self):
        for rows in ((rec('META'),),(head('CONFIG','other'),rec('META')),(head('CONFIG'),rec('META',i='bad'))):
            with self.assertRaisesRegex(ValueError,'EPRU_EMPTY META'):read(*rows)
    def test_duplicate_meta(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE'):read(head('CONFIG'),rec('META'),rec('META'))
    def test_corrupt_body(self):
        for value in ('null','[]','{','false'):
            with self.assertRaises(ValueError):read(head('CONFIG'),rec('META',value))
    def test_not_other_record(self):
        for k in ('COMPONENT','ATTR','PAD_NET','LINE','VIA','POURED'):
            with self.assertRaisesRegex(ValueError,'EPRU_EMPTY'):read(head('CONFIG'),rec(k))
    def test_previous_bodies(self):
        self.assertEqual(read(head('PCB'),rec('BLOB',i='x||y'),rec('NET'),rec('RULE_SELECTOR')),{('PCB','PCB'):[]})
if __name__=='__main__':unittest.main(verbosity=2)
