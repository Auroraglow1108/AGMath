"""Exact arithmetic checks; never executes submitted code."""
import re,ast
from fractions import Fraction

def number(text):
 text=text.strip().replace('−','-').replace('—','-')
 node=ast.parse(text,mode='eval').body
 def walk(n):
  if isinstance(n,ast.Constant) and type(n.value) is int and abs(n.value)<10**9:return Fraction(n.value)
  if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):return walk(n.operand)*(1 if isinstance(n.op,ast.UAdd) else -1)
  if isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
   a,b=walk(n.left),walk(n.right)
   if isinstance(n.op,ast.Add):return a+b
   if isinstance(n.op,ast.Sub):return a-b
   if isinstance(n.op,ast.Mult):return a*b
   return a/b
  raise ValueError('Not a numeric expression')
 return walk(node)
def determinant(matrix):
 n=len(matrix)
 if not 1<=n<=8 or any(len(row)!=n for row in matrix):raise ValueError('Not a small square matrix')
 a=[[Fraction(x) for x in row] for row in matrix];result=Fraction(1)
 for col in range(n):
  pivot=next((r for r in range(col,n) if a[r][col]),None)
  if pivot is None:return Fraction(0)
  if pivot!=col:a[col],a[pivot]=a[pivot],a[col];result=-result
  value=a[col][col];result*=value
  for row in range(col+1,n):
   factor=a[row][col]/value
   for k in range(col+1,n):a[row][k]-=factor*a[col][k]
 return result

def checks(text):
 out=[]
 for match in re.finditer(r'\\begin\{vmatrix\}(.*?)\\end\{vmatrix\}\s*=\s*([+-]?\d+)',str(text),re.S):
  try:
   rows=[[number(v) for v in row.split('&')] for row in re.split(r'\\\\',match[1]) if row.strip()];value=determinant(rows);claim=number(match[2]);out.append({'matrix':[[str(v) for v in row] for row in rows],'exact_determinant':str(value),'written_value':str(claim),'equal':value==claim})
  except (ValueError,SyntaxError,ZeroDivisionError,OverflowError):pass
 return out
