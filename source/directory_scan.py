"""Recover reading order and printed page numbers from directory pages."""
from collections import Counter
from statistics import median
import re
import unicodedata

from book_index import CONTENTS_LABEL, chapter_id, clean, heading_key, leader_entry, outline_rows


_PAGE_END = re.compile(r'^[.·•…\s]*(\d{1,4})$')
_ENTRY = re.compile(r'^[*“”‘’§\s]*(?:第\s*[零〇一二三四五六七八九十百\d]+\s*[章节篇部分]|'
                    r'\d+\s*\.\s*\d+|chapter\s+\d+|习题|练习题|课外参考读物|参考文献|附录|索引|'
                    r'appendix|bibliography|exercises?|review)', re.I)


def position_text(boxes):
    """Join OCR/text-layer fragments sharing a baseline, keeping the page-number gutter separate."""
    rows = []
    for x0, y0, x1, y1, text in sorted(boxes, key=lambda box: (box[1]+box[3])/2):
        center, height = (y0+y1)/2, y1-y0
        box = (x0, y0, x1, y1, unicodedata.normalize('NFKC', text).strip())
        if rows and abs(center-rows[-1][0]) <= max(.0028, min(height, rows[-1][1])*.43):
            rows[-1][2].append(box)
        else:
            rows.append((center, height, [box]))
    return [(center, height, sorted(chunks)) for center, height, chunks in rows]


def assembled_column(boxes, recover_digits=None, recover_titles=None):
    rows = position_text(boxes)
    right_edges = [chunks[-1][2] for _, _, chunks in rows if chunks[-1][2] > .72 and
                   (_PAGE_END.fullmatch(chunks[-1][4]) or leader_entry(' '.join(part[4] for part in chunks)))]
    gutter = median(right_edges) if len(right_edges)>=3 else None
    readings = []
    pending = []

    for center, height, chunks in rows:
        number = None
        parts = [part[4] for part in chunks]
        line = ' '.join(parts)
        exact = leader_entry(line)
        if exact:
            title, number = exact
        elif len(parts)>1 and (match := _PAGE_END.fullmatch(parts[-1])) and chunks[-1][0]>.62:
            title, number = ' '.join(parts[:-1]), int(match[1])
        else:
            title = line
            if len(parts)>1 and gutter and chunks[-1][2]>=gutter-.03 and re.fullmatch(r'[0-9OolISXZ/|]{1,3}',parts[-1]):
                title=' '.join(parts[:-1])
        if gutter and recover_digits and (number is None or not exact):
            pending.append((len(readings),center,height,gutter))
        readings.append((title, number, center, chunks[0][0]))

    if pending:
        numbers = recover_digits([(center, height, gutter) for _,center,height,gutter in pending])
        for (idx, _, _, _), number in zip(pending,numbers):
            title, original, center, x = readings[idx]
            if number is None:continue
            if original is None and not _ENTRY.match(title) and any(symbol in title for symbol in '∂∫'):
                continue
            title = re.sub(r'[ .·•…。,，:：\-]+'+str(number)+r'\s*$', '', title)
            readings[idx] = (title, number, center, x)

    if recover_titles:
        headed = [(i, title, center, rows[i][1]) for i,(title, number, center, _) in enumerate(readings)
                  if number is not None and heading_key(title)]
        recovered = recover_titles([(title,center,height) for _,title,center,height in headed])
        for (i, _, _, _), title in zip(headed,recovered):
            _, number, center, x = readings[i]
            readings[i] = (title,number,center,x)

    result = []
    fragments = []
    for title, number, center, x in readings:
        title = clean(title).strip(' .·•…')
        start = bool(_ENTRY.match(title))
        if not re.search(r'[\u3400-\u9fffA-Za-z]',title):
            if number is None and heading_key(title+' A') and not page_number(title):
                fragments = [(title,center,x)]
            continue
        if fragments and (start or center-fragments[-1][1]>.039 or x+.10<fragments[-1][2]):
            fragments.clear()
        if number is None:
            if start or fragments:
                fragments.append((title,center,x))
            else:
                fragments.clear()
            continue
        if fragments:
            title = clean(' '.join([*(value for value,_,_ in fragments),title]))
            fragments.clear()
        title = re.sub(r'[·•…。\s]+(?:0{1,}|[·•…。]+)\s*$', '', title)
        title = re.sub(r'([\u3400-\u9fff])[·•…。 ]+'+str(number)+r'$', r'\1', title).strip()
        if 0<number and len(title)<=95:
            result.append((title,number))
    return result


