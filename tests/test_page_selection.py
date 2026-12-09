import sys,json,threading,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
import _isolated_env
import core,grading_v2

class PageSelectionTests(unittest.TestCase):
 def fixture(self):return {'id':'page-test','title':'无目录教材','pages':35,'path':'unused.pdf','index_json':json.dumps({'texts':['']*35,'toc':[],'exercises':[]})}
 def test_multiple_ranges_merge_and_keep_exact_pdf_pages(self):
  b=self.fixture();selected=core.page_selections(b,'12–14，3 - 5；4-7、20')
  self.assertEqual(core.ranges(b,selected),[3,4,5,6,7,12,13,14,20])
  self.assertEqual(core.ranges(b,json.loads(json.dumps(selected))),[3,4,5,6,7,12,13,14,20])
  self.assertEqual(core.selection_labels(b,selected),['按页码 · PDF 3–7','按页码 · PDF 12–14','按页码 · PDF 20'])
 def test_bad_or_outside_pdf_ranges_never_submit(self):
  for value in ['','0','36','10-3','-1','3.5','1,,2','1-2-3','章节1']:
   with self.subTest(value=value),self.assertRaises(ValueError):core.page_selections(self.fixture(),value)
  with self.assertRaises(ValueError):core.page_selections({'pages':200},'1-101')
  with self.assertRaises(ValueError):core.ranges(self.fixture(),[{'kind':'pdf_pages','page':True,'end_page':3}])
 def test_no_directory_does_not_invent_answer_pages(self):
  b=self.fixture();self.assertEqual(grading_v2.answer_pages(b,core.index_of(b),core.page_selections(b,'9-12')),[])
 def test_grader_sends_all_explicit_pages_beyond_old_eight_page_fallback(self):
  b=self.fixture();selected=core.page_selections(b,'9-20');sent=[]
  class Captured(Exception):pass
  class Client:
   cfg={'vision':True,'model':'no-network-test'}
   def __init__(self,*args):pass
   def check(self):pass
   def chat(self,messages,*args):
    if len(messages)==1:return json.dumps({'numbers':['1'],'questions':[]})
    sent.extend(x['text'] for x in messages[-1]['content'] if x.get('type')=='text' and x.get('text','').startswith('教材原题PDF页'))
    raise Captured()
  with patch.object(core,'book',return_value=b),patch.object(core,'Client',Client),patch.object(core,'prepare_submission',return_value=[{'image':b'x'}]),patch.object(core,'png_page',return_value=b'x'):
   with self.assertRaises(Captured):grading_v2.grade_v2(b['id'],selected,['unused'],threading.Event(),lambda p:None)
  self.assertEqual(sent,['教材原题PDF页'+str(p) for p in range(9,21)])

if __name__=='__main__':unittest.main()
