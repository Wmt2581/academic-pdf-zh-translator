"""Compose native PDF pages and check with an independent renderer."""
from pypdf import PdfReader,PdfWriter
from pypdf.generic import (NameObject as N, DictionaryObject as D, ArrayObject as A, RectangleObject as Box,
                           DecodedStreamObject, FloatObject,TextStringObject)
from pathlib import Path
from collections import Counter
import io, re, sys, math, hashlib
from PIL import ImageChops, ImageDraw
import pypdfium2 as pdfium
from analyze import hit,union,stream,SHOW
from typeset import draw
sys.setrecursionlimit(max(12000,sys.getrecursionlimit()))

def add(w,data,extra=None):
    s=DecodedStreamObject();s.set_data(data);s=s.flate_encode()
    if extra:s.update(extra)
    return w._add_object(s)
def form(w,p,raw=None):
    return add(w,raw if raw is not None else p.get_contents().get_data() if p.get_contents() is not None else b'',
               {N('/Type'):N('/XObject'),N('/Subtype'):N('/Form'),N('/BBox'):Box(p.mediabox),N('/Resources'):p['/Resources'].clone(w)})
def simple(w,items,s,wid,h):
    p=w.add_blank_page(width=wid,height=h)
    p[N('/Resources')]=D({N('/XObject'):D({N('/'+k):v for k,v in items.items()})})
    p[N('/Contents')]=add(w,s)
    return p

def remove_text(q,r,pg,remove):
    st=stream(q,r)
    output=[];stack=[];num=0
    for args,op in st.operations:
        if op in (b'BMC',b'BDC'):stack.append(args[-1] if op==b'BDC' else None)
        if op==b'EMC' and stack:stack.pop()
        if op in SHOW:
            index=num;num+=1
            if index in remove:
                for obj in stack:
                    if isinstance(obj,D):obj.pop('/ActualText',None);obj.pop('/Alt',None)
                n=pg['steps'][index]
                if n is None:raise ValueError('不支持竖排、文字蒙版或不可见字形')
                if op==b'"':output.extend([([args[0]],b'Tw'),([args[1]],b'Tc')])
                if op in (b"'",b'"'):output.append(([],b'T*'))
                # Preserve text cursor advance for unmodified runs in the same BT.
                output.append(([A([FloatObject(n)])],b'TJ'))
                continue
        output.append((args,op))
    if num!=len(pg['steps']):raise ValueError('文字指令计数不符')
    st.operations=output
    return st.get_data()

def frames(pg,blocks):
    lines=pg['lines']
    selected={i for b in blocks for i in b['lines']}
    remove={j for i in selected for j in lines[i]['ops']}
    protected=[a for i,a in enumerate(lines) if i not in selected]
    if any(remove.intersection(l['ops']) for l in protected):raise ValueError('同一条文本指令包含受保护内容，需分解文字指令')
    if pg['errors']:raise ValueError(str(pg['errors']))
    if pg['kind']=='raster' and not all(b.get('white_checked') and not b['lines'] or b.get('white_checked') and all(lines[i]['font']=='OCR' for i in b['lines']) for b in blocks):
        raise ValueError('扫描页须逐框核对白底、无图表遮挡和文字转录')
    if pg['kind']!='raster' and any(not b['lines'] for b in blocks):raise ValueError('文本页缺少文字坐标')
    obstacles=[a['box'] for a in protected]+pg['tables']+([] if pg['kind']=='raster' else pg['images'])
    for b in blocks:
        if b['lines']:b['box']=union(lines[i]['box'] for i in b['lines'])
    for i,b in enumerate(blocks):
        x,y,r,bot=b['box']
        if b['lines'] and any(lines[j]['lock'] in ('table','caption','image','equation','margin') for j in b['lines']) and not b.get('corrected'):
            raise ValueError('疑似保护区误选 '+b['id'])
        if 'frame' not in b:
            # Use the inferred column edge for a short last line or heading.
            candidates=[v['box'][2] for v in blocks if v['col']==b['col'] and abs(v['box'][0]-x)<12]
            target=max([r]+candidates)
            limits=[a[0]-1.0 for a in obstacles if a[1]<bot and y<a[3] and a[0]>r]
            right=max(r,min([target]+limits))
            ceiling=max([0]+[v[3] for v in obstacles+[a['box'] for a in blocks if a!=b] if v[3]<=y and v[0]<right and x<v[2]])
            floor=min([pg['h']]+[v[1] for v in obstacles+[a['box'] for a in blocks if a!=b] if v[1]>=bot and v[0]<right and x<v[2]])
            b['frame']=[x,y-min(2.2,(y-ceiling)*.39),right,bot+min(3,(floor-bot)*.39)]
        fr=b['frame']
        if not (0<=fr[0]<fr[2]<=pg['w'] and 0<=fr[1]<fr[3]<=pg['h']):raise ValueError('页面越界 '+b['id'])
        for ob in obstacles:
            if hit(fr,ob,.65) or hit(b['box'],ob,.65):raise ValueError(f"{b['id']} 与保护区 {ob} 相交，检查分段")
        for other in blocks[:i]:
            if hit(fr,other['frame'],.1):raise ValueError(b['id']+' 与 '+other['id']+' 文框重叠')
    return remove

