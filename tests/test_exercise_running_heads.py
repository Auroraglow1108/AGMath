import sys, unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'source'))
import book_index


class ExerciseRunningHeadTests(unittest.TestCase):
 def test_running_heads_do_not_split_a_bookmarked_exercise_set(self):
  texts=['']*18
  outline=[(1,'Chapter 1 Recursion',1),(2,'Exercises',4),(1,'Chapter 2 Trees',12)]
  texts[3]='Some preceding text\nExercises\n1. Explain the algorithm.'
  texts[4]='5\nExercises\n2. Show that it terminates.'
  texts[6]='Exercises\n3. Can the bound be improved?'
  texts[8]='4. Prove your result.\nExercises\n9'
  # The second chapter has an exercise heading but the bookmarks omit it.
  texts[12]='Exercises\n1. Draw the tree.'
  texts[14]='Exercises\n2. Count the leaves.'
  # A real heading below the running head begins another set on this page.
  texts[16]='Exercises\n3. Traverse the tree.\nExercises\n1. Construct a forest.'
  groups=book_index.build(texts,outline)['exercises']
  self.assertEqual([(row['page'],row['end_page']) for row in groups],[(4,11),(13,16),(17,18)])

 def test_body_review_without_chapter_does_not_duplicate_a_directory_review(self):
  texts=['']*24;texts[9]='综合练习\n1. 求极限。';texts[17]='综合练习\n1. 证明收敛。'
  outline=[(1,'第1章 函数',3),(2,'综合练习',10),(1,'第2章 极限',14)]
  result=book_index.build(texts,outline)
  self.assertEqual([(r['title'],r['page'],r['chapter']) for r in result['exercises']],
                   [('综合练习',10,'1'),('综合练习',18,'2')])


if __name__=='__main__':unittest.main()