def page_number(title):
    return bool(_PAGE_END.fullmatch(title))


def evaluate(entries):
    """Require several rows, diverse page numbers, and predominantly ascending order."""
    pages = [page for _,page in entries]
    ascending = sum(a<=b for a,b in zip(pages,pages[1:]))
    if len(pages)<4 or len(set(pages))<3 or ascending < (len(pages)-1)*.75:
        return 0
    return len(pages) + sum(bool(heading_key(title)) for title,_ in entries)


def possible_splits(boxes):
    """Find a vertical gap between two columns without presuming the center is the gutter."""
    lines = [box for box in boxes if .12<(box[1]+box[3])/2<.95 and box[2]-box[0]>.015]
    if len(lines)<12:return None
    choice = None
    for point in (.43,.46,.49,.50,.51,.54,.57):
        left = sum(box[2]<=point for box in lines)
        right = sum(box[0]>=point for box in lines)
        if min(left,right)<6:continue
        score = ((len(lines)-left-right), abs(point-.50))
        if choice is None or score<choice[0]:choice=(score,point)
    return choice[1] if choice and choice[0][0] <= len(lines)*.15 else None


def best_columns(boxes):
    entries = assembled_column(boxes)
    split = possible_splits(boxes)
    if split:
        left = [(a/split,y,b/split,w,t) for a,y,b,w,t in boxes if (a+b)/2<split]
        right = [((a-split)/(1-split),y,(b-split)/(1-split),w,t) for a,y,b,w,t in boxes if (a+b)/2>=split]
        halves = assembled_column(left)+assembled_column(right)
        if evaluate(halves)>evaluate(entries):return halves
    return entries


def title_crops(image, rows, reader):
    """Read numbered headings up to the dotted leader, independently of OCR's word boundaries."""
    import cv2
    import numpy as np
    from difflib import SequenceMatcher

    titles = [title for title, _, _ in rows]
    crops = []
    indices = []
    h, w = image.shape[:2]
    for i, (title, center, height) in enumerate(rows):
        half = max(.005, min(.012, height*.76))
        line = image[max(0, round((center-half)*h)):min(h, round((center+half)*h))]
        if not line.size:
            continue
        gray = cv2.cvtColor(line, cv2.COLOR_RGB2GRAY)
        _, mono = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        _, _, stats, _ = cv2.connectedComponentsWithStats(255-mono)
        # Successive dots near the same baseline distinguish leaders from title punctuation.
        dots = sorted((x+sw/2, y+sh/2) for x,y,sw,sh,area in stats[1:]
                      if 1<area and max(sw,sh)<=gray.shape[0]*.26 and x>w*.22)
        run = []
        leader = None
        for x,y in dots:
            if run and (not 2<=x-run[-1][0]<=gray.shape[0]*.75 or abs(y-run[-1][1])>max(2,gray.shape[0]*.10)):
                run = []
            run.append((x,y))
            if len(run)>=5:
                leader = round(run[0][0])
                break
        if leader is None:
            continue
        ink = np.where((mono[:,:leader-2]==0).sum(axis=0)>1)[0]
        if len(ink)<5:
            continue
        left=max(0,ink[0]-3);right=min(leader,ink[-1]+4)
        if right-left<14:
            continue
        crops.extend(cv2.cvtColor(layer[:,left:right],cv2.COLOR_GRAY2RGB) for layer in (gray,mono))
        indices.append(i)
    if not crops:
        return titles
    values,_ = reader.text_rec(crops)
    for n,i in enumerate(indices):
        original = clean(titles[i])
        original_key = heading_key(original)
        compact = re.sub(r'\s+', '',original)
        candidates = []
        for text,score in values[n*2:n*2+2]:
            text = clean(text).rstrip(' .·•…')
            simplified = re.sub(r'\s+', '',text)
            if (heading_key(text)==original_key and score>=.82 and len(simplified)>=len(compact)-2
                    and SequenceMatcher(None,compact,simplified).ratio()>=.70):
                candidates.append((text,simplified,score))
        if candidates:
            if len(candidates)==2 and candidates[0][1]==candidates[1][1]:
                titles[i] = candidates[0][0]
                continue
            # Faint characters can disappear with high confidence in the grayscale pass.
            # Prefer an independently read expansion that retains the original characters.
            original_chars=''.join(c for c in compact if c.isalnum())
            credible=[]
            for text,key,score in candidates:
                chars=''.join(c for c in key if c.isalnum())
                it=iter(chars)
                if score>=.94 and all(c in it for c in original_chars):
                    credible.append((len(chars),score,text))
            if credible:titles[i]=max(credible)[2]
    return titles


