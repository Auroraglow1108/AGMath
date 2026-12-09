"""Conservative, deterministic checks; never evaluate student code."""
import re,itertools
from fractions import Fraction

def abstained(text):
 value=re.sub(r"[\s，。！？!?,.、：:；;'\"‘’“”()（）_-]+",'',str(text)).casefold()
 return value in {'不知道','我不知道','不会','不会做','我不会','不会这题','不会做这题','不知道怎么做','不知道怎么写','不会写','不会解','没思路','没有思路','未回答','无答案','不清楚','未作答','没有作答','未写解答','没做','未做','放弃','略','idk','idonotknow','idontknow','dontknow','noidea','na'}

def _set_expr(text,universe=None):
 text=str(text).strip().strip('$')
 for a,b in [(r'\(',''),(r'\)',''),(r'\left',''),(r'\right',''),(r'\mathbin',''),(r'\cap','∩'),(r'\cup','∪'),(r'\setminus','-'),(r'\varnothing','0'),(r'\emptyset','0'),('∅','0'),(r'\complement','c')]:text=text.replace(a,b)
 text=re.sub(r'\^\s*\{c\}','^c',text).replace('′',"'").replace('^{\\mathrm{c}}','^c')
 text=re.sub(r'\\[,;! ]|\s+','',text)
 if not text or re.search(r"[^A-Z01()∩∪\-^c']",text):raise ValueError('Not a supported set expression')
 tokens=re.findall(r"\^c|[A-Z01()∩∪\-']",text);pos=0;variables=set()
 if ''.join(tokens)!=text:raise ValueError('Invalid set notation')
 def atom():
  nonlocal pos
  if pos>=len(tokens):raise ValueError()
  t=tokens[pos];pos+=1
  if t=='(':
   node=union()
   if pos>=len(tokens) or tokens[pos]!=')':raise ValueError()
   pos+=1
  elif re.fullmatch('[A-Z01]',t):
   node=('constant',t=='1') if t in ('0','1',universe) else ('var',t)
   if t==universe:node=('constant',True)
   if node[0]=='var':variables.add(t)
  else:raise ValueError()
  while pos<len(tokens) and tokens[pos] in ('^c',"'"):node=('not',node);pos+=1
  return node
 def intersection():
  nonlocal pos
  node=atom()
  while pos<len(tokens) and tokens[pos] in ('∩','-'):
   op=tokens[pos];pos+=1;right=atom();node=('and',node,('not',right) if op=='-' else right)
  return node
 def union():
  nonlocal pos
  node=intersection()
  while pos<len(tokens) and tokens[pos]=='∪':pos+=1;node=('or',node,intersection())
  return node
 tree=union()
 if pos!=len(tokens):raise ValueError()
 return tree,variables

def set_equivalent(student,reference,question):
 if not any(x in question for x in ('集合','子集',r'\subset','⊂','⊆',r'\cap',r'\cup','∩','∪')):return None
 if len(student)>400 or len(reference)>400:return None
 try:
  universe_match=re.search(r'全集(?:为|是|记为)?\s*(?:\\\(|\$)?\s*([A-Z])',question)
  universe=universe_match[1] if universe_match else None
  a,va=_set_expr(student,universe);b,vb=_set_expr(reference,universe)
  constraints=[]
  # Only use explicitly stated, positive subset assumptions.
  if not re.search(r'不(?:是|满足|成立|包含)|错误|否定',question):
   constraints=re.findall(r'([A-Z])\s*(?:\\subset(?:eq)?|⊆|⊂)\s*([A-Z])',question)
  variables=sorted(va|vb|{v for pair in constraints for v in pair})
  if len(variables)>6:return None
  def value(node,env):
   if node[0]=='constant':return node[1]
   if node[0]=='var':return env[node[1]]
   if node[0]=='not':return not value(node[1],env)
   if node[0]=='and':return value(node[1],env) and value(node[2],env)
   return value(node[1],env) or value(node[2],env)
  for bits in itertools.product((False,True),repeat=len(variables)):
   env=dict(zip(variables,bits))
   if any(env[x] and not env[y] for x,y in constraints):continue
   if value(a,env)!=value(b,env):return False
  return True
 except (ValueError,IndexError,RecursionError):return None

def blank_decision(student,q):
 if abstained(student):return 'incorrect','未给出可评分的数学答案。'
 forms=[q['answer']]+q.get('accepted',[])
 from studio_exam import exact
 if any(exact(student,x) for x in forms):return 'correct','答案正确，已核对等价形式。'
 checked=[set_equivalent(student,x,q['question']) for x in forms]
 if True in checked:return 'correct','集合表达式与标准答案等价，已结合题设关系逐项核对。'
 if checked and all(x is False for x in checked):return 'incorrect','集合表达式与标准答案不等价。'
 number=r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:/\d+)?'
 if re.fullmatch(number,student.strip()) and all(re.fullmatch(number,x.strip()) for x in forms):
  try:
   if not any(Fraction(student.strip())==Fraction(x.strip()) for x in forms):return 'incorrect','数值结果与标准答案不同。'
  except (ValueError,ZeroDivisionError):pass
 return None
