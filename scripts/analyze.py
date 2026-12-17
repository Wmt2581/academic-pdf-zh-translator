"""Read the page stream and map top-level text-show operations to actual glyphs."""
import re, math, statistics, collections, subprocess, shutil, csv, io
from pathlib import Path
import pdfplumber, pypdfium2 as pdfium
from pdfminer.converter import PDFPageAggregator
from pdfminer.pdfinterp import PDFResourceManager, PDFPageInterpreter
from pdfminer.layout import LTChar
from pypdf import PdfReader
from pypdf.generic import ContentStream

SHOW={b"Tj",b"TJ",b"'",b'"'}
def stream(p,r):
    return ContentStream(p.get("/Contents"),r,forced_encoding="bytes")
def union(boxes):
    a,b,c,d=zip(*boxes)
    return [round(min(a),3),round(min(b),3),round(max(c),3),round(max(d),3)]
def hit(a,b,eps=.15):
    return min(a[2],b[2])-max(a[0],b[0])>eps and min(a[3],b[3])-max(a[1],b[1])>eps
def rect(a):
    return [round(float(a[k]),3) for k in ('x0','top','x1','bottom')]
def mode(seq,default=0):
    return collections.Counter(seq).most_common(1)[0][0] if seq else default
def norm(s):
    return re.sub(r'\s+',' ',s.replace('\u200b','').replace('\xad','').replace('\ufeff','').replace('\u2010','-')).strip()

class Trace(PDFPageAggregator):
    def __init__(self,manager,H):
        super().__init__(manager)
        self.H,self.steps,self.glyphs=H,[],[]
    def render_string(self,state,*args,**kwargs):
        if self._stack:
            return super().render_string(state,*args,**kwargs)
        a=state.linematrix[0]
        start=len(self.cur_item._objs)
        super().render_string(state,*args,**kwargs)
        z=state.fontsize*state.scaling*.01
        editable=z and not state.font.is_vertical() and state.render in (0,1,2)
        advance=round(-1000*(state.linematrix[0]-a)/z,7) if editable else None
        op=len(self.steps)
        self.steps.append(advance)
        for ch in self.cur_item._objs[start:]:
            if not isinstance(ch,LTChar):continue
            if not ch.upright or ch.matrix[0]<=0 or abs(ch.matrix[1])>.01:
                self.steps[op]=None
                continue
            self.glyphs.append((ch.x0,self.H-ch.y1,ch.x1,self.H-ch.y0,
                                self.H-ch.matrix[5],ch.size,ch.get_text(),ch.fontname,op))

def line(g):
    g.sort(key=lambda c:c[0])
    letters=[c for c in g if c[6].strip()]
    if not letters:return
    box=union(c[:4] for c in letters)
    sz=mode([round(c[5],1) for c in letters])
    base=statistics.median(c[4] for c in letters if abs(c[5]-sz)<.11)
    s=''
    right=g[0][0]
    sup='0123456789+−-()'
    for x,t,r,b,y,f,c,font,i in g:
        if x-right>.19*sz and s and not s[-1].isspace():s+=' '
        if f<.88*sz and abs(y-base)>.13*sz:
            c=c.translate(str.maketrans(sup,'⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾' if y<base else '₀₁₂₃₄₅₆₇₈₉₊₋₋₍₎'))
        right=r
        s+=c
    fonts=collections.Counter(c[7].split('+')[-1] for c in letters)
    return dict(box=box,en=norm(s),size=sz,base=round(base,2),font=fonts.most_common(1)[0][0],
                math=any(re.search(r'math|cmsy|cmex|cmmi',f,re.I) for f in fonts),
                ops=sorted({c[8] for c in g}),bold=sum(v for k,v in fonts.items() if re.search('bold|black|demi',k,re.I))>.56*len(letters))

def rows(chars):
    # Separate body baselines before attaching scripts. Never bridge a real gutter.
    buckets=[]
    for ch in sorted(chars,key=lambda c:(-round(c[5],1),c[4])):
        if ch[5]<.1:continue
        options=[a for a in buckets if abs(a[0]-ch[4])<=max(1.25,a[1]*.60)]
        def distance(a):
            if ch[5]<.90*a[1]:
                dx=min((max(0,g[0]-ch[2],ch[0]-g[2]) for g in a[2]),default=100)
                return abs(a[0]-ch[4])*.5+min(7,dx)*2
            return abs(a[0]-ch[4])+max(0,abs(a[0]-ch[4])-1)*4
        near=min(options,key=distance,default=None)
        if near and abs(ch[4]-near[0])<=max(1.25,near[1]*(.60 if ch[5]<near[1]*.9 else .22)):
            near[2].append(ch)
        else:buckets.append((ch[4],ch[5],[ch]))
    out=[]
    for y,f,seq in buckets:
        group=[]
        for c in sorted(seq,key=lambda c:c[0]):
            if group and c[0]-group[-1][2]>max(8,1.1*f):
                out.append(line(group))
                group=[]
            group.append(c)
        out.append(line(group))
    return sorted(filter(None,out),key=lambda l:(l['base'],l['box'][0]))

