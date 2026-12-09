"""Bounded exact polynomial/rational checks. No eval, code execution or model parsing."""
from fractions import Fraction
from itertools import product
import re

MAX_TERMS = 256
MAX_TOKENS = 300

def tidy(poly):
    out = {m: c for m, c in poly.items() if c}
    if len(out) > MAX_TERMS or any(sum(p for _, p in m) > 20 or
            c.numerator.bit_length() > 2048 or c.denominator.bit_length() > 2048 for m,c in out.items()):
        raise ValueError('Expression exceeds algebra checking limits')
    return out

def add(a,b,sign=1):
    out=dict(a)
    for m,c in b.items():out[m]=out.get(m,Fraction())+sign*c
    return tidy(out)

def mul(a,b):
    if len(a)*len(b)>MAX_TERMS*4:raise ValueError('Polynomial too large')
    out={}
    for m,c in a.items():
        for n,d in b.items():
            powers=dict(m)
            for v,p in n:powers[v]=powers.get(v,0)+p
            key=tuple(sorted(powers.items()));out[key]=out.get(key,Fraction())+c*d
    return tidy(out)

ONE={():Fraction(1)}

class Expr:
    def __init__(self,num,den=None):
        self.num=tidy(num);self.den=ONE if den is None else tidy(den)
        if not self.den:raise ValueError('Zero denominator')
    def plus(self,other,sign=1):return Expr(add(mul(self.num,other.den),mul(other.num,self.den),sign),mul(self.den,other.den))
    def times(self,other):return Expr(mul(self.num,other.num),mul(self.den,other.den))
    def divide(self,other):return Expr(mul(self.num,other.den),mul(self.den,other.num))
    def power(self,n):
        if not -8<=n<=8:raise ValueError('Exponent too large')
        out=Expr(ONE);base=self if n>=0 else Expr(self.den,self.num)
        for _ in range(abs(n)):out=out.times(base)
        return out

TOKEN=re.compile(r'\\(?:dfrac|tfrac|frac)|\\(?:alpha|beta|gamma|delta|theta|lambda|mu|sigma|tau|omega)|[A-Za-z\u0370-\u03ff](?:_(?:\{[A-Za-z0-9]+\}|[A-Za-z0-9]))?|\d+(?:\.\d+)?|[+*/^(){}-]')

class Parser:
    def __init__(self,text):
        text=re.sub(r'\\(?:left|right)\b|\\[,!;:]','',str(text)).replace('−','-')
        text=re.sub(r'\\(?:cdot|times)\b','*',text)
        text=re.sub(r'\s+','',text)
        if len(text)>1200:raise ValueError('Formula too long')
        self.tokens=[];pos=0
        while pos<len(text):
            match=TOKEN.match(text,pos)
            if not match:raise ValueError('Unsupported mathematical notation')
            self.tokens.append(match[0]);pos=match.end()
        if len(self.tokens)>MAX_TOKENS:raise ValueError('Too many tokens')
        self.pos=0;self.depth=0
    def peek(self):return self.tokens[self.pos] if self.pos<len(self.tokens) else ''
    def take(self):
        value=self.peek()
        if not value:raise ValueError('Incomplete expression')
        self.pos+=1;return value
    def parse(self):
        value=self.sum()
        if self.peek():raise ValueError('Unexpected token')
        return value
    def sum(self):
        out=self.product()
        while self.peek() in ('+','-'):
            sign=self.take();out=out.plus(self.product(),1 if sign=='+' else -1)
        return out
    def product(self):
        out=self.unary()
        while self.peek():
            if self.peek() in ('*','/'):
                op=self.take();other=self.unary();out=out.times(other) if op=='*' else out.divide(other)
            elif self.peek() not in ('+','-',')','}','^'):
                out=out.times(self.unary())
            else:break
        return out
    def unary(self):
        if self.peek() in ('+','-'):
            sign=self.take();value=self.unary()
            return value if sign=='+' else Expr({m:-c for m,c in value.num.items()},value.den)
        out=self.atom()
        if self.peek()=='^':
            self.take();negative=1
            if self.peek()=='-':self.take();negative=-1
            exponent=self.atom()
            if set(exponent.num)-{()} or set(exponent.den)-{()}:raise ValueError('Symbolic exponent')
            n=exponent.num.get((),Fraction())/exponent.den[()]
            if n.denominator!=1:raise ValueError('Noninteger exponent')
            out=out.power(negative*int(n))
        return out
    def atom(self):
        token=self.take()
        if token in ('(','{'):
            self.depth+=1
            if self.depth>24:raise ValueError('Expression nesting too deep')
            out=self.sum();end=self.take();self.depth-=1
            if end!=(')' if token=='(' else '}'):raise ValueError('Mismatched bracket')
            return out
        if token in (r'\frac',r'\dfrac',r'\tfrac'):
            if self.peek()!='{':raise ValueError('Fraction requires braces')
            numerator=self.atom()
            if self.peek()!='{':raise ValueError('Fraction requires denominator')
            return numerator.divide(self.atom())
        if re.fullmatch(r'\d+(?:\.\d+)?',token):
            if len(token)>24:raise ValueError('Number too large')
            return Expr({():Fraction(token)})
        if token[0].isalpha() or token.startswith('\\'):
            token=re.sub(r'_([A-Za-z0-9])$',r'_{\1}',token)
            return Expr({((token,1),):Fraction(1)})
        raise ValueError('Unexpected mathematical token')

