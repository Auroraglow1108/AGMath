"""Separate contents, exercise sections and answer sections; all pages are PDF pages."""
import re,unicodedata,collections,hashlib
from bisect import bisect_right
from difflib import SequenceMatcher

NUMBER=r'[零〇一二三四五六七八九十百\d]+'
INDEX_VERSION=7
ENGLISH_EXERCISE=r'(?:Exercises?|(?:Review|Additional|Supplementary|Section|Chapter) Exercises|Discussion (?:and|&) Exercises|(?:Practice|Review|Challenge) Problems|Reading Questions|Chapter Review|Practice Test)'
EXERCISE_LABEL=re.compile(r'^(?:习题|练习题|计算实习题|总练习题|总习题|'+ENGLISH_EXERCISE+r')$',re.I)
CONTENTS_LABEL=re.compile(r'^(?:总?目录|目次|(?:table of )?contents)(?:\s*[（(].*[）)])?$',re.I)
FRONT_LABEL=re.compile(r'^(?:总?目录|目次|(?:table of )?contents|封[面底一二三四]|扉页|书名页?|版权页?|出版说明|(?:第.+版)?前言|序(?:言)?|(?:front |back )?cover|title page|copyright(?: page)?|preface|foreword)$',re.I)
PAGE_LABEL=re.compile(r'^(?:(?:PDF\s*)?(?:(?:page|p\.)\s*|第\s*)?([0-9]{1,5})\s*(?:页)?(?:\s*(?:/|of)\s*\d{1,5}\s*(?:页)?)?|(?=[IVXLCDM]+$)M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))$',re.I)
SECTION_NUMBER=re.compile(r'^[*＊”‘“§\s]*(\d+(?:\.\d+){1,4})(?![\d.])[\s.、。]*(?=[^\d\s.])')
BARE_CHAPTER=re.compile(r'^(\d{1,3}|[A-Z])\s+(?=[^\d\W])')
ALPHA_SECTION=re.compile(r'^([A-Z](?:\.\d+){1,4})(?![\d.])[\s.、。]*(?=[^\d\s.])')
def number(value):
 value=re.sub(r'\s+','',value)
 if value.isdigit():return str(int(value))
 digits={c:i for i,c in enumerate('零一二三四五六七八九')};digits['〇']=0
 if '十' in value:
  left,right=value.split('十',1);return str((digits.get(left,1) if left else 1)*10+digits.get(right,0))
 return str(digits[value]) if value in digits else value
def clean(text):
 text=unicodedata.normalize('NFKC',str(text)).strip()
 text=re.sub(r'(?<=\d)\s*\.\s*(?=\d)', '.',text)
 text=re.sub(r'第\s*('+NUMBER+r')\s*([章节])',lambda m:'第'+number(m[1])+m[2],text)
 text=re.sub(r'习题\s*('+NUMBER+r')',lambda m:'习题'+number(m[1]),text)
 text=re.sub(r'(第\d+章)\s*[—-]元',r'\1一元',text)
 return re.sub(r'\s+',' ',text).strip()
def exercise_key(title,chapter=None,answers=False):
 t=re.sub(r'\s+','',clean(title)).replace('习颖','习题')
 if not answers and re.search(r'答案|解答|提示|参考文献',t):return None
 m=re.match(r'^习题('+NUMBER+r')((?:[.\-–—]\d+)*)',t)
 if m:return 'e:'+number(m[1])+re.sub(r'[-–—]','.',m[2])
 m=re.match(r'^第('+NUMBER+r')章习题',t)
 if m:return 'chapter:'+number(m[1])
 m=re.match(r'^第('+NUMBER+r')章总(?:练习|习)题|^总(?:练习|习)题('+NUMBER+r')',t)
 if m:return 'review:'+number(m[1] or m[2])
 if re.match(r'^[°·*\-]*(?:综合练习|综合习题)',t):return 'review:'+str(chapter or '?')
 m=re.fullmatch(r'(\d+(?:\.\d+)+)\s+'+ENGLISH_EXERCISE,clean(title),re.I)
 if m:return 'e:'+m[1]
 m=re.fullmatch(r'(?:Exercises?|Problems?)\s*(\d+(?:\.\d+)*)',clean(title),re.I)
 if m:return 'e:'+m[1]
 m=re.fullmatch(r'Chapter\s+(\d+)\s+Review',clean(title),re.I)
 return 'review:'+m[1] if m else None

