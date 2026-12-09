import os,tempfile,sys,json,threading,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
from _isolated_env import temporary
from _reference_fixture import add_reference_fixture
import core
class CoreTests(unittest.TestCase):
 def item(self,**changes):
  row={'number':'1','match':'matched','confidence':.95,'book_page':3,'book_quote':'Find the inverse of the matrix','homework_page':1,'recognized':'A inverse = ...','uncertain':[],'verdict':'correct','reason':'checked','first_error':'无','solution':'steps','improvements':[]};row.update(changes);return row
 def validate(self,row):return core.validate_report({'summary':'Summary','items':[row]},{3:'Exercise 1. Find the inverse of the matrix A.'},1)['items'][0]
 def test_quote_verified(self):self.assertEqual(self.validate(self.item())['verdict'],'correct')
 def test_hallucinated_quote_not_graded(self):self.assertEqual(self.validate(self.item(book_quote='invented question'))['verdict'],'uncertain')
 def test_unclear_handwriting_not_graded(self):self.assertEqual(self.validate(self.item(uncertain=['ambiguous minus sign']))['verdict'],'uncertain')
 def test_low_match_not_graded(self):self.assertEqual(self.validate(self.item(confidence=.5))['verdict'],'uncertain')
 def test_unmatched_not_graded(self):self.assertEqual(self.validate(self.item(match='unmatched'))['verdict'],'uncertain')
 def test_page_reference_checked(self):
  with self.assertRaises(ValueError):self.validate(self.item(homework_page=99))
 def test_schema_failure_not_saved(self):
  with self.assertRaises(ValueError):core.validate_report({'summary':'x','items':[{}]},{},1)
 def test_api_only_https_without_inline_secrets(self):
  for u in ['http://example.org','https://a:b@example.org','https://example.org?key=secret']:
   with self.assertRaises(ValueError):core.endpoint(u)
 def test_cancellation_prevents_request(self):
  event=threading.Event();event.set()
  with self.assertRaises(InterruptedError):core.Client(event).chat([])
 def test_reference_retrieval_preserves_attribution(self):
  with tempfile.TemporaryDirectory() as folder:
   add_reference_fixture(Path(folder))
   with patch.object(core,'ASSETS',Path(folder)):
    rows=core.retrieve_reference('矩阵 逆矩阵')
  self.assertTrue(rows);self.assertTrue(all(r['source'].startswith('https://') and r.get('author') and r.get('book_id') for r in rows));self.assertTrue(any('matrix' in r['text'].lower() for r in rows))
 def test_chapter_boundary_uses_parent_level(self):
  b={'pages':12,'index_json':json.dumps({'toc':[{'title':'one','page':1,'level':1},{'title':'sub','page':3,'level':2},{'title':'two','page':7,'level':1}]})};self.assertEqual(core.ranges(b,[0]),list(range(1,7)));self.assertEqual(core.ranges(b,[1]),list(range(3,7)))
 def test_png_jpeg_import_preserves_full_image(self):
  from PIL import Image
  p=Path(temporary.name)/'assignment with spaces.png';Image.new('RGB',(800,500),'white').save(p);rows=core.prepare_submission([str(p)],threading.Event(),lambda p:None);self.assertEqual(len(rows),1);self.assertTrue(rows[0]['image'].startswith(b'\x89PNG'))
 def test_full_pipeline_persists_only_validated_report(self):
  from unittest.mock import patch
  from PIL import Image
  p=Path(temporary.name)/'fixture-answer.png';Image.new('RGB',(800,500),'white').save(p)
  evidence='Exercise 1. Find the inverse of the matrix A.'
  index={'toc':[{'title':'矩阵 matrix','page':1,'level':1}],'texts':[evidence],'exercises':[],'scanned':0}
  book_path=Path(temporary.name)/'fixture-matrix.pdf'
  with core.fitz.open() as doc:
   doc.new_page().insert_text((40,40),evidence)
   doc.save(book_path)
  with core.connection() as c:c.execute('INSERT OR REPLACE INTO books(id,title,path,pages,index_json) VALUES(?,?,?,?,?)',('fixture','Synthetic fixture',str(book_path),1,json.dumps(index)))
  expected={'summary':'Synthetic interface test, not real AI judgement','items':[self.item(book_page=1)]}
  class FakeClient:
   def __init__(self,event):self.cancel=event;self.cfg={'vision':True,'model':'MOCK ONLY'};self.n=0
   def check(self):
    if self.cancel.is_set():raise InterruptedError()
   def chat(self,messages,json_mode=False):
    self.n+=1;return json.dumps({'pages':[1],'observations':'matrix inverse'}) if self.n==1 else json.dumps(expected)
  with tempfile.TemporaryDirectory() as folder:
   add_reference_fixture(Path(folder))
   with patch.object(core,'Client',FakeClient),patch.object(core,'ASSETS',Path(folder)):
    rid,result=core.legacy_grade('fixture',[0],[str(p)],threading.Event(),lambda p:None)
  self.assertEqual(result['items'][0]['verdict'],'correct');self.assertTrue(result['knowledge_sources'])
  with core.connection() as c:self.assertIsNotNone(c.execute('SELECT * FROM reports WHERE id=?',(rid,)).fetchone())
 def test_long_conversation_memory_survives_reopen(self):
  from unittest.mock import patch
  import conversation
  with core.connection() as c:
   c.execute('INSERT OR REPLACE INTO reports(id,book,chapters,result,files) VALUES(100,?,?,?,?)',('fixture','[]','{}','[]'))
   c.executemany('INSERT INTO chats VALUES(?,?,?)',[(100,'user' if i%2==0 else 'assistant',f'Persistent lesson {i}') for i in range(16)])
  class MemoryClient:
   def __init__(self,event):pass
   def chat(self,messages):return 'Student corrected inverse assumption; prove invertibility first.'
  with patch.object(conversation,'Client',MemoryClient):messages=conversation.context_and_memory(100,{},'Recall the condition',threading.Event(),lambda p:None)
  self.assertEqual(len(messages),14);self.assertIn('prove invertibility',messages[0]['content'])
  with core.connection() as c:self.assertIn('prove invertibility',c.execute('SELECT summary FROM memories WHERE report=100').fetchone()[0])
 def test_stopped_chat_not_persisted(self):
  import conversation
  event=threading.Event();event.set()
  with self.assertRaises(InterruptedError):conversation.remember_exchange(101,'late question','late answer',event)
  with core.connection() as c:self.assertEqual(c.execute('SELECT count(*) FROM chats WHERE report=101').fetchone()[0],0)
 def test_http_error_reports_detail_without_key(self):
  import io,urllib.error
  from unittest.mock import patch
  key='private-test-key'
  error=urllib.error.HTTPError('https://example.org',400,'Bad Request',{},io.BytesIO(json.dumps({'error':{'message':'unknown model '+key}}).encode()))
  with patch.object(core,'secret',return_value=key),patch.object(core.urllib.request,'urlopen',side_effect=error):
   client=core.Client();client.cfg={'url':'https://example.org','model':'missing'}
   with self.assertRaises(ValueError) as caught:client.chat([{'role':'user','content':'test'}])
   self.assertIn('unknown model',str(caught.exception));self.assertNotIn(key,str(caught.exception))
   self.assertNotIn(key,(core.ROOT/'data/last-service-error.json').read_text('utf8'))
 def test_notebook_section_selection_survives_reopen(self):
  import ag_notebook,study_records
  study_records.ensure_extra();result={'book':'fixture','items':[self.item()]};nid=ag_notebook.collect(123,result,self.item(id='1'))
  extra={'values':{'question':'完整题面','extension':'不得出现在PDF的拓展内容'},'included':['question','solution']}
  with core.connection() as c:c.execute('UPDATE notebook SET fields_json=? WHERE id=?',(json.dumps(extra),nid))
  row=next(r for r in ag_notebook.entries() if r['id']==nid);values,included=study_records.fields(row);self.assertEqual(values['question'],'完整题面');self.assertNotIn('extension',included)
 def test_math_formula_keeps_fraction_command(self):
  from math_render import pieces
  text=r'Q=\frac{7}{11}+\begin{pmatrix}1&2\\3&4\end{pmatrix}'
  parsed=list(pieces(text));self.assertEqual(parsed,[(True,text)])
 def test_math_mixed_text_keeps_surrounding_words(self):
  from math_render import pieces
  parsed=list(pieces(r'中文\(\frac{1}{2}\)尾部'));self.assertEqual(parsed,[(False,'中文'),(True,r'\frac{1}{2}'),(False,'尾部')])
 def assessment(self,**changes):
  from grading_v2 import validate_item
  item={'number':'1','question_key':'r','homework_page':1,'reading_blocked':False,'recognized':'clear work','reason':'specific reason','first_error':'none','improvements':[],'uncertain':['非关键笔迹'],'answer_status':'correct','proof_status':'not_applicable','verdict':'correct','bbox':[.1,.1,.8,.4]};item.update(changes)
  refs={'r':{'number':'1','question':'actual question','answer':'2','solution':'verified steps','book_page':1,'answer_source':'textbook','answer_page':3,'confidence':.96}}
  return validate_item(item,refs,1,[1])
 def test_logic_gap_is_not_recognition_uncertainty(self):self.assertEqual(self.assessment(proof_status='gap',answer_status='not_applicable')['verdict'],'partial')
 def test_invalid_proof_is_incorrect(self):self.assertEqual(self.assessment(proof_status='invalid',answer_status='not_applicable')['verdict'],'incorrect')
 def test_wrong_answer_is_incorrect_despite_noncritical_penmanship(self):self.assertEqual(self.assessment(answer_status='incorrect')['verdict'],'incorrect')
 def test_unreadable_critical_symbol_is_uncertain(self):self.assertEqual(self.assessment(reading_blocked=True,uncertainty_reason='第2行正负号无法辨认')['verdict'],'uncertain')
 def test_missing_reference_not_forced_correct(self):self.assertEqual(self.assessment(question_key='missing')['verdict'],'uncertain')
 def test_source_crop_uses_original_pixels(self):
  from original_markup import prepare_crops
  from PIL import Image
  source=Path(temporary.name)/'original-photo.png';Image.new('RGB',(800,1000),'white').save(source);result={'items':[{'id':'1','homework_page':1,'bbox':[.1,.2,.8,.5]}]};prepare_crops(999,result,[str(source)]);item=result['items'][0];self.assertTrue(Path(item['original_crop']).exists());self.assertEqual(item['crop_scope'],'answer_region')
 def test_exact_numeric_determinant_prevents_false_error(self):
  from math_checks import determinant
  self.assertEqual(determinant([[1,1,1],[3,2,1],[2,3,-1]]),5)
  self.assertEqual(determinant([[2,-3,2],[1,4,-3],[3,-1,-1]]),-16)
 def test_exact_math_never_executes_source(self):
  from math_checks import number
  with self.assertRaises(ValueError):number("__import__('os')")
 def test_unanswered_item_is_error_not_uncertain(self):self.assertEqual(self.assessment(work_status='blank',recognized='',answer_status='not_applicable',proof_status='not_applicable',verdict='incorrect')['verdict'],'incorrect')
 def test_report_math_normalization_keeps_formula(self):
  from math_render import readable_input,pieces
  text=readable_input('公式 a_{ij}=-a_{ji} 成立。');self.assertTrue(any(math and 'a_{ij}' in part for math,part in pieces(text)))
 def test_unescaped_tex_response_recovers_without_altering_formula(self):
  value=core.parse_json(r'{"solution":"\(D=\frac{1}{2}\)"}')
  self.assertEqual(value['solution'],r'\(D=\frac{1}{2}\)')
 def test_valid_json_formula_not_double_decoded(self):
  value=r'\(\begin{matrix}1&2\\3&4\end{matrix}\)'
  self.assertEqual(core.parse_json(json.dumps({'solution':value}))['solution'],value)
 def test_multiline_bare_determinant_is_one_formula(self):
  from math_render import pieces
  formula='D_2=\\begin{vmatrix}\n1&a&-1\\\\\n-1&b&1\\\\\n1&c&1\n\\end{vmatrix}.'
  self.assertEqual(list(pieces(formula)),[(True,formula)])
 def test_bare_scalar_exponent_is_promoted(self):
  from math_render import readable_input,pieces
  self.assertEqual(list(pieces(readable_input('E=mc^2'))),[(True,'E=mc^2')])
 def test_profile_persists_and_rejects_blank(self):
  import user_profile
  try:
   user_profile.save('小林 <学习>');self.assertEqual(user_profile.load()['name'],'小林 <学习>')
   with self.assertRaises(ValueError):user_profile.save('  ')
   self.assertEqual(user_profile.load()['name'],'小林 <学习>')
  finally:(core.ROOT/'data/profile.json').unlink(missing_ok=True)
 def test_api_import_help_is_offline_and_has_no_private_material(self):
  from help_page import PAGES
  self.assertTrue({'快速开始','接入 API 与排错','书架与阅读','自检与考试','错题本与导出'}.issubset(PAGES))
  self.assertIn('模型名称',PAGES['接入 API 与排错']);self.assertIn('PDF',PAGES['书架与阅读'])
 def test_svg_stretchy_determinant_fence_has_real_coordinates(self):
  from math_render import flatten_svg
  import xml.etree.ElementTree as ET
  root=ET.fromstring(flatten_svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><svg x="4" y="5" width="20" height="40" viewBox="0 -10 20 40"><path d="M0 0V40"/></svg></svg>'))
  nested=root[0];self.assertTrue(nested.tag.endswith('g'));self.assertIn('translate(4.0,15.0)',nested.attrib['transform'])
 def test_matrix_after_whitespace_does_not_swallow_math_delimiter(self):
  from math_render import pieces,readable_input
  formula=r'M_{11}=\begin{vmatrix}1&2\\3&4\end{vmatrix}'
  source='题目： \\('+formula+'\\)'
  self.assertEqual([p for math,p in pieces(readable_input(source)) if math],[formula])
 def test_display_matrix_delimiter_after_newline_is_not_nested(self):
  from math_render import pieces,readable_input
  formula=r'D_2=\begin{vmatrix}1&a&-1\\-1&b&1\\1&c&1\end{vmatrix}'
  source='计算\n \\['+formula+'\\]'
  self.assertEqual([p for math,p in pieces(readable_input(source)) if math],[formula])
if __name__=='__main__':unittest.main()