def parse(text):return Parser(text).parse()

def evaluate(expr,values):
    def polynomial(poly):return sum((c*product_value(m) for m,c in poly.items()),Fraction())
    def product_value(m):
        out=Fraction(1)
        for name,power in m:out*=values[name]**power
        return out
    return polynomial(expr.num)/polynomial(expr.den)

def compare(left,right):
    try:
        a,b=parse(left),parse(right)
        difference=add(mul(a.num,b.den),mul(b.num,a.den),-1)
        variables=sorted({v for p in (a.num,a.den,b.num,b.den) for m in p for v,_ in m})
        if len(variables)>6:return None
        result={'equal':not difference,'left':left,'right':right,'variables':variables}
        if difference:
            samples=product((1,2,3,0,-1),repeat=len(variables))
            for n,values in enumerate(samples):
                if n>=125:break
                assignment=dict(zip(variables,values))
                try:x,y=evaluate(a,assignment),evaluate(b,assignment)
                except ZeroDivisionError:continue
                if x!=y:
                    result.update(counterexample=assignment,left_value=str(x),right_value=str(y));break
        return result
    except (ValueError,ZeroDivisionError,RecursionError,OverflowError):
        return None

MATH=re.compile(r'\\\((.*?)\\\)|\\\[(.*?)\\\]|\$\$(.*?)\$\$|(?<!\$)\$([^$\n]+)\$',re.S)
MARKER=re.compile(r'因式分解|展开|配方|恒等|化简|通分|约分|整理(?:可?得|为)')
NEGATED=re.compile(r'错误|不成立|并非|不能|误写|不正确|不等价')

def checks(text):
    """Only asserted algebraic transformations; not equations posed as constraints."""
    out=[]
    for match in list(MATH.finditer(str(text)[:20000]))[:64]:
        context=str(text)[max(0,match.start()-90):match.start()]
        tail=str(text)[match.end():match.end()+25]
        if not MARKER.search(context) or NEGATED.search(context[-45:]+tail):continue
        formula=next(x for x in match.groups() if x is not None)
        if any(command in formula for command in (r'\lim',r'\sum',r'\int',r'\neq',r'\ne ',r'\begin')):continue
        sides=formula.strip().rstrip('.,;，。；').split('=')
        for left,right in zip(sides,sides[1:]):
            # A bare "=0" is a possible equation under the problem's hypotheses.
            if not re.search(r'[+*/^()-]|\\frac|\\dfrac',left) or not re.search(r'[+*/^()-]|\\frac|\\dfrac',right):continue
            result=compare(left.strip(),right.strip())
            if result is not None:out.append(result)
    return out

def issues(text):
    out=[]
    for check in checks(text):
        if check['equal']:continue
        message='代数恒等变形不成立：'+check['left']+' = '+check['right']
        if check.get('counterexample'):
            message+='；代入 '+', '.join(f'{k}={v}' for k,v in check['counterexample'].items())
            message+=f" 时左边为 {check['left_value']}，右边为 {check['right_value']}"
        out.append(message+'。请重新独立求解，检查原题条件和参考答案，不要只改写解释。')
    return out