def links(p,pg,blocks,records):
    if '/Annots' not in p:return 0,0
    H=pg['h'];out=A();moved=skipped=0
    # Keep anchor sequence within the same source fragment. Some producers
    # write opposite corners in reverse order. Never infer order from this.
    targets=[(row['id'],link) for row in records for link in row['links']]
    for obj in p['/Annots']:
        a=obj.get_object()
        if a.get('/Subtype')!='/Link' or '/Rect' not in a:out.append(obj);continue
        x,y,r,t=map(float,a['/Rect']);rect=(min(x,r),H-max(t,y),max(x,r),H-min(t,y))
        owners=[b['id'] for b in blocks if hit(rect,b['box'])]
        if not owners:out.append(obj);continue
        obs=[l for l in pg['lines'] if hit(l['box'],rect)]
        act=a['/A'] if '/A' in a else {}
        uri=str(act.get('/URI',''))
        desc=str(a.get('/Contents',''))
        tag=re.search(r'\b(?:figure|fig\.?|table|section|equation|eq\.?)\s+([sA]?\d+(?:[.]\d+)*[a-z]?(?:,[a-z])*)(?=["\s)]|$)',desc,re.I)
        if tag and not re.search(r'(?<!\d)(?:19|20)\d{2}',desc):
            explicit=tag.group(1)
        else:explicit=''
        def matches(z):
            v=z[0]
            if uri:return v==uri
            if v.startswith('http'):return False
            if explicit:return v.casefold()==explicit.casefold()
            if re.fullmatch(r'(?:19|20)\d{2}[a-z]?',v) and desc:
                return v in desc and any(v in l['en'] for l in obs)
            return any(v in l['en'] for l in obs)
        options=[(i,z) for i,(bid,z) in enumerate(targets) if bid in owners and matches(z)]
        if not options and (explicit or uri or desc):
            options=[(i,z) for i,(_,z) in enumerate(targets) if matches(z) and
                     (explicit or uri or re.fullmatch(r'(?:19|20)\d{2}[a-z]?',z[0]))]
        if len(options)>1 and desc:
            # Resolve repeated years by matching the surname immediately before a citation.
            author=re.search(r'[A-Za-zÀ-ž]{3,}',desc)
            if author and not explicit:
                v=author[0].lower()
                def near(k):
                    prev=''.join(line['text'] for line in records if line['box'][1]<k[1]+2 and line['id'] in owners)
                    return v in prev.lower()[-80:]
                filtered=[(i,z) for i,z in options if near(z)]
                if len(filtered)==1:options=filtered
        if not options or len({z[0] for _,z in options})>1:skipped+=1;continue
        i,z=options[0];targets.pop(i)
        a[N('/Rect')]=Box([z[1],H-z[4],z[3],H-z[2]])
        a.pop('/QuadPoints',None);out.append(obj);moved+=1
    p[N('/Annots')]=out
    return moved,skipped