def get_ocr(doc,i,target,lang):
    exe=shutil.which('tesseract')
    res=doc[i].render(scale=4).to_pil()
    img=target/f'ocr-{i+1}.png'
    res.save(img)
    if not exe:return [],'install-local-tesseract-or-manually-transcribe'
    z=subprocess.run([exe,str(img),'stdout','-l',lang,'tsv'],capture_output=True,timeout=240)
    if z.returncode:return [],'tesseract-error '+z.stderr.decode(errors='replace')[:140]
    lines=collections.defaultdict(list)
    for a in csv.DictReader(io.StringIO(z.stdout.decode('utf8')),delimiter='\t',quoting=csv.QUOTE_NONE):
        if a['text'].strip():lines[tuple(a[k] for k in ['block_num','par_num','line_num'])].append(a)
    out=[]
    for parts in lines.values():
        b=union([(int(a['left'])/4,int(a['top'])/4,(int(a['left'])+int(a['width']))/4,(int(a['top'])+int(a['height']))/4) for a in parts])
        out.append(dict(box=b,en=' '.join(a['text'] for a in parts),base=b[3],size=round(b[3]-b[1],1),bold=False,font='OCR',ops=[],math=False,confidence=min(float(a['conf']) for a in parts)))
    return out,'review-ocr-transcript-and-bounds'

def extract(src,job,ocr=False,lang='eng'):
    reader=PdfReader(src)
    if reader.is_encrypted and not reader.decrypt(''):raise ValueError('请提供可读取的解密副本')
    doc=pdfium.PdfDocument(src)
    data=[]
    manager=PDFResourceManager()
    with pdfplumber.open(src) as pdf:
        for i,p in enumerate(pdf.pages):
            q=reader.pages[i]
            w,h=float(p.width),float(p.height)
            hard=[]
            if q.rotation or list(q.cropbox)!=list(q.mediabox) or any(float(v) for v in q.mediabox[:2]) or float(q.get('/UserUnit',1))!=1:
                hard.append('nonstandard-page-transform')
            trace=Trace(manager,h)
            warnings=[]
            try:
                PDFPageInterpreter(manager,trace).process_page(p.page_obj)
                if len(trace.steps)!=sum(b in SHOW for a,b in stream(q,reader).operations):
                    hard.append('text-operator-count')
                ls=rows(trace.glyphs)
            except Exception as e:
                hard.append('text-trace-'+type(e).__name__)
                ls=[]
            imgs=[rect(a) for a in p.images]
            paths=[rect(a) for a in p.lines+p.rects+p.curves]
            try:tables=[list(map(float,a.bbox)) for a in p.find_tables() if len(a.rows)>=2 and len(a.columns)>=2]
            except Exception:tables=[];warnings.append('review-table-grid')
            text=' '.join(l['en'] for l in ls)
            scan=any((x2-x)*(y2-y)>.68*w*h for x,y,x2,y2 in imgs)
            bad=bool(re.search(r'\(cid:\d+\)|[\ufffd\ue000-\uf8ff]',text)) or (len(text)>250 and len(re.findall('[a-zA-Z]',text))<.1*len(text))
            kind='text'
            if bad or (not ls and (imgs or paths or p.chars)) or (scan and len(text)<200 and not any(CAP.search(l['en']) for l in ls)):
                kind='encoding' if bad or trace.glyphs or p.chars else 'raster'
                if p.chars and not trace.glyphs:hard.append('unmapped-form-text')
                warnings.append('verify-'+kind)
                if ocr:
                    alt,msg=get_ocr(doc,i,job,lang)
                    warnings.append(msg)
                    if kind=='raster' and alt:ls=alt
                    if kind=='encoding' and alt:
                        for l in ls:
                            l['ocr']=' '.join(c['en'] for c in alt if hit(c['box'],l['box'],1))
            data.append(dict(n=i+1,w=w,h=h,kind=kind,lines=ls,steps=trace.steps,images=imgs,paths=paths,tables=tables,errors=hard,review=warnings))
            p.close()
    doc.close()
    return data