def chapter_id(title):
 smart=clean(title)
 m=re.match(r'^第\s*('+NUMBER+r')\s*章',smart)
 if m:return number(m[1])
 m=re.match(r'^(?:Chapter|Chp\.?|Chap\.?)\s*(\d+)\b',smart,re.I)
 return m[1] if m else None

def page_label(title):
 text=unicodedata.normalize('NFKC',str(title)).strip().strip('-–—')
 return PAGE_LABEL.fullmatch(text) if text and (text.isupper() or text[0] in 'ivx' or any(ch.isdecimal() for ch in text)) else None

def outline_rows(outline,total):
 """Keep semantic headings and retain numeric bookmarks only as calibration evidence."""
 rows=[];numeric=[];seen=set()
 for level,caption,page,*_ in outline:
  if type(page) is not int or not 1<=page<=total:continue
  title=re.sub(r'/\d+$','',clean(caption));label=page_label(title)
  if label:
   if label[1] and int(label[1])>0:numeric.append((int(label[1]),page))
   continue
  if not title or (title,page) in seen:continue
  seen.add((title,page));rows.append({'title':title,'page':page,'level':max(1,int(level)),'source':'PDF书签'})
 return rows,numeric

def directory_rows(index):
 return [row for row in index.get('toc',[]) if not row.get('unresolved') and not page_label(row.get('title',''))]

def directory_missing(index):
 return not any(row.get('title') and not FRONT_LABEL.fullmatch(re.sub(r'\s+','',row['title']) if re.search('[\u3400-\u9fff]',row['title']) else row['title']) for row in directory_rows(index))

def heading_key(title):
 title=clean(title)
 chapter=chapter_id(title)
 if chapter and '习题' not in title:return 'chapter:'+chapter
 section=SECTION_NUMBER.match(title)
 if section:return 'section:'+section[1]
 return None

def answer_heading(title):
 return bool(re.match(r'^(?:部分|附录\s*)?\s*(?:习题.{0,4}(?:答案|提示)|答案.{0,4}习题)',title.strip()) or
             re.fullmatch(r'(?:Solutions|Answers|Answer Key|Selected Answers)',title.strip(),re.I))
def leader_entry(line):
 line=unicodedata.normalize('NFKC',line).strip()
 heading=re.search(r'习题\s*\d',line)
 if heading and not re.search(r'[\u3400-\u9fffA-Za-z]',line[:heading.start()]):line=line[heading.start():]
 match=re.search(r'(?:[.·•…]\s*){3,}',line)
 if not match:return None
 tail=line[match.end():];page=re.search(r'(\d(?:\s*\d){0,3})\s*$',tail)
 if not page:return None
 title=clean(line[:match.start()]).replace('习颖','习题');printed=int(re.sub(r'\s','',page[1]))
 if not title or len(title)>95 or printed<1:return None
 return title,printed