def ocr_page(page, *, columns=False):
    import cv2
    import numpy as np
    from local_ocr import engine

    def render(left,right):
        from pymupdf import Matrix, Rect
        bounds = page.rect
        scale = 1840 / max(1, bounds.height)
        rect = Rect(bounds.x0+bounds.width*left,bounds.y0,bounds.x0+bounds.width*right,bounds.y1)
        bitmap = page.get_pixmap(matrix=Matrix(scale,scale),clip=rect,alpha=False)
        rgb = np.frombuffer(bitmap.samples,dtype=np.uint8).reshape(bitmap.height,bitmap.width,3)
        return rgb

    reader = engine()

    def recognize(image, strong=False):
        rgb=image
        if strong:
            gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
            gray=cv2.normalize(gray,None,0,255,cv2.NORM_MINMAX)
            gray=cv2.convertScaleAbs(gray,alpha=1.48,beta=-110)
            rgb=cv2.cvtColor(gray,cv2.COLOR_GRAY2RGB)
        results,_=reader(rgb,use_cls=False,box_thresh=.37 if strong else .48,text_score=.25)
        h,w=rgb.shape[:2]
        return [(min(x for x,y in points)/w,min(y for x,y in points)/h,
                 max(x for x,y in points)/w,max(y for x,y in points)/h,text)
                for points,text,confidence in results or [] if confidence>=.27]

    def digit_cells(image, requests):
        h,w=image.shape[:2];crops=[]
        for center,height,gutter in requests:
            dy=max(.006,min(height*.64,.011))
            sample=image[max(0,round(h*(center-dy))):round(h*(center+dy)),
                         max(0,round(w*(gutter-.073))):min(w,round(w*(gutter+.018)))]
            gray=cv2.cvtColor(sample,cv2.COLOR_RGB2GRAY)
            background=np.percentile(gray,85)
            ink=np.uint8(gray<background-max(14,(background-float(gray.min()))*.37))
            _,_,stats,_=cv2.connectedComponentsWithStats(ink)
            # Leaders are small dots. Restrict recognition to components on the digit baseline.
            cells=[(x,y,sw,sh) for x,y,sw,sh,area in stats[1:] if sh>=gray.shape[0]*.25 and sw>=2 and area>=4
                   and .20<=(y+sh/2)/gray.shape[0]<=.81]
            if cells:
                x,y,sw,sh=max(cells,key=lambda cell:cell[0]+cell[2]);right=x+sw
                cells=[box for box in cells if right-box[0]<sh*3.4 and abs(box[1]+box[3]/2-y-sh/2)<sh*.4]
                left=min(box[0] for box in cells);top=min(box[1] for box in cells)
                bottom=max(by+bh for _,by,_,bh in cells)
                gray=gray[top:bottom,left:right]
            low,high=np.percentile(gray,(8,90))
            if high-low>10:gray=np.clip((gray.astype(float)-low)*255/(high-low),0,255).astype(np.uint8)
            gray=cv2.copyMakeBorder(gray,4,4,5,5,cv2.BORDER_CONSTANT,value=255)
            crops.append(cv2.cvtColor(gray,cv2.COLOR_GRAY2RGB))
        results,_=reader.text_rec(crops)
        return [int(match[1]) if (match:=_PAGE_END.fullmatch(text.strip())) and score>=.66 else None
                for text,score in results]

    image = render(0,1)
    boxes = recognize(image)
    entries = best_columns(boxes)
    if columns or evaluate(entries):
        split=possible_splits(boxes)
        combined=[]
        middle=split or .5
        for left,right in ((0,middle),(middle,1)):
            crop=render(left,right)
            candidate=assembled_column(recognize(crop,True),lambda requests:digit_cells(crop,requests),
                                       lambda rows:title_crops(crop,rows,reader))
            combined.extend(candidate)
        if split and evaluate(combined)>evaluate(entries)*1.12:
            entries=combined
        else:
            one=assembled_column(recognize(image,True),lambda requests:digit_cells(image,requests),
                                 lambda rows:title_crops(image,rows,reader))
            entries=max((entries,combined,one),key=evaluate)
    return entries