NUM=r'(?:(?:\d+(?:\.\d+)*[.)]?|[IVX]+[.])\s*(?:[|:–—-]\s*)?)?'
SECTIONS=[('abstract',r'abstract|summary'),('introduction',r'introduction'),('methods',r'materials? (?:and|&) methods?|methods? (?:and|&) materials?|methods?|experimental (?:methods|procedures|section)|methodology'),('combined',r'results? (?:and|&) discussion[s]?'),('results',r'results?'),('discussion',r'discussion[s]?'),('conclusions',r'conclusions?'),('combined',r'discussion (?:and|&) conclusions?|results? (?:and|&) conclusions?')]
STOP=r'author(?:s[’\x27]?)? contributions?|credit authorship contribution statement|credit statement|acknowledg(?:e)?ments?|declarations?|competing interests?|declaration of competing interest[s]?|conflicts? of interest[s]?|funding(?: information| sources?)?|availability of data and materials|data availability(?: statement)?|code availability|supporting information|supplement(?:ary)?(?: material[s]?| data| information)?|appendi[xces]+(?: [a-z0-9])?|bibliography|literature cited|references(?: and notes)?|ethics (?:approval|statement)|graphical abstract|highlights|keywords?|key words|abbreviations?|disclosure statement|additional information|author information|notes?'
CAP=re.compile(r'^(?:fig(?:ure)?[.]?|table|scheme|plate)\s*[sA]?\d+[a-z]?\b(?:\s*[.:|–—]|\s*$|\s+[A-Z])',re.I)
def section(s):
    s=norm(s).strip(' :.—–|').casefold()
    for key,pat in SECTIONS:
        if re.fullmatch(NUM+'(?:'+pat+')',s,re.I):return key
    if re.fullmatch(NUM+'(?:'+STOP+')',s,re.I) or re.match(r'^(?:key ?words|funding|data availability|author contributions?|acknowledg(?:e)?ments?|conflicts? of interests?|competing interests?|highlights)\s*[:|]',s):return 'stop'
    if re.match(r'^(?:keywords?|key words|highlights)\s+\S',s):return 'stop'
    if re.match(r'^abstract\s*[:.—–-]\s*\w+',s):return 'abstract-inline'
    return ''

def flow(pg,body):
    w,h=pg['w'],pg['h']
    ls=pg['lines']
    candidates=[l for l in ls if l['size']>=.80*body and len(l['en'])>=18]
    def intersect(l,x):
        a,_,b,_=l['box']
        return a<x<b
    # Search for a persistent gutter with text on both sides.
    costs=[]
    for pct in range(39,62):
        x=w*pct/100
        left=[l for l in candidates if l['box'][2]<=x]
        right=[l for l in candidates if l['box'][0]>=x]
        cross=len(candidates)-len(left)-len(right)
        if min(len(left),len(right))>=3 and cross<=max(3,len(candidates)*.42):
            costs.append((cross+abs(pct-50)/30-min(len(left),len(right))*.05,x))
    mid=min(costs)[1] if costs else None
    pg['gutter']=round(mid,2) if mid else None
    pg['columns']=2 if mid else 1
    spans=[];strips=[[],[]]
    ordered=[]
    wide_prev=None
    def flush():
        ordered.extend(strips[0]+strips[1])
        for a in strips:a.clear()
    for l in sorted(ls,key=lambda a:(a['base'],a['box'][0])):
        x,y,r,b=l['box']
        tail=bool(mid and wide_prev and x<mid and abs(wide_prev['box'][0]-x)<body and
                  .6*body<l['base']-wide_prev['base']<1.60*body and
                  abs(l['size']-wide_prev['size'])<.25 and
                  not any(v['box'][0]>mid and abs(v['base']-l['base'])<.72*body for v in ls))
        if mid and (intersect(l,mid) and r-x>.48*w or tail):
            flush();l['col']='wide';ordered.append(l);wide_prev=l
        else:
            wide_prev=None
            c=int(bool(mid and x>=mid))
            l['col']='right' if c else 'left' if mid else 'wide'
            strips[c].append(l)
    flush()
    return ordered

