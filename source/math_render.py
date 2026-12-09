"""Local math images, with the original formula preserved on render failure."""
import atexit
from collections import OrderedDict
from contextlib import suppress
import shutil,sys,re,html,hashlib,threading,json,subprocess
from queue import Empty, Queue
from pathlib import Path
from core import ROOT,ASSETS
vendor=ROOT/'vendor'
if vendor.exists() and str(vendor) not in sys.path:sys.path.insert(0,str(vendor))
_LOCK=threading.Lock()
_BS=chr(92)
_DELIMITERS=[re.escape(_BS+'[')+'(.*?)'+re.escape(_BS+']'),re.escape(_BS+'(')+'(.*?)'+re.escape(_BS+')'),re.escape('$$')+'(.*?)'+re.escape('$$'),re.escape('$')+'([^$'+chr(92)+'n]+)'+re.escape('$')]
_PREFIX=r'(?:[A-Za-z0-9_{}^=+*/()., \t-]|\\(?!\(|\[))*'
_MATRIX='('+_PREFIX+re.escape(_BS+'begin{')+r'(?:[pbvVB]?matrix|smallmatrix|aligned\*?|align\*?|equation\*?|gather\*?|cases|array)\}.*?'+re.escape(_BS+'end{')+r'[^}]+\}(?:[ \t]*[.,])?)'
PATTERN=re.compile('|'.join(_DELIMITERS+[_MATRIX]),re.S|re.M)
_DELIMITED_PATTERN=re.compile('|'.join(_DELIMITERS),re.S|re.M)
_ENGINE=None
_LAYOUT_CACHE=OrderedDict()
_LAYOUT_CACHE_LOCK=threading.Lock()