def inspect_document(document, texts, outline, progress, cancel, saved=None,*,on_contents=None):
    """Prefer the text layer and semantic bookmarks, with bounded local OCR for scan directories."""
    total=len(texts)
    bookmarks,numbers=outline_rows(outline,total)
    pointers=[row['page'] for row in bookmarks if CONTENTS_LABEL.fullmatch(clean(row['title']).replace('目 录','目录'))]
    pointers.extend(p for p,text in enumerate(texts[:32],1) if any(CONTENTS_LABEL.fullmatch(clean(line).replace('目 录','目录')) for line in text.splitlines()[:12]))
    # Numbering from the cover is a PDF counter, not a body-start boundary.
    body_start=min((page for number,page in numbers if number==1 and page>max([1,*pointers])),default=total+1)
    if saved and any(evaluate(entries) for entries in saved.values()):
        return {int(page):entries for page,entries in saved.items()}
    candidates=range(min(pointers),min(body_start,total+1)) if pointers else ()
    structured = [row for row in bookmarks if heading_key(row['title'])]
    scan_front=sum(len(text.strip())<25 for text in texts[:min(20,total)])>=min(3,total)
    if not pointers:
        # A few chapter bookmarks do not preclude an unmarked printed directory with sections.
        if structured:
            first_heading=min(row['page'] for row in structured)
            body_start=min(body_start,first_heading) if first_heading>1 else body_start
        candidates=range(1,min(total+1,body_start))
    result={}
    last_signal=0
    for page in candidates:
        if page in pointers:last_signal=page
        # Stop probing ordinary body pages but allow a long, consecutive printed directory.
        if pointers and page-last_signal>2:
            if page<max(pointers):continue
            break
        if not pointers and page>min(72,max(24,total//4)) and not result:
            break
        if cancel and cancel.is_set():raise InterruptedError('已停止识别目录。')
        body=document[page-1]
        width,height=body.rect.width,body.rect.height
        words=body.get_text('words')
        entries=best_columns([(x/width,y/height,right/width,bottom/height,word) for x,y,right,bottom,word,*_ in words])
        if not evaluate(entries) and (pointers or scan_front) and len(texts[page-1].strip())<100:
            progress(f'核对印刷目录 · PDF 第 {page} 页')
            entries=ocr_page(body,columns=bool(pointers))
        recognized = sum(bool(_ENTRY.match(title)) for title,_ in entries)
        follows = bool(result) and page==max(result)+1
        sparse = (0<len(entries)<=3 and recognized==len(entries) and
                  all(a[1]<=b[1] for a,b in zip(entries,entries[1:])) and
                  ((follows and entries[0][1]>=result[page-1][-1][1]) or
                   (page in pointers and len(entries)>=2 and len({entry[1] for entry in entries})>=2)))
        if (evaluate(entries) and (pointers or result or recognized>=3)) or sparse:
            result[page]=entries
            last_signal=page
            if on_contents is not None:on_contents(result)
        elif result and page>max(result)+1 and (not pointers or page>=max(pointers)):
            break
    return result


def _opening_title(page, expected):
    """Read the main heading, excluding the running header and body paragraphs."""
    from difflib import SequenceMatcher
    from pymupdf import Matrix, Rect

    bounds=page.rect
    region=Rect(bounds.x0,bounds.y0+bounds.height*.062,bounds.x1,bounds.y0+bounds.height*.49)
    words=page.get_text('words',clip=region)
    boxes=[(x/bounds.width,y/bounds.height,r/bounds.width,b/bounds.height,word)
           for x,y,r,b,word,*_ in words]
    if not boxes:
        import numpy as np
        from local_ocr import engine
        scale=1500/max(1,bounds.height)
        pix=page.get_pixmap(matrix=Matrix(scale,scale),clip=region,alpha=False)
        image=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
        result,_=engine()(image,use_cls=False,box_thresh=.40,text_score=.40)
        boxes=[(min(x for x,y in polygon)/pix.width,min(y for x,y in polygon)/pix.height,
                max(x for x,y in polygon)/pix.width,max(y for x,y in polygon)/pix.height,text)
               for polygon,text,score in result or [] if score>=.8]
    lines=[clean(' '.join(chunk[4] for chunk in chunks)) for _,_,chunks in position_text(boxes)]
    cid=chapter_id(expected)
    plain=lambda title:re.sub(r'\s+','',title).casefold()
    marker=re.compile(r'^(?:第\s*\d+\s*章|(?:chapter|chap\.?|chp\.?)\s*\d+)',re.I)
    expected_tail=plain(marker.sub('',clean(expected),count=1))
    best=None
    for i,line in enumerate(lines[:9]):
        if chapter_id(line)!=cid:continue
        marker_match=marker.match(line)
        if not marker_match:continue
        tail=line[marker_match.end():].strip()
        if not tail and i+1<len(lines) and not heading_key(lines[i+1]):tail=lines[i+1]
        if not tail or len(tail)>70:continue
        likeness=SequenceMatcher(None,expected_tail,plain(tail)).ratio()
        if likeness>=.67 and (best is None or likeness>best[0]):
            # Adjacent Chinese characters may be detected as separate words on display headings.
            tail=re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])','',tail)
            best=(likeness,marker_match[0]+' '+tail)
    return best[1] if best else None