def contents_pages(texts):
 limit=min(80,max(12,len(texts)//4))
 return {i+1 for i,text in enumerate(texts[:limit]) if sum(leader_entry(l) is not None for l in text.splitlines())>=4}
def body_headings(texts,excluded):
 out=collections.defaultdict(list);margin_only=set()
 for p,text in enumerate(texts,1):
  if p in excluded:continue
  lines=[line for line in text.splitlines() if line.strip()]
  for i,line in enumerate(lines):
   if len(line.strip())>72 or leader_entry(line):continue
   if p>len(texts)*.55 and answer_heading(line):return out,margin_only
   key=exercise_key(line)
   if key=='review:?' or (not key and EXERCISE_LABEL.fullmatch(clean(line))):
    key=f'body:{p}:{clean(line)}'
    # A running head is often the first line after a separate page number.
    at_edge=(i==0 or i==len(lines)-1 or (i==1 and page_label(lines[0])) or
             (i==len(lines)-2 and page_label(lines[-1])))
    if at_edge and key not in out:margin_only.add(key)
    elif not at_edge:margin_only.discard(key)
   if key and p not in out[key]:out[key].append(p)
 return out,margin_only

def outline_exercises(rows,total,covered=()):
 """Repeated labels in a PDF outline are scoped to their own lesson or page."""
 out=[];chapter=None;section=''
 for n,row in enumerate(rows):
  title=row['title'];page=row['page']
  if answer_heading(title):break
  key=exercise_key(title,chapter)
  if not key and EXERCISE_LABEL.fullmatch(title):
   key=f'outline:{page}:{title}'
   caption=f'{section} · {title}' if section and section!=title else title
  elif key:caption=title
  else:
   cid=chapter_id(title)
   if cid:chapter=cid;section=''
   elif re.match(r'^(?:第\d+节|§|\d+\.\d+\.?\s+)',title):section=title
   continue
  if (page,title) in covered:continue
  following=next((r for r in rows[n+1:] if r['page']>page),None)
  next_page=following['page'] if following else min(total,page+3)
  shared_page=key.startswith('outline:') and (not following or following['level']>=row['level'])
  end=next_page if shared_page else next_page-1
  out.append({'title':caption,'page':page,'end_page':max(page,end),'key':key,'chapter':chapter,'source':'PDF书签'})
 return out

def bare_chapter_titles(raw,texts):
 """An isolated number or appendix letter denotes a chapter when its children or its opening agree."""
 titles=[clean(title) for page in sorted(raw) for title,_ in raw[page]]
 explicit=set()
 for page in texts:
  lines=[clean(line) for line in page.splitlines()[:6] if line.strip()]
  for position,line in enumerate(lines):
   anchor=re.match(r'^(?:Chapter|Chap\.?)\s+(\d+)\b[ .:–—-]*(.*)$',line,re.I)
   if anchor:
    caption=anchor[2] or (lines[position+1] if position+1<len(lines) else '')
    if caption:explicit.add((anchor[1],caption.casefold()))
 parents={}
 for i,title in enumerate(titles):
  member=BARE_CHAPTER.match(title)
  if not member:continue
  number=member[1]
  # Check only the next numbered heading; children in an unrelated part of a book are insufficient.
  for following in titles[i+1:]:
   section=SECTION_NUMBER.match(following) or ALPHA_SECTION.match(following)
   if section or BARE_CHAPTER.match(following) or chapter_id(following):break
  else:section=None
  if (section and section[1].split('.')[0]==number) or (number,title[member.end():].casefold()) in explicit:
   parents[title]=number
 return parents

def caption_parts(row):
 title=clean(row['title'])
 section=SECTION_NUMBER.match(title) or ALPHA_SECTION.match(title)
 chapter=chapter_id(title)
 bare=BARE_CHAPTER.match(title)
 if section:identifier='section:'+section[1];caption=title[section.end():]
 elif chapter:
  identifier='chapter:'+chapter;caption=re.sub(r'^(?:第\d+章|(?:Chapter|Chap\.?|Chp\.?)\s*\d+)\s*','',title,flags=re.I)
 elif bare and bare[1]==row.get('chapter') and row.get('level')==1:
  identifier='chapter:'+bare[1];caption=title[bare.end():]
 else:identifier=None;caption=title
 caption=caption.translate(str.maketrans({'’':"'",'‘':"'",'“':'"','”':'"','‐':'-','‑':'-'}))
 return identifier,re.sub(r'\s+',' ',caption).strip().casefold()

def reconcile_scanned_captions(resolved,bookmarks,texts):
 """Correct OCR spelling using a corroborated outline and one-to-one entries on the same page."""
 if not resolved or not bookmarks:return
 semantic_pages=collections.defaultdict(list);printed_pages=collections.defaultdict(list)
 for row in bookmarks:semantic_pages[row['page']].append(row)
 for row in resolved:printed_pages[row['page']].append(row)
 def compact(title):return re.sub(r'\s+','',clean(title)).casefold()
 anchors={(r['page'],compact(r['title'])) for r in bookmarks}
 agreements={r['page'] for r in resolved if (r['page'],compact(r['title'])) in anchors}
 if len(agreements)<3:return
 chapter_levels={r['level'] for r in bookmarks if chapter_id(r['title']) and '习题' not in r['title']}
 for page,rows in printed_pages.items():
  native=semantic_pages.get(page,[])
  if len(rows)!=len(native):continue
  pairs=[]
  for row,bookmark in zip(rows,native):
   title=row['title'];expected=bookmark['title']
   if not re.search(r'[\u3400-\u9fff]',expected) or len(texts[row['contents_page']-1].strip())>=25:break
   if title==expected:
    pairs.append((row,bookmark));continue
   left,right=compact(title),compact(expected)
   section=re.match(r'^§(\d+)(?![\d.])',right)
   if section:
    # § is often read as 8, s or $. Interpret it only opposite an actual
    # section mark with a matching numeral and caption in the PDF outline.
    prefix=re.match(r'^[8s$§]?'+section[1]+r'(?![\d.])',left)
    if not prefix:break
    left,right=left[prefix.end():],right[section.end():]
   else:
    a,b=caption_parts(row)[0],caption_parts(bookmark)[0]
    if a!=b:break
   if left!=right:
    # A scan may omit equation glyphs entirely. Only compare the surrounding
    # Chinese when the printed reading has lost all mathematical notation.
    if re.search(r'[∫∞∑√⁄/]',right) and re.fullmatch(r'[\u3400-\u9fff]+',left):
     right=''.join(re.findall(r'[\u3400-\u9fff]',right))
    if min(len(left),len(right))<3 or SequenceMatcher(None,left,right).ratio()<.74:break
   pairs.append((row,bookmark))
  else:
   for row,bookmark in pairs:
    row['title']=bookmark['title']
    row['source']='PDF书签与扫描目录核对'
    if len(chapter_levels)==1:row['level']=max(1,bookmark['level']-next(iter(chapter_levels))+1)

def merge_bookmarks(resolved,bookmarks,texts):
 """Reconcile the two directories against actual heading lines when page numbers disagree."""
 if resolved and all('contents_page' in r for r in resolved):
  reconcile_scanned_captions(resolved,bookmarks,texts)
 by_page=collections.defaultdict(list)
 by_caption=collections.defaultdict(list)
 for row in resolved:
  ident,caption=caption_parts(row)
  by_page[row['page']].append((row,ident,caption));by_caption[caption].append((row,ident))
 bookmark_counts=collections.Counter(caption_parts(row)[1] for row in bookmarks)
 # The order in the printed directory is independent of both its page digits and
 # the PDF link targets. An impossible backward jump can be repaired when a unique
 # matching chapter bookmark falls between the preceding and following entries.
 neighbors={id(row):(resolved[i-1]['page'],resolved[i+1]['page'])
            for i,row in enumerate(resolved) if 0<i<len(resolved)-1}
 structured=any(row['level']>1 for row in bookmarks)
 lines={}
 def headings_on(page):
  if page not in lines:
   lines[page]=set()
   for text in texts[page-1].splitlines():
    text=clean(text)
    if text and len(text)<=120:
     lines[page].add(text)
     section=SECTION_NUMBER.match(text) or ALPHA_SECTION.match(text)
     if section:lines[page].add(text[section.end():].strip())
  return lines[page]
 covered=set()
 for bookmark in bookmarks:
  ident,caption=caption_parts(bookmark)
  page=bookmark['page']
  matches=[row for row,other_id,other_caption in by_page[page] if row['page']==page and
           (clean(row['title'])==clean(bookmark['title']) or
            (caption and caption==other_caption and (not ident or not other_id or ident==other_id)))]
  if len(matches)>1:
   # A chapter and its first subsection can share both caption and opening page.
   exact=[row for row in matches if clean(row['title'])==clean(bookmark['title'])]
   matches=exact or [row for row in matches if caption_parts(row)[0]==ident] or matches
  if not matches and caption:
   candidates=[r for r,i in by_caption.get(caption,()) if not ident or not i or i==ident]
   nearby=[r for r in candidates if abs(r['page']-page)==1]
   if len(nearby)==1 and not any(v.casefold()==caption for v in headings_on(page)):
    if any(v.casefold()==caption for v in headings_on(nearby[0]['page'])):matches=nearby
   if not matches and len(candidates)==1 and bookmark_counts[caption]==1:
    row=candidates[0];title=clean(bookmark['title'])
    # A printed directory sometimes points to a later running header. Require
    # the bookmark's actual, case-preserving heading and no such title at the listed page.
    bounds=neighbors.get(id(row))
    ordered=bool(ident and ident.startswith('chapter:') and caption_parts(row)[0]==ident and bounds and
                 not bounds[0]<=row['page']<=bounds[1] and bounds[0]<=page<=bounds[1])
    if ordered or (title in headings_on(page) and title not in headings_on(row['page'])):
     row.update(page=page,source='PDF书签与印刷目录顺序核对' if ordered else 'PDF书签与正文标题核对')
     row.pop('printed_page',None);matches=[row]
  if not matches:
   resolved.append(bookmark)
  else:
   for row in matches:
    if structured and bookmark['level']==1 and not row.get('key') and caption_parts(row)[0] is None:row['level']=1
   if any(row.get('key') for row in matches):covered.add((page,bookmark['title']))
 # If both directories name exactly the same entries on a page, restore the
 # publisher's order, including a middle heading that OCR may have omitted.
 chapter_levels={r['level'] for r in bookmarks if chapter_id(r['title']) and '习题' not in r['title']}
 if len(chapter_levels)==1 and structured:
  native_pages=collections.defaultdict(list);slots=collections.defaultdict(list)
  for row in bookmarks:native_pages[row['page']].append(row)
  for position,row in enumerate(resolved):slots[row['page']].append(position)
  base=next(iter(chapter_levels))
  for page,positions in slots.items():
   native=native_pages[page]
   if len(native)<2 or len(native)!=len(positions):continue
   titles={re.sub(r'\s+','',clean(resolved[pos]['title'])):resolved[pos] for pos in positions}
   order=[re.sub(r'\s+','',clean(r['title'])) for r in native]
   if len(titles)!=len(native) or set(titles)!=set(order):continue
   for pos,title,source in zip(positions,order,native):
    row=titles[title];row['level']=max(1,source['level']-base+1);resolved[pos]=row
 return covered

def finish(index,total):
 """Add deterministic IDs and ranges without replacing verified chapter metadata."""
 toc=index.get('toc',[]);raw=index.get('exercises',[]);chapter=None;rows=[];seen=set()
 answer_entries=[r['page'] for r in toc+raw if answer_heading(r['title'])]
 answer_start=index.get('answer_start') or (min(answer_entries) if answer_entries else None)
 manual='manual_exercises' in index and raw==index['manual_exercises']
 last_exercise=answer_start-1 if answer_start and not manual else total
 for entry in sorted(raw,key=lambda e:e['page']):
  p=entry['page']
  if not isinstance(p,int) or not 1<=p<=last_exercise:continue
  previous=[r for r in toc if r['page']<=p and chapter_id(r['title']) and '习题' not in r['title']]
  if previous:chapter=chapter_id(previous[-1]['title'])
  key=entry.get('key') or exercise_key(entry['title'],chapter)
  if not key or key in seen:continue
  seen.add(key);row=dict(entry);row['key']=key;row['chapter']=entry.get('chapter') or (key.split(':')[1].split('.')[0] if key.startswith(('e:','chapter:')) else chapter)
  next_pages=[r['page'] for r in toc+raw if r['page']>p]
  end=min(next_pages)-1 if next_pages else total
  row['end_page']=max(p,min(last_exercise,int(entry.get('end_page',end))))
  row['id']=entry.get('id') or 'exercise:'+hashlib.sha256((key+':'+str(p)).encode()).hexdigest()[:16]
  rows.append(row)
 index['exercises']=rows
 if answer_start:
  index['answer_start']=answer_start;sections=[];seen=set();chapter=None
  for p in range(answer_start,total+1):
   for line in index.get('texts',['']*total)[p-1].splitlines():
    if len(line.strip())>80:continue
    key=exercise_key(line,chapter,True)
    if not key or key in seen:continue
    if key.startswith(('e:','chapter:')):chapter=key.split(':')[1].split('.')[0]
    seen.add(key);sections.append({'key':key,'page':p,'title':clean(line)})
  for n,row in enumerate(sections):row['end_page']=sections[n+1]['page'] if n+1<len(sections) else min(total,row['page']+3)
  index['answer_sections']=sections
 return index

def build(texts,outline=(),previous=None,*,scanned_contents=None,page_labels=()):
 total=len(texts);excluded=contents_pages(texts);entries=[];chapter=None
 bookmarks,numeric=outline_rows(outline,total)
 raw={p:[entry for line in texts[p-1].splitlines() if (entry:=leader_entry(line))] for p in excluded}
 for p,items in (scanned_contents or {}).items():
  if len(items)>=len(raw.get(p,())):raw[p]=items
 excluded=set(raw)
 bare_parents=bare_chapter_titles(raw,texts) if raw else {}
 for p,items in sorted(raw.items()):
  for title,printed in items:
   cid=chapter_id(title) or bare_parents.get(clean(title))
   if cid and '习题' not in title:chapter=cid
   key=exercise_key(title,chapter)
   if not key and EXERCISE_LABEL.fullmatch(title) and chapter:
    key=f'printed:{printed}:{clean(title).casefold()}' if title.isascii() else 'chapter:'+chapter
   section=SECTION_NUMBER.match(title) or ALPHA_SECTION.match(title)
   if section:level=min(5,1+section[1].count('.'))
   elif key:level=3 if key.startswith('e:') and '.' in key else 2
   elif cid:level=1
   elif re.match(r'^第\d+节',title):level=2
   else:level=1 if re.match(r'绪论|附录$|.*习题答案|参考文献|数字资源',title) else 2
   entries.append({'title':title,'printed_page':printed,'level':level,'chapter':chapter,'key':key,'contents_page':p})
 # A bare 习题 can occur at the end of every section. Keep the chapter-wide ID
 # for books with one set and scope repeated groups to their printed locations.
 bare_exercises=collections.defaultdict(set)
 for entry in entries:
  if entry['key'] and entry['key'].startswith('chapter:') and EXERCISE_LABEL.fullmatch(entry['title']):
   bare_exercises[entry['key']].add((entry['printed_page'],entry['title']))
 for entry in entries:
  if len(bare_exercises.get(entry['key'],()))>1 and EXERCISE_LABEL.fullmatch(entry['title']):
   entry['key']=f"printed:{entry['printed_page']}:{entry['title']}"
 headings,margin_only=body_headings(texts,excluded);votes=collections.defaultdict(set)
 anchored=collections.defaultdict(set)
 directory_end=max(excluded or {0})
 first_printed=min((r['printed_page'] for r in entries),default=None)
 for printed,p in set(numeric):
  if p>directory_end and (first_printed is None or directory_end<first_printed+p-printed<=total):
   anchored[p-printed].add(printed)
 for shift,labels in anchored.items():
  if len(labels)>=3:votes[shift].update(('label',label) for label in labels)
 for printed,p in set(page_labels):
  if p>directory_end:votes[p-printed].add(('label',printed))
 semantic=collections.defaultdict(set)
 for row in bookmarks:
  if key:=heading_key(row['title']):semantic[key].add(row['page'])
 body_chapters={}
 for p in range(directory_end+1,total+1):
  for line in texts[p-1].splitlines()[:7]:
   if not line.strip() or len(line.strip())>72 or leader_entry(line):continue
   cid=chapter_id(line)
   if cid and '习题' not in line:body_chapters.setdefault('chapter:'+cid,p)
 for key,p in body_chapters.items():semantic[key].add(p)
 for entry in entries:
  stem=heading_key(entry['title'])
  for p in semantic.get(stem,()):
   if p>directory_end:votes[p-entry['printed_page']].add(('heading',stem))
  if entry['key'] and not entry['key'].endswith('?'):
   for p in headings.get(entry['key'],[]):
    if p>directory_end:votes[p-entry['printed_page']].add(('exercise',entry['key']))
 ranked=sorted(((len(evidence),shift) for shift,evidence in votes.items()),reverse=True)
 support,offset=ranked[0] if ranked and (len(ranked)==1 or ranked[0][0]>ranked[1][0]) else (0,None)
 resolved=[];exercises=[]
 if entries and offset is not None and support>=2:
  seen=set()
  for entry in entries:
   p=entry['printed_page']+offset
   if not directory_end<p<=total:continue
   row={**entry,'page':p,'source':'目录印刷页码校准','confidence':.92}
   row.pop('key',None) if not entry['key'] else None
   signature=(row['title'],p)
   if signature in seen:continue
   seen.add(signature);resolved.append(row)
   if entry['key']:exercises.append(row)
 if bookmarks:
  covered=merge_bookmarks(resolved,bookmarks,texts)
  exercises.extend(outline_exercises(bookmarks,total,covered))
 # Only inspect real body headings; never map contents-list rows to their own page.
 if directory_missing({'toc':resolved}):
  seen=set()
  for p,text in enumerate(texts,1):
   if p in excluded:continue
   for line in text.splitlines():
    title=clean(line)
    if len(title)>80 or leader_entry(line):continue
    cid=chapter_id(title)
    if cid and cid not in seen and '习题' not in title and re.search(r'[\u3400-\u9fffA-Za-z]',re.sub(r'^(?:第\d+章|Chapter\s+\d+)','',title,flags=re.I)):
     resolved.append({'title':title,'page':p,'level':1,'source':'正文标题'});seen.add(cid)
 resolved.sort(key=lambda row:row['page'])
 identified={r.get('key') for r in exercises}
 exercises_by_page=collections.defaultdict(set)
 directory_captions=set()
 for row in exercises:
  exercises_by_page[row['page']].add(row['key'])
  directory_captions.add((row['page'],clean(row['title']).rsplit(' · ',1)[-1].casefold()))
 section_starts=sorted({row['page'] for row in resolved})
 last_caption_page={}
 answer_start=next((r['page'] for r in resolved if answer_heading(r['title'])),None)
 for key,pages in headings.items():
  if key in identified:continue
  p=pages[0]
  if answer_start and p>=answer_start:continue
  if key.startswith('body:'):
   title=key.split(':',2)[2].casefold()
   scope=bisect_right(section_starts,p)
   prior=last_caption_page.get((scope,title));last_caption_page[scope,title]=p
   if exercises_by_page[p]:continue
   if key in margin_only:
    start=section_starts[scope-1] if scope else None
    if offset is not None and p>offset:
     folio=str(p-offset)
     if title.endswith(folio) and (start,title[:-len(folio)].rstrip()) in directory_captions:continue
    # Same marginal caption on consecutive recto/verso pages is a running head.
    # A new directory section or a heading inside the body starts a fresh group.
    if (prior is not None and p-prior<=2) or (start,title) in directory_captions:
     continue
  caption='习题 '+key.split(':')[1] if key.startswith('e:') else key.split(':',2)[-1]
  exercises.append({'title':caption,'key':key,'page':p,'source':'正文习题标题'})
  exercises_by_page[p].add(key)
 if directory_missing({'toc':resolved}) and previous and not directory_missing(previous) and all(r.get('source') for r in directory_rows(previous)):
  resolved=directory_rows(previous)
 index={'toc':resolved,'exercises':exercises,'texts':texts,'scanned':sum(len(t.strip())<25 for t in texts),'contents_pages':sorted(excluded),'printed_offset':offset if support>=2 else None,'offset_support':support,'index_version':INDEX_VERSION,'method':'区分目录页、正文和书签页码，交叉校准印刷页码'}
 if scanned_contents:index['scanned_contents']=scanned_contents
 return finish(index,total)