def prepare(pg,body,headers):
    ls=flow(pg,body)
    w,h=pg['w'],pg['h']
    reasons=pg['review']
    rules=[a for a in pg['paths'] if a[3]-a[1]<1.2 and a[2]-a[0]>4]
    # Caption anchors plus rules cover borderless / three-rule tables.
    tables=pg['tables']
    for l in ls:
        x,y,r,b=l['box']
        if re.match(r'^table\s*[sA]?\d+\b',l['en'],re.I) and (l['bold'] or CAP.search(l['en']) or l['size']<body):
            # A wide rule can be drawn as many independent cell edges.
            band=collections.defaultdict(list)
            for a in rules:
                if y<a[1]<h*.94:band[round(a[1])].append(a)
            ends=[k for k,v in band.items() if sum(t[2]-t[0] for t in v)>w*.24]
            if len(ends)>=2 and min(ends)<y+95:
                e=min(ends)
                for f in sorted(ends):
                    if f-e>max(150,body*18):break
                    e=f
                a=union(a for k,v in band.items() for a in v if k<=e)
                tables.append([a[0]-2,y-1,a[2]+2,e+2])
            elif not any(hit(l['box'],t) for t in tables):reasons.append('review-table-at-'+str(round(y)))
    eq=[]
    labels=[a for a in ls if re.fullmatch(r'\(\d+[a-z]?\)',a['en'])]
    for l in ls:
        x,y,r,b=l['box']
        s=l['en']
        paired=any(abs(l['base']-a['base'])<.65*body and a['col']==l['col'] and a['box'][0]>=r for a in labels)
        expression=bool(re.match(r"^\s*[A-Za-zΑ-ωΔ][\w₀-₉(){}°%+′.*/^–−-]{0,24}\s*(?:=|≈|∝)\s*\S",s) and
                        (paired or not re.search(r'\b(?:and|or|the|where|with|are|for|was|[a-z]{5,})\b|[.;]\s*$',s)))
        if (expression or paired and bool(re.search(r'[=∑∆∫√≈∝×÷/]',s)) or re.fullmatch(r'\(\d+[a-z]?\)',s) or (l['math'] and len(re.findall(r'\b[a-zA-Z]{4,}\b',s))<3) or
            (re.search(r'[=∑∫√≈∝]',s) and (len(s.split())<5 or re.search(r'\(\d+[a-z]?\)$',s)) and not re.search(r'\b[a-z]{5,}\s+[a-z]{4,}',s))):
            eq.append([x,max(y-2,l['base']-1.55*body),r,min(b+2,l['base']+1.35*body)])
    for a in rules:
        if a[2]-a[0]<.35*w and any(abs((a[1]-b[1]))<body*1.8 and b[0]<a[2]+w*.32 and b[2]>a[0]-w*.32 for b in eq):
            eq.append([a[0],a[1]-body*1.4,a[2],a[1]+body*1.4])
    pg['equations']=eq
    caption=None
    for l in ls:
        x,y,r,b=l['box'];s=l['en'];flag=''
        if (y<h*.11 or b>h*.89) and (re.sub(r'\d+','#',s.lower()) in headers or re.fullmatch(r'\d+(?: of \d+)?',s) or y<h*.022 or b>h*.973):flag='margin'
        elif any(hit(l['box'],a) for a in tables):flag='table'
        elif pg['kind']!='raster' and any(hit(l['box'],a,1) for a in pg['images']):flag='image'
        elif any(min(b,t[3])-max(y,t[1])>1 and t[0]<r+body*11 and t[2]>x-body*11 and (not pg['gutter'] or (t[0]<pg['gutter'])==(x<pg['gutter'])) for t in eq):flag='equation'
        elif CAP.search(s) and (l['size']<body or l['bold'] or re.match(r'^(TABLE|FIGURE)\b',s) or re.match(r'^.{3,11}\d+[.:| ]\s*[|A-Z]',s)):
            flag='caption';caption=l
        elif caption and caption['col']==l['col'] and l['size']<=caption['size']+.2 and 0<l['base']-caption['base']<body*1.63 and not section(s):
            flag='caption';caption=l
        elif l['size']<.925*body and not section(s):flag='small-print'
        if flag!='caption':caption=None
        l['lock']=flag
    return ls