def verify_chapter_openings(document, scanned, offset, progress, cancel):
    """Cross-check OCR chapter names and anomalous page numbers against independent body headings."""
    positions=[(p,i,title,printed) for p,entries in sorted(scanned.items()) for i,(title,printed) in enumerate(entries)]
    end=max(scanned)
    changed=False
    for k,(p,i,title,printed) in enumerate(positions):
        cid=chapter_id(title)
        if not cid or '习题' in title:continue
        if cancel and cancel.is_set():raise InterruptedError('已停止核对目录。')
        guesses=[printed]
        if k and k+1<len(positions):
            next_title,next_number=positions[k+1][2:]
            match=re.match(r'^(\d+)\.[01](?![.\d])',clean(next_title))
            if match and match[1]==cid and not positions[k-1][3]<=printed<=next_number:
                guesses.insert(0,next_number)
        for candidate in dict.fromkeys(guesses):
            target=candidate+offset
            if not end<target<=len(document):continue
            progress(f'核对第 {cid} 章原页 · PDF 第 {target} 页')
            confirmed=_opening_title(document[target-1],title)
            if confirmed:
                if (confirmed,candidate)!=(title,printed):
                    scanned[p][i]=(confirmed,candidate)
                    changed=True
                break
    return changed


def verify_conflicting_targets(document, scanned, outline, offset, progress, cancel):
    """Read the two actual openings when a unique main heading has contradictory links."""
    from collections import defaultdict
    from pymupdf import Matrix, Rect
    from book_index import caption_parts
    def canonical(title):return re.sub(r'\s+','',clean(title)).casefold()
    printed=defaultdict(list)
    for page,items in scanned.items():
        for i,(title,folio) in enumerate(items):
            if chapter_id(title) or re.match(r'^(?:索引|附录|参考文献|术语表|部分习题答案|index|appendix|glossary|bibliography|solutions)\b',title,re.I):
                printed[canonical(title)].append((page,i,folio))
    links=defaultdict(list)
    for i,(_,title,page,*_) in enumerate(outline):
        name=canonical(title)
        if name in printed:links[name].append((i,page))
    cache={}
    def actual_headings(page):
        if cancel and cancel.is_set():raise InterruptedError('已停止核对目录。')
        if page in cache:return cache[page]
        progress(f'核对目录跳转 · PDF 第 {page} 页')
        pdf_page=document[page-1];r=pdf_page.rect
        area=Rect(r.x0,r.y0,r.x1,r.y0+r.height*.5)
        headings=pdf_page.get_text('text',clip=area,sort=True).splitlines()
        if not any(line.strip() for line in headings):
            import numpy as np
            from local_ocr import engine
            scale=1450/max(1,r.height)
            pix=pdf_page.get_pixmap(matrix=Matrix(scale,scale),clip=area,alpha=False)
            image=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
            result,_=engine()(image,use_cls=False,box_thresh=.40,text_score=.55)
            headings=[line for _,line,confidence in result or [] if confidence>.80]
        first=[canonical(line) for line in headings[:20] if line.strip()]
        cache[page]=set(first)|{a+b for a,b in zip(first,first[1:])}
        return cache[page]
    changed=False
    native_chapters=defaultdict(list)
    for _,title,page,*_ in outline:
        if chapter_id(title):native_chapters[page].append(title)
    previous_chapter=None
    for sheet,items in sorted(scanned.items()):
        for j,(title,folio) in enumerate(items):
            cid=chapter_id(title)
            if not cid or not cid.isdigit():continue
            listed=folio+offset
            if previous_chapter is not None and int(cid)!=previous_chapter+1 and len(native_chapters[listed])==1:
                expected=native_chapters[listed][0]
                sibling=chapter_id(expected)
                left=canonical(caption_parts({'title':title})[1]);right=canonical(caption_parts({'title':expected})[1])
                if (sibling==str(previous_chapter+1) and left and left==right and
                    len(set(cache)|{listed})<=12 and 1<=listed<=len(document) and canonical(expected) in actual_headings(listed)):
                    items[j]=(clean(expected),folio)
                    cid=sibling;changed=True
            previous_chapter=int(cid)
    for name,pointers in links.items():
        if len(pointers)!=1 or len(printed[name])!=1:continue
        i,bookmark=pointers[0];sheet,j,folio=printed[name][0];listed=folio+offset
        if bookmark==listed or min(bookmark,listed)<=max(scanned) or max(bookmark,listed)>len(document):continue
        # Bound additional reads on severely malformed outlines.
        if len(set(cache)|{bookmark,listed})>12:continue
        in_bookmark=name in actual_headings(bookmark)
        in_list=name in actual_headings(listed)
        if in_list==in_bookmark:continue
        if in_list:
            link=list(outline[i]);link[2]=listed;outline[i]=link
        else:scanned[sheet][j]=(scanned[sheet][j][0],bookmark-offset)
        changed=True
    return changed