def build(src,pgs,plan,zh,style,staging,preview):
    r=PdfReader(src)
    w=PdfWriter() if preview else PdfWriter(clone_from=r)
    if preview:w.pdf_header='%PDF-1.7'
    else:
        for key in ['/MarkInfo','/StructTreeRoot']:w.root_object.pop(key,None)
    w.root_object[N('/Lang')]=TextStringObject('zh-CN')
    nums=plan['preview'] if preview else list(range(1,len(pgs)+1))
    audit=[]
    layers=[]
    for n in nums:
        pg=pgs[n-1];q=r.pages[n-1]
        bs=[dict(b) for b in plan['regions'] if b['page']==n and b['translate']]
        rec=[];adjust=(0,0)
        if not preview:
            p=w.pages[n-1];p.pop('/StructParents',None)
            for a in p.get('/Annots',[]):a.get_object().pop('/StructParent',None)
        if bs:
            rem=frames(pg,bs)
            raw=remove_text(q,r,pg,rem)
            buf,rec=draw(style,pg,bs,zh)
            layer=PdfReader(io.BytesIO(buf));layers.append(layer)
            overlay=form(w,layer.pages[0])
            if preview:
                simple(w,{'Original':form(w,q,raw),'ZH':overlay},b'q /Original Do Q\nq /ZH Do Q\n',pg['w'],pg['h'])
            else:
                p[N('/Resources')]=D(p['/Resources'])
                res=p['/Resources'];xs=D(res['/XObject']) if '/XObject' in res else D()
                key='/ZHText'
                while key in xs:key+='Z'
                xs[N(key)]=overlay;res[N('/XObject')]=xs
                p[N('/Contents')]=add(w,b'q\n'+raw+b'\nQ\nq '+key.encode()+b' Do Q\n')
                adjust=links(p,pg,bs,rec)
        elif preview:
            if pg['errors']:raise ValueError('预览含非标准坐标页，需先校正')
            simple(w,{'Original':form(w,q)},b'q /Original Do Q',pg['w'],pg['h'])
        if preview:w.add_outline_item('原文第 '+str(n)+' 页',len(w.pages)-1)
        audit.append(dict(page=n,lines=rec,links=adjust,regions=[{k:b[k] for k in ('id','box','frame')} for b in bs]))
    output=staging/('preview.pdf' if preview else 'translated.pdf')
    w.compress_identical_objects(remove_duplicates=False,remove_unreferenced=True)
    w.write(output)
    if preview:
        comp=PdfWriter();comp.pdf_header='%PDF-1.7'
        other=PdfReader(output)
        for i,n in enumerate(nums):
            pg=pgs[n-1];width=pg['w'];h=pg['h']
            simple(comp,{'English':form(comp,r.pages[n-1]),'Chinese':form(comp,other.pages[i])},
                   f'q /English Do Q\nq 1 0 0 1 {width+12:.5f} 0 cm /Chinese Do Q'.encode(),width*2+12,h)
            comp.add_outline_item('原文第 '+str(n)+' 页 · 左英右中',i)
        comp.write(staging/'preview_comparison.pdf')
    verify(src,output,audit,staging,style['dpi'])
    return audit

def verify(src,output,audit,folder,dpi):
    import pdfplumber
    one=pdfium.PdfDocument(src);two=pdfium.PdfDocument(output)
    if len(two)!=len(audit):raise ValueError('页数异常')
    scale=dpi/72
    with pdfplumber.open(output) as pages:
        for i,item in enumerate(audit):
            n=item['page']
            left=one[n-1];right=two[i]
            if any(abs(a-b)>.02 for a,b in zip(left.get_size(),right.get_size())):raise ValueError('页面尺寸变化')
            a,b=[v.render(scale=scale,draw_annots=False).to_pil().convert('RGB') for v in (left,right)]
            b.save(folder/f'page-{n:03d}.png')
            dif=ImageChops.difference(a,b)
            mask=ImageDraw.Draw(dif)
            for z in item['regions']:
                for key in ('box','frame'):
                    x,t,r,y=z[key]
                    mask.rectangle([math.floor((x-1.8)*scale),math.floor((t-2.6)*scale),math.ceil((r+1.8)*scale),math.ceil((y+1.5)*scale)],fill=(0,0,0))
            count=sum(sum(ch.histogram()[12:]) for ch in dif.split())
            item['outside_channels']=count
            if count: dif.save(folder/f'diff-{n:03d}.png')
            actual=''.join(c['text'] for c in pages.pages[i].chars)
            han=lambda s:''.join(re.findall(r'[\u3400-\u9fff]',s))
            target=han(''.join(v['text'] for v in item['lines']))
            if target and target not in han(actual):raise ValueError(f'第 {n} 页中文文本层与译稿不符')
            item['han']=len(target)
            pages.pages[i].close()
            left.close();right.close()
    one.close();two.close()
    if any(a['outside_channels'] for a in audit):
        raise ValueError('保护区域发生像素变化，检查 diff 图片和文框 '+str([(a['page'],a['outside_channels']) for a in audit if a['outside_channels']]))
