"""Only one exact PCB view delta can reach the extra diagnostic path."""
import contextlib
import copy
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'/'stage9'))
import edit_review as review
sys.path.pop(0)


class NativeViewTests(unittest.TestCase):
    def setUp(self):
        self.key = ('PCB','board')
        self.src = {self.key:[
            ('LAYER','["LAYER",1]',{'layerType':'TOP'}),
            ('LAYER','["LAYER",2]',{'layerType':'BOTTOM'}),
            ('POUR','a',{'netName':'GND','layerId':1}),
            ('POUR','b',{'netName':'GND','layerId':2}),
            ('LINE','x',{'layerId':1,'width':8}),
            ('ACTIVE_LAYER','ACTIVE_LAYER',{'layerId':1})]}
        self.before = copy.deepcopy(self.src)
        self.after = copy.deepcopy(self.src)
        self.board = self.after[self.key]
        self.board[-1][2]['layerId'] = 2
        for uid in 'ab':
            self.board.append(('POURED','["POURED","'+uid+'"]',
                               {'pourFill':[{'fill':True,'path':[[1,2,3]]}]}))

    def run_review(self, diagnostic=True):
        result = io.StringIO()
        with patch.object(review.e.core,'docs',side_effect=[self.src,self.before,self.after]), \
             patch.object(review.e.core.bridge,'pcb_of',side_effect=lambda d:d[self.key]), \
             patch.object(review.e.core,'pin_map',side_effect=ValueError('NET_CHECK_REACHED')), \
             contextlib.redirect_stdout(result):
            review.native(Path('source'),Path('return'),diagnose_view=diagnostic)

    def test_default_still_rejects(self):
        with self.assertRaisesRegex(ValueError,'DESIGN_DRIFT_after'):
            self.run_review(False)

    def test_view_only_reaches_net_check_without_writing(self):
        snapshot=copy.deepcopy(self.after)
        with self.assertRaisesRegex(ValueError,'NET_CHECK_REACHED'):
            self.run_review()
        self.assertEqual(self.after,snapshot)

    def test_before_is_strict(self):
        self.before[self.key][-1][2]['layerId']=2
        with self.assertRaisesRegex(ValueError,'DESIGN_DRIFT_before'):
            self.run_review()

    def test_trace_and_layer_edits_remain_blocked(self):
        for key,val in [('width',9),('layerId',2)]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,'DESIGN_DRIFT_after'):
                with patch.dict(self.board[4][2],{key:val}):
                    self.run_review()

    def test_malformed_or_duplicated_view(self):
        for body in ({'layerId':True},{'layerId':2.0},{'layerId':3},{'layerId':2,'extra':1}):
            with self.subTest(body=body),self.assertRaisesRegex(ValueError,'DESIGN_DRIFT_after'):
                with patch.dict(self.board[5][2],body,clear=True):
                    self.run_review()
        self.board.append(self.board[5])
        with self.assertRaisesRegex(ValueError,'DESIGN_DRIFT_after'):
            self.run_review()

    def test_missing_path_still_blocks(self):
        self.board[-1][2]['pourFill'][0]['path']=[]
        with self.assertRaisesRegex(ValueError,'FILL_PATHS'):
            self.run_review()