def printed_labels(document, scanned, outline, progress, cancel):
    """Calibrate contents against numeric bookmarks, page labels, folios or chapter starts."""
    if not scanned:return []
    end=max(scanned)
    first_printed=min((p for entries in scanned.values() for _,p in entries if p>0), default=None)
    if first_printed is None:return []
    declared=[]
    if document.get_page_labels():
        for n,page in enumerate(document,1):
            caption=page.get_label()
            if caption and caption.isdecimal() and int(caption)>0:declared.append((int(caption),n))
    bookmarks,numeric=outline_rows(outline,len(document))
    counts=Counter(page-printed for printed,page in set(numeric) if page>end)
    if any(count>=3 and end<first_printed+shift<=len(document) for shift,count in counts.items()):return []
    # Some scanners label the cover "1" and count every sheet. Those labels would
    # send the first contents entry right back to the cover or the contents page.
    declared=[(p,n) for p,n in declared if n>end and end<first_printed+n-p<=len(document)]
    if declared:return declared
    printed_by_key={heading_key(title):p for entries in scanned.values() for title,p in entries if heading_key(title)}
    matched=Counter(row['page']-printed_by_key[key] for row in bookmarks
                    if (key:=heading_key(row['title'])) in printed_by_key and row['page']>end)
    if any(count>=2 and end<first_printed+shift<=len(document) for shift,count in matched.items()):return []
    from printed_folios import visible_labels
    folios=visible_labels(document,end,first_printed,progress,cancel)
    if folios:return folios
    chapters=[(chapter_id(title),printed) for page,entries in sorted(scanned.items()) for title,printed in entries if chapter_id(title)]
    if len(chapters)<2:return []
    first,first_printed=chapters[0]
    from pymupdf import Matrix,Rect
    import numpy as np
    from local_ocr import engine

    def body_chapter(number):
        if cancel and cancel.is_set():raise InterruptedError('已停止核对目录页码。')
        progress(f'核对章节页码 · PDF 第 {number} 页')
        page=document[number-1];r=page.rect
        box=Rect(r.x0,r.y0,r.x1,r.y0+r.height*.33)
        bitmap=page.get_pixmap(matrix=Matrix(2,2),clip=box,alpha=False)
        samples=np.frombuffer(bitmap.samples,dtype=np.uint8).reshape(bitmap.height,bitmap.width,3)
        results,_=engine()(samples,use_cls=False,box_thresh=.45,text_score=.28)
        lines=[''.join(value[1].split()) for value in (results or [])[:17]]
        return next((cid for line in lines if (cid:=chapter_id(line))),None)

    for page in range(end+1,min(len(document)+1,end+11)):
        if body_chapter(page)!=first:continue
        shift=page-first_printed
        matching=[(first_printed,page)]
        for number,printed in chapters[1:4]:
            target=printed+shift
            if end<target<=len(document) and body_chapter(target)==number:matching.append((printed,target))
        if len(matching)>=2:return matching
    return []
