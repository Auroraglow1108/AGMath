import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
import _isolated_env
import book_index,core
from grading_v2 import answer_pages
class BookIndexTests(unittest.TestCase):
 def test_repeated_review_heading_with_a_folio_is_not_a_new_exercise(self):
  texts=['']*12
  texts[6]='综合练习题       5\n2. 证明'
  scanned={1:[('第1章 函数',1),('1.1 定义',2),('综合练习题',4),('第2章 积分',7)]}
  idx=book_index.build(texts,[(1,str(p-2),p) for p in range(3,13)],scanned_contents=scanned)
  self.assertEqual([r['page'] for r in idx['exercises']],[6])
 def test_chapter_and_nested_same_name_on_one_page_keep_their_levels(self):
  rows=[dict(title='第9章 数项级数',page=3,level=1),dict(title='数项级数',page=3,level=2)]
  marks=[dict(rows[0]),dict(title='§1 数项级数的收敛性',page=3,level=2),dict(rows[1],level=3)]
  book_index.merge_bookmarks(rows,marks,['']*5)
  self.assertEqual([(r['title'],r['level']) for r in rows],[(r['title'],r['level']) for r in marks])
 def test_conflicting_bookmark_destinations_are_checked_against_heading_lines(self):
  texts=['']*12
  texts[3]='4.2.1 Additional Exercises\n1. Compute the following sums.'
  texts[5]='Index of Names\nNames are sorted alphabetically.'
  texts[10]='INDEX OF NAMES\nZeno, 52'
  printed=[dict(title='4.2.1 Additional Exercises',page=4,level=3,key='e:4.2.1'),
           dict(title='Index of Names',page=11,printed_page=9,level=2)]
  bookmarks=[dict(title='Additional Exercises',page=3,level=3),dict(title='Index of Names',page=6,level=1)]
  covered=book_index.merge_bookmarks(printed,bookmarks,texts)
  self.assertEqual([(r['page'],r['level']) for r in printed],[(4,3),(6,1)])
  self.assertIn((3,'Additional Exercises'),covered)
  self.assertNotIn('printed_page',printed[1])
 def test_compound_exercise_headings_in_english_textbooks(self):
  self.assertEqual(book_index.exercise_key('7.3 Discussion and Exercises'),'e:7.3')
  for label in ['Discussion and Exercises','Discussion & Exercises','Reading Questions','Practice Problems','Additional Exercises']:
   self.assertIsNotNone(book_index.EXERCISE_LABEL.fullmatch(label))
  for label in ['About the Exercises','Good Proofs in Practice','Applied Optimization Problems']:
   self.assertIsNone(book_index.EXERCISE_LABEL.fullmatch(label))
 def test_all_tests_use_disposable_database(self):self.assertEqual(core.ROOT,Path(_isolated_env.temporary.name))
 def fixture(self):
  texts=['']*35;texts[1]='目录\n第1章 函数........1\n第1节 定义........2\n习题1.1........4\n第2节 极限........7\n习题1.2........9\n第2章 导数........13\n部分习题答案与提示........20'
  texts[8]='习题1.1\n1. 求值';texts[13]='习题1.2\n1. 求极限';texts[24]='部分习题答案与提示\n习题1.1\n1. 2';texts[25]='习题1.2\n1. 0'
  return book_index.build(texts)
 def test_offset_is_inferred_not_hardcoded(self):self.assertEqual(self.fixture()['printed_offset'],5)
 def test_contents_rows_point_to_body_not_contents_page(self):
  index=self.fixture();self.assertEqual(index['contents_pages'],[2]);self.assertTrue(all(r['page']!=2 for r in index['toc']));self.assertEqual(index['toc'][0]['page'],6)
 def test_exercises_do_not_include_answers_or_lecture_pages(self):
  index=self.fixture();rows=index['exercises'];self.assertEqual([(r['page'],r['end_page']) for r in rows],[(9,11),(14,17)]);self.assertEqual(len(rows),2)
 def test_new_selection_uses_exercise_ids(self):
  index=self.fixture();b={'pages':35,'index_json':json.dumps(index)};selected=[index['exercises'][0]['id']]
  self.assertEqual(core.ranges(b,selected),[9,10,11]);self.assertEqual(core.selection_labels(b,selected),['习题1.1'])
 def test_answer_sections_follow_selected_exercise_not_row_number(self):
  index=self.fixture();b={'pages':35,'index_json':json.dumps(index)}
  self.assertEqual(answer_pages(b,index,[index['exercises'][1]['id']]),[26,27,28,29])
 def test_stale_exercise_id_is_rejected(self):
  b={'pages':35,'index_json':json.dumps(self.fixture())}
  with self.assertRaises(ValueError):core.ranges(b,['exercise:does-not-exist'])
 def test_uncalibrated_contents_not_falsely_mapped(self):
  texts=['']*35;texts[1]='目录\n第1章 函数........1\n第1节 定义........2\n习题1.1........4\n第2节 极限........7'
  index=book_index.build(texts);self.assertIsNone(index['printed_offset']);self.assertEqual(index['exercises'],[])
 def test_legacy_verified_index_keeps_original_chapters(self):
  index={'toc':[{'title':'第1章 行列式','page':11,'level':1},{'title':'第2章 矩阵','page':42,'level':1}],'exercises':[{'title':'习题1 · 行列式','page':37},{'title':'习题答案','page':219}],'texts':['']*239}
  index=book_index.finish(index,239);self.assertEqual(len(index['exercises']),1);self.assertEqual(index['exercises'][0]['end_page'],41)
 def test_decorated_contents_exercise_not_lost(self):self.assertEqual(book_index.leader_entry('::: ::: 习题2. 7 ........163'),('习题2.7',163))
 def test_numeric_bookmarks_are_never_sections(self):
  texts=['']*35
  outline=[(1,'目录',2),*( (1,str(page-5),page) for page in range(6,36))]
  empty=book_index.build(texts,outline)
  self.assertTrue(book_index.directory_missing(empty))
  self.assertEqual([r['title'] for r in book_index.directory_rows(empty)],['目录'])
  scanned={2:[('第1章 基础',1),('1.1 几何',1),('习题',5),('第2章 应用',9),('习题',13)]}
  index=book_index.build(texts,outline,scanned_contents=scanned)
  self.assertFalse(book_index.directory_missing(index))
  self.assertEqual(index['printed_offset'],5)
  self.assertEqual([(r['chapter'],r['page']) for r in index['exercises']],[('1',10),('2',18)])
  self.assertEqual([(r['title'],r['page']) for r in index['toc'][1:]],[(title,page+5) for title,page in scanned[2]])
 def test_double_column_printed_contents_keeps_reading_order_and_wraps(self):
  from directory_scan import best_columns
  left=[('Chapter 1 Functions',1),('1.1 Questions and',None),('Examples',2),('1.2 Derivatives',5),('1.3 Graphs',6),('1.4 Applications',7),('Exercises',8)]
  right=[('Chapter 2 Series',10),('2.1 Sequences',11),('2.2 Taylor Series',12),('2.3 Convergence',13),('2.4 Error Terms',16),('Exercises',17)]
  boxes=[]
  for start,end,column in ((.08,.45,left),(.55,.92,right)):
   for i,(title,page) in enumerate(column):
    y=.20+i*.035
    boxes.append((start,y,start+.24,y+.016,title))
    if page is not None:boxes.append((end-.027,y,end,y+.016,str(page)))
  entries=best_columns(boxes)
  self.assertEqual(entries,[left[0],('1.1 Questions and Examples',2),*left[3:],*right])
 def test_digital_bookmarks_fill_printed_directory_gaps(self):
  texts=['']*52
  outline=[(1,'Table of Contents',2),(1,'Chapter 1 Functions',6),(1,'Chapter 2 Series',15)]
  directory={2:[('Chapter 1 Functions',1),('1.1 Linear Maps',2),('Chapter 2 Series',10),('2.1 Sequences',11),('2.2 Limits',13)]}
  index=book_index.build(texts,outline,scanned_contents=directory)
  self.assertEqual(index['offset_support'],2)
  self.assertEqual([(r['title'],r['page']) for r in index['toc'][1:]],[(title,page+5) for title,page in directory[2]])
if __name__=='__main__':unittest.main()
