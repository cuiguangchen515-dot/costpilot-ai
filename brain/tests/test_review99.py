import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import review99 as review


class Return99(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'sample.zip'
        self.data=dict(version='S9.9',utc='2026-12-21T01:01:01+00:00',release=False,case='BUS6',
                       referenceSha256=review.REFS['BUS6'],live='LIVE_FIELDS_MATCH',status='LIVE_FIELDS_MATCH',
                       expected=dict(parts=12,pads=49,nets=9,tracks=107,vias=38),liveDiff={},
                       folder='NOT_RUN',stage='DONE',nativeDRC='NOT_RUN')

    def check(self,corrupt=False,**changes):
        raw=json.dumps(dict(self.data,**changes)).encode()
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('report.json',raw)
            z.writestr('SHA256SUMS.txt','bad' if corrupt else hashlib.sha256(raw).hexdigest()+'  report.json\n')
        return review.review(self.path)

    def test_read_only(self):
        self.assertEqual(self.check(),'LIVE_REPORT_CONSISTENT_DRC_NOT_RUN')

    def test_clean(self):
        self.assertEqual(self.check(nativeDRC='PASS',drcGroups=0),'LIVE_AND_DRC_REPORT_CONSISTENT')

    def test_conflicts(self):
        for change in [dict(nativeDRC='PASS',drcGroups=False),dict(nativeDRC='PASS',drcGroups=1),
                       dict(liveDiff={'pads':1}),dict(referenceSha256='bad'),dict(release=True),dict(corrupt=True)]:
            with self.assertRaises(review.Stop):
                self.check(**change)

    def test_blocked(self):
        self.assertEqual(self.check(status='BLOCKED'),'BLOCKED')