def plan(pages):
    allsize=collections.Counter()
    freq=collections.Counter()
    for p in pages:
        for l in p['lines']:
            if len(l['en'])>25 and not l['bold']:allsize[round(l['size']*2)/2]+=len(l['en'])
        freq.update(set(re.sub(r'\d+','#',l['en'].lower()) for l in p['lines'] if l['box'][1]<.11*p['h'] or l['box'][3]>.89*p['h']))
    body=allsize.most_common(1)[0][0] if allsize else 10
    headers={k for k,v in freq.items() if v>=max(2,len(pages)*.28) and len(k)<100}
    regions=[];sec='';last=None
    for p in pages:
        ls=prepare(p,body,headers)
        groups=[];prev=None
        for i,l in enumerate(ls):
            text=l['en'];key=section(text)
            if key=='abstract' and re.fullmatch('summary',text,re.I) and sec:
                key=''
                p['review'].append('verify-summary-scope')
            if l['lock'] in ('margin','table','image','caption','equation'):key=''
            ishd=bool(key) or (bool(sec) and not l['lock'] and (l['bold'] or l['size']>=1.08*body or re.match(r'^[1-9]\d*\.\d+\.?\s+[|A-Z]',text)) and len(text)<160)
            if key=='stop':sec=''
            elif key:sec=key.split('-')[0]
            if key=='abstract-inline':ishd=False
            if not key and ishd and re.match(r'^(?:\d+\.?\s+[|]?\s*[A-Z]|[A-Z]{5,}$)',text) and not re.match(r'^\d+\.\d+',text):
                p['review'].append('verify-heading '+text[:50])
            role=l['lock'] or ('heading' if ishd else 'body') if sec else l['lock'] or 'outside'
            if key and key!='stop':role='heading' if ishd else 'body'
            if role in ('body','heading') and (p['errors'] or p['kind']!='text' or any(p['steps'][j] is None for j in l['ops'])):
                role='review'
            l.update(role=role,section=sec)
            gap=l['base']-prev['base'] if prev else 0
            br=not prev or role!=prev['role'] or key or sec!=prev['section'] or l['col']!=prev['col'] or not (.58*l['size']<gap<=max(1.58*l['size'],1.51*body))
            if not br and role in ('body','heading'):
                br=bool((l['box'][0]-prev['box'][0]>.7*body and re.search(r'[.!?][)”]?$' ,prev['en'])) or (role=='heading' and re.match(r'^\d+[.]?\d*\s',text)))
            if br:groups.append([])
            groups[-1].append(l);prev=l
        p['lines']=ls
        p['features']=[]
        if p['tables'] or any(l['lock']=='caption' and re.match('^table ',l['en'],re.I) for l in ls):p['features'].append('table')
        if p['equations']:p['features'].append('equation')
        if any((a[2]-a[0])*(a[3]-a[1])>p['w']*p['h']*.04 for a in p['images']) or any(re.match(r'^fig(?:ure|\.) ',l['en'],re.I) and l['lock']=='caption' for l in ls):p['features'].append('figure')
        indices={id(v):i for i,v in enumerate(ls)}
        for k,g in enumerate(groups,1):
            m=g[0]
            ident=f"p{p['n']:03d}b{k:03d}"
            for a in g:a['id']=ident
            txt=norm(' '.join(l['en'] for l in g))
            box=union(l['box'] for l in g)
            role=m['role']
            use=role in ('body','heading')
            group=ident
            if use and role=='body' and last and last['role']=='body' and last['section']==m['section'] and (last['page']!=p['n'] or last['col']!=m['col']) and not re.search(r'[.?!:][)”]?$' ,last['en']):
                group=last['group']
            rec=dict(id=ident,lines=[indices[id(v)] for v in g],page=p['n'],group=group,role=role,section=m['section'],col=m['col'],translate=use,
                     box=box,size=m['size'],en=txt)
            regions.append(rec)
            if use:last=rec
        if any(t['role']=='review' for t in ls):p['review'].append('check-unmapped-text')
        p['review']=list(dict.fromkeys(p['review']))
    choices=[p for p in pages if any(b['page']==p['n'] and b['translate'] for b in regions)]
    chosen=[]
    for tag in ('abstract','introduction','equation','table','figure','methods','results','combined','discussion','conclusions','any'):
        if len(chosen)>=5:break
        def score(p):
            return int(any(b['section'] in ('results','combined') for b in p['lines'])) if tag=='figure' else 0
        for p in sorted(choices,key=score,reverse=True):
            if p['n'] not in chosen and (tag=='any' or tag in p['features'] or any(l['section']==tag for l in p['lines'])):
                chosen.append(p['n']);break
    return dict(body=body,preview=sorted(chosen),regions=regions,
                checks={str(p['n']):p['errors']+p['review'] for p in pages if p['errors']+p['review']})