class FormulaEngine:
 def __init__(self):
  runtime=ASSETS/'formula-runtime'
  self.process=subprocess.Popen(
   [str(runtime/'node.exe') if (runtime/'node.exe').is_file() else (shutil.which('node') or 'node'),str(runtime/'render.cjs'),'--stream'],
   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
   text=True,encoding='utf8',bufsize=1,
   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  self.responses=Queue()
  self.reader=threading.Thread(target=self.read,daemon=True)
  self.reader.start()

 def read(self):
  try:
   for line in self.process.stdout:
    self.responses.put(json.loads(line))
  except (OSError, ValueError):
   pass
  finally:
   self.responses.put(None)

 def request(self, payload):
  if self.process.poll() is not None:raise BrokenPipeError('Formula engine stopped')
  self.process.stdin.write(json.dumps(payload)+'\n')
  self.process.stdin.flush()
  try:
   result=self.responses.get(timeout=25)
  except Empty:
   raise TimeoutError('Formula engine timed out') from None
  if not isinstance(result,dict) or not ('svg' in result or 'error' in result):
   raise BrokenPipeError('Formula engine stopped')
  return result

 def close(self):
  if self.process.poll() is None:
   with suppress(OSError):self.process.kill()
  self.process.wait()
  self.reader.join(timeout=1)
  for stream in (self.process.stdin,self.process.stdout):
   with suppress(OSError):stream.close()


@atexit.register
def close_engine():
 global _ENGINE
 if _ENGINE is not None:
  engine,_ENGINE=_ENGINE,None
  engine.close()


def engine_request(payload):
 global _ENGINE
 for attempt in range(2):
  try:
   if _ENGINE is None:_ENGINE=FormulaEngine()
   return _ENGINE.request(payload)
  except TimeoutError:
   close_engine()
   raise
  except OSError:
   close_engine()
   if attempt:raise

def flatten_svg(svg):
 # QtSvg does not position nested SVG viewports like a browser does. Convert
 # stretchy fences to equivalent groups so determinant bars cannot disappear.
 import xml.etree.ElementTree as ET
 namespace='http://www.w3.org/2000/svg';ET.register_namespace('',namespace);root=ET.fromstring(svg)
 for node in list(root.iter())[1:]:
  if node.tag!='{'+namespace+'}svg':continue
  box=[float(value) for value in node.attrib.get('viewBox','0 0 1 1').split()]
  x=float(node.attrib.pop('x','0'));y=float(node.attrib.pop('y','0'));width=float(node.attrib.pop('width',str(box[2])));height=float(node.attrib.pop('height',str(box[3])))
  sx,sy=width/box[2],height/box[3]
  if node.attrib.get('preserveAspectRatio')!='none':sx=sy=min(sx,sy)
  tx=x+(width-box[2]*sx)/2-box[0]*sx;ty=y+(height-box[3]*sy)/2-box[1]*sy
  transform=node.attrib.pop('transform','');node.tag='{'+namespace+'}g';node.attrib.pop('viewBox',None);node.attrib.pop('preserveAspectRatio',None);node.set('transform',f'{transform} translate({tx},{ty}) scale({sx},{sy})'.strip())
 return ET.tostring(root,encoding='unicode')

def segments(text):
 text=repair_math_text(str(text))
 last=0
 pattern=PATTERN if _BS+'begin{' in text else _DELIMITED_PATTERN
 for match in pattern.finditer(text):
  if match.start()>last:yield False,str(text)[last:match.start()],False
  index=next(i for i,g in enumerate(match.groups()) if g is not None)
  yield True,match.groups()[index],index in (0,2,4);last=match.end()
 if last<len(str(text)):yield False,str(text)[last:],False
def pieces(text):
 for math,value,display in segments(text):yield math,value
def image(formula,color='#17202b'):
 if len(formula)>8000:raise ValueError('Formula too long')
 formula=normalize_formula(formula);cache=ROOT/'data/math-cache';cache.mkdir(exist_ok=True);path=cache/(hashlib.sha256(('mathjax-09:'+formula+color).encode()).hexdigest()+'.png')
 if path.exists():return path
 with _LOCK:
  if path.exists():return path
  from PySide6.QtSvg import QSvgRenderer
  from PySide6.QtGui import QImage,QPainter
  from PySide6.QtCore import QByteArray,QRectF,Qt
  def convert(basic):
   return engine_request({'formula':formula,'color':color,'basic':basic})
  result=convert(False)
  if result.get('error') and not re.search(r'\\(?:dv|pdv|qty|ket|bra|expval|comm|anticomm)\b',formula):result=convert(True)
  if result.get('error'):raise ValueError(result['error'])
  svg=flatten_svg(result['svg']);renderer=QSvgRenderer(QByteArray(svg.encode()))
  if not renderer.isValid():raise ValueError('Invalid rendered SVG')
  size=renderer.defaultSize();w=max(2,size.width());h=max(2,size.height())
  if w>9000 or h>9000:raise ValueError('Formula dimensions too large')
  im=QImage(w*3,h*3,QImage.Format_ARGB32);im.fill(Qt.transparent);painter=QPainter(im);painter.setRenderHint(QPainter.Antialiasing);renderer.render(painter,QRectF(0,0,w*3,h*3));painter.end()
  if not im.save(str(path)):raise OSError('Unable to save formula image')
  return path

def normalize_formula(formula):
 # TeX shorthand has the same value as braced digits. Make token boundaries
 # explicit to avoid extension parser failures; never infer missing operands.
 formula=repair_tex_escapes(formula).strip()
 return re.sub(r'\\(dfrac|tfrac|frac)([0-9])([0-9])',lambda m:'\\'+m[1]+'{'+m[2]+'}{'+m[3]+'}',formula)

def repair_tex_escapes(text):
 # Some APIs return valid JSON with single TeX backslashes. JSON decodes
 # \f and \b into controls, so restore only identifiable TeX commands.
 for control,suffix,command in [('\f','rac','frac'),('\b','egin','begin'),('\b','eta','beta'),('\t','ext{','text{'),('\t','imes','times'),('\r','ight','right')]:
  text=text.replace(control+suffix,'\\'+command)
 return text

def repair_math_text(text):
 text=repair_tex_escapes(text)
 stack=[]
 for match in re.finditer(r'\\[\[\]() ]',text):
  token=match[0]
  if token in ('\\[','\\('):stack.append(token)
  elif stack and token=={'\\[':'\\]','\\(':'\\)'}[stack[-1]]:stack.pop()
 # A streamed or copied final formula sometimes lacks its closing delimiter.
 # Close the span, without changing any mathematical tokens inside it.
 return text+''.join({'\\[':'\\]','\\(':'\\)'}[token] for token in reversed(stack))

def screen_formula(formula,color,max_width,display,defer_math):
 key=(ROOT,formula,color,max_width,display)
 with _LAYOUT_CACHE_LOCK:
  if key in _LAYOUT_CACHE:
   _LAYOUT_CACHE.move_to_end(key)
   return _LAYOUT_CACHE[key]
 if defer_math:
  placeholder='<span style="color:#75869a">…</span>'
  return '<br>'+placeholder+'<br>' if display else placeholder
 from PIL import Image
 path=image(formula,color)
 with Image.open(path) as im:
  w,h=im.size
  scale=min(18/17,max_width/(w/3))
  width,height=max(1,round(w/3*scale)),max(1,round(h/3*scale))
  # Qt chooses @2x/@3x siblings for the actual display density while keeping the same layout.
  screen=path.with_name(f'{path.stem}-screen-{width}x{height}.png')
  if not screen.exists():
   with _LOCK:
    if not screen.exists():
     for density in (3,2,1):
      target=screen.with_name(f'{screen.stem}@{density}x.png') if density>1 else screen
      im.resize((width*density,height*density),Image.Resampling.LANCZOS).save(target)
 tag=f'<img src="{screen.as_uri()}" width="{width}" height="{height}" style="vertical-align:middle">'
 result='<br>'+tag+'<br>' if display or h/3>85 or '\\begin' in formula else tag
 with _LAYOUT_CACHE_LOCK:
  _LAYOUT_CACHE[key]=result
  _LAYOUT_CACHE.move_to_end(key)
  if len(_LAYOUT_CACHE)>512:_LAYOUT_CACHE.popitem(last=False)
 return result

def render_html(text,color='#d7dee8',max_width=660,fragment=False,*,defer_math=False,cancelled=None):
 out=[]
 for math,part,display in segments(text):
  if cancelled and cancelled():raise InterruptedError()
  if math:
   try:
    out.append(screen_formula(part,color,max_width,display,defer_math))
   except Exception as error:
    try:(ROOT/'data/last-formula-error.json').write_text(json.dumps({'formula':part,'error':str(error)},ensure_ascii=False),encoding='utf8')
    except OSError:pass
    out.append('<span style="color:#c28638">〔此公式未能排版，原始内容已保留〕</span>')
  else:
   part=re.sub(r'(?m)^#{1,6}\s+','',part);part=re.sub(r'(?m)^---+$','',part);out.append(html.escape(part).replace('\n','<br>'))
 return ''.join(out) if fragment else '<div style="font-family:Inter Variable Text,Source Han Sans SC,Microsoft YaHei UI,Segoe UI;font-size:16px;line-height:1.6;color:'+color+'">'+''.join(out)+'</div>'


def readable_input(text):
 # Only promote clearly mathematical naked TeX spans; existing delimiters remain intact.
 parts=[]
 for is_math,part,display in segments(repair_math_text(str(text))):
  if is_math:parts.append(('\\[' if display else '\\(')+part+('\\]' if display else '\\)'));continue
  def wrap(m):
   span=m.group()
   if re.search(r'(?:[A-Za-z]:\\|https?://)',span):return span
   command=re.search(r'\\(?:frac|dfrac|tfrac|sqrt|sum|prod|int|iint|iiint|oint|oiint|lim|sin|cos|tan|log|ln|exp|det|vec|mathbf|mathbb|mathrm|text|begin|left|right|ce|pu|alpha|beta|gamma|lambda|theta|omega|Delta|Omega|infty|cdot|times|pm|leq?|geq?|neq|forall|exists|partial|nabla|dv|pdv|qty)\b',span)
   scalar='=' in span and len(span.strip())<140 and not re.search(r' {4,}|\ufffd|__',span) and re.search(r'[_^](?:\{[^{}]+\}|[A-Za-z0-9+-])',span)
   if (command or scalar or '_{' in span or '^{' in span) and len(span.strip())>1:return '\\('+span.strip()+'\\)'
   return span
  parts.append(re.sub(r'[^\u3400-\u9fff\n，。；：？！“”‘’]+',wrap,part))
 return ''.join(parts)
