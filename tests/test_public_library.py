import sys,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
import _isolated_env
from _reference_fixture import add_reference_fixture
import core,public_library

class PublicLibraryTests(unittest.TestCase):
 def setUp(self):
  folder=tempfile.TemporaryDirectory()
  self.addCleanup(folder.cleanup)
  self.assets=Path(folder.name)
  add_reference_fixture(self.assets)
 def test_catalog_preserves_sources(self):
  data=public_library.catalog(self.assets)
  self.assertEqual(data['book_count'],3)
  self.assertEqual(len({b['id'] for b in data['books']}),3)
  self.assertTrue(all(b['author'] and b['license'] and b['source'] for b in data['books']))
 def test_chinese_analysis_search_finds_relevant_reference(self):
  for query in ['导数','极限与连续']:
   rows=public_library.retrieve(self.assets,query,4)
   self.assertTrue(rows,query);self.assertEqual(rows[0]['book_id'],'analysis-notes')
 def test_book_filter_and_empty_query(self):
  self.assertEqual(public_library.retrieve(self.assets,'',4),[])
  rows=public_library.retrieve(self.assets,'hash table',4,'hash-notes');self.assertTrue(rows);self.assertTrue(all(r['book_id']=='hash-notes' for r in rows))
 def test_prompt_bound_and_attribution_preserved(self):
  rows=public_library.retrieve(self.assets,'导数 连续 极限',6);parts=public_library.prompt_records(rows,1300)
  self.assertLessEqual(sum(len(r['excerpt']) for r in parts),1300);self.assertTrue(parts)
  self.assertTrue(all(r['source'].startswith('https://') and r['license'] and r['author'] and r['attribution'] for r in parts))
 def test_grading_keeps_user_question_authority_and_records_public_sources(self):
  import threading,grading_v2,original_markup
  b={'id':'isolated-public-test','title':'User book','pages':3,'path':'unused.pdf','index_json':json.dumps({'texts':['','',''],'toc':[],'exercises':[]})}
  supplement={'book_id':'lebl-analysis','title':'Basic Analysis I','author':'Jiří Lebl','source':'https://www.jirka.org/ra/','license':'CC BY-SA 4.0','locator':'PDF 162','text':'A mean value theorem requires continuity and differentiability.'}
  captured=[]
  class Client:
   cfg={'vision':True,'model':'isolated-test'}
   def __init__(self,*a):self.step=0
   def check(self):pass
   def chat(self,messages,*args):
    self.step+=1
    if self.step==1:return json.dumps({'numbers':['1'],'questions':[{'number':'1','question':'mean value theorem'}]})
    if self.step==2:
     captured.extend(messages[-1]['content']);return json.dumps({'references':[{'key':'own-1','number':'1','book_page':2,'confidence':1,'question':'User textbook question','answer':'2','solution':'Own-page derivation','answer_source':'textbook','answer_page':1}]})
    return json.dumps({'items':[{'number':'1','question_key':'own-1','homework_page':1,'recognized':'2','reason':'Answer agrees','first_error':'无','reading_blocked':False,'improvements':[],'answer_status':'correct','proof_status':'not_applicable','verdict':'correct'}]})
  rid=None
  try:
   with patch.object(core,'book',return_value=b),patch.object(core,'Client',Client),patch.object(core,'prepare_submission',return_value=[{'image':b'x','source':'isolated'}]),patch.object(core,'png_page',return_value=b'x'),patch.object(core,'retrieve_reference',return_value=[supplement]),patch.object(original_markup,'sources',return_value=[('unused',0)]),patch.object(original_markup,'archive_sources',return_value=[]),patch.object(original_markup,'prepare_crops'):
    rid,result=grading_v2.grade_v2(b['id'],[{'kind':'pdf_pages','page':2,'end_page':2}],['unused'],threading.Event(),lambda p:None)
   self.assertEqual(result['items'][0]['book_page'],2);self.assertEqual(result['items'][0]['question'],'User textbook question')
   self.assertEqual(result['items'][0]['answer_source'],'independent_solution')
   self.assertEqual(result['public_reference_sources'][0]['source'],supplement['source'])
   self.assertTrue(any('不得用这些教材的题号匹配用户原题' in row.get('text','') for row in captured))
  finally:
   if rid:
    with core.connection() as c:c.execute('DELETE FROM reports WHERE id=?',(rid,))
