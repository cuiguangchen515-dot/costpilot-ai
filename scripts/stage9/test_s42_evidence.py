"""Run with python -B scripts/stage9/test_s42_evidence.py Muse_S42_evidence.zip"""
import sys
import unittest
import zipfile
import audit_s42_evidence as a

class TestEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(sys.argv[1]) as z:
            cls.pages = {n[:-4]:a.pdf(z.read(n)) for n in z.namelist() if n.endswith('.pdf')}
        cls.text, cls.saved = cls.pages['drc1']
        cls.first = a.panel(cls.text, cls.saved, a.EXPECTED)
        cls.closed = cls.pages['closed'][1]
        cls.opened = cls.pages['reopened'][1]

    def test_old_result(self):
        old = a.panel(*self.pages['drc2'], a.EXPECTED)
        self.assertEqual(a.sequence(self.first, self.closed, self.opened, old),
                         'MISSING_FRESH_POST_REOPEN_DRC')

    def test_boundary(self):
        self.assertEqual(a.sequence(self.first, self.closed, self.opened, self.opened),
                         'MISSING_FRESH_POST_REOPEN_DRC')

    def test_inverted(self):
        self.assertEqual(a.sequence(self.first, self.opened, self.closed, self.opened),
                         'INVALID_CLOSE_REOPEN_ORDER')

    def test_order_alone_never_approves(self):
        self.assertEqual(a.sequence(self.first, self.closed, self.opened,
                         self.opened + a.timedelta(seconds=1)), 'ORDER_OK_PENDING_VISUAL_REVIEW')

    def test_mutations(self):
        for src, dst in [('飞线(0)','飞线(1)'), ('126项','125项'), ('全部(0)','全部(1)'),
                         ('未发现问题','发现问题'), ('网络(7)','网络(6)'), ('CP42','CP39'),
                         ('4094.3mil','4094.4mil'), ('检查时间','时间')]:
            with self.subTest(src=src):
                self.assertIn(src, self.text)
                with self.assertRaises(ValueError):
                    a.panel(self.text.replace(src,dst), self.saved, a.EXPECTED)

if __name__ == '__main__':
    unittest.main(argv=sys.argv[:1], verbosity=2)
