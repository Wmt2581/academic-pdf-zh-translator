"""Lay out one reviewed fragment at a time. All lengths use PDF points."""
from pathlib import Path
import math, os, re, io, hashlib
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor

FONTS={
 'regular':['SourceHanSerifSC-Regular.ttf','simsun.ttc','Songti.ttc','NotoSerifSC-Regular.ttf','uming.ttc','wqy-zenhei.ttc'],
 'bold':['SourceHanSansSC-Bold.ttf','msyhbd.ttc','simhei.ttf','NotoSansSC-Bold.ttf','STHeiti Medium.ttc','wqy-zenhei.ttc'],
 'latin':['times.ttf','Times New Roman.ttf','LiberationSerif-Regular.ttf','DejaVuSerif.ttf'],
 'italic':['timesi.ttf','Times New Roman Italic.ttf','LiberationSerif-Italic.ttf','DejaVuSerif-Italic.ttf'],
 'latin_bold':['timesbd.ttf','Times New Roman Bold.ttf','LiberationSerif-Bold.ttf','DejaVuSerif-Bold.ttf']}
def fonts(style,base,load=True):
    dirs=[Path(os.environ.get('WINDIR','/missing'))/'Fonts',Path.home()/'.fonts',Path.home()/'.local/share/fonts',Path('/usr/share/fonts'),Path('/Library/Fonts'),Path('/System/Library/Fonts')]
    files={}
    for d in dirs:
        if d.is_dir():
            for f in d.rglob('*'):
                if f.suffix.lower() in ('.ttf','.ttc'):files.setdefault(f.name.lower(),f)
    result={}
    for key,names in FONTS.items():
        supplied=style['fonts'].get(key)
        f=base/supplied if supplied else next((files[n.lower()] for n in names if n.lower() in files),None)
        if not f or not f.is_file():raise ValueError('请在 style.json 配置本地可嵌入 TTF/TTC 字体 '+key)
        if load:pm.registerFont(TTFont(key,str(f)))
        result[key]=[f.name,hashlib.sha256(f.read_bytes()).hexdigest()]
    return result

OPEN='（(《“‘【['
CLOSE='。，、；：！？》”’）)】].,;:%'
HAN=re.compile(r'[\u2e80-\u9fff\uf900-\ufaff\uff01-\uff60“”‘’、。]')
TOKEN=re.compile(r'(@[^@\n]+@|\*[^*\n]+\*|[_^]\{[^}\n]+\}|https?://[A-Za-z0-9./_?&=%#:+~-]+|[A-Za-zÀ-žα-ωΑ-Ω0-9μ°%¹²³⁰⁴-⁹⁻⁺₀-₉₋₊]+(?:[.–−\-/,][0-9A-Za-z]+)*%?|.)')
UNITS=re.compile(r'\b\d+(?:[.]\d+)? (?:[μµmkcd]?[gmL]|mol|mmol|mg|mL|min|rpm|h|ha|s|yr|kg|g|t|°C|%)(?:[⁻⁺⁰¹²³⁴-⁹]*)(?: (?:C|N|P|kg|mol|ha|m|L|d|a|h|yr)[⁻⁺⁰¹²³⁴-⁹]*)*|(?:[pPrR²]\s*[<>=≤≥]\s*\d+(?:[.]\d+)?)|et al[.]\s*\d{4}|\[\d+(?:\s*[,–-]\s*\d+)*\]')
def tokens(s,head):
    fixed={i for m in UNITS.finditer(s) for i in range(m.start()+1,m.end())}
    data=[]
    for match in TOKEN.finditer(s):
        t=match[0];pos=match.start()
        mark=t[0] if len(t)>2 and t[0] in '@*_^' else ''
        if mark in ('@','*'):t=t[1:-1]
        if mark in ('_','^'):t=t[2:-1]
        cn=bool(HAN.search(t))
        key=('bold' if head else 'regular') if cn else 'italic' if mark=='*' else 'latin_bold' if head else 'latin'
        face=next((f for f in [key,'latin','regular','bold'] if all(ord(a) in pm.getFont(f).face.charWidths for a in t)),None)
        if not face:raise ValueError('缺字或字体不兼容 '+t)
        factor=.72 if mark in ('_','^') else 1
        shift=.22 if mark=='_' else -.35 if mark=='^' else 0
        before=data[-1][0][-1] if data else ''
        gap=.08 if data and data[-1][2]!=cn and t[0] not in CLOSE+OPEN+' ' and before not in CLOSE+OPEN+' ' and not shift else 0.
        cut=pos not in fixed and not shift and t[0] not in CLOSE+' ' and before not in OPEN+'-–/' and not (t[0].isdigit() and before in '图式第表')
        space=bool(data) and (cn or data[-1][2] or t==' ') and not shift
        data.append((t,face,cn,pm.stringWidth(t,face,factor),gap,cut,space,shift,factor,mark=='@'))
    return data

def wrap(items,limit,kern):
    # Minimise uneven spacing while preferring natural breaks.
    end=len(items);best={end:(0,None)}
    for a in range(end-1,-1,-1):
        if a and not items[a][5]:continue
        w=n=0
        for k in range(a,end):
            t=items[k]
            if k>a:
                w+=t[4]*kern
                n+=int(t[6])
            w+=t[3]
            if w>limit+.001:break
            if k+1 not in best:continue
            gap=limit-w
            cost=(max(0,limit*.23-w)**2*.3 if k==end-1 else (gap/max(1,n))**2*50+gap**2*.09+.2)+best[k+1][0]
            if cost<best.get(a,(float('inf'),))[0]:best[a]=(cost,(k+1,w,n))
    if 0 not in best:return []
    a=0;out=[]
    while a<end:
        k,w,n=best[a][1]
        out.append((items[a:k],w,n));a=k
    return out

def fit(b,zh,st):
    heading=b['role']=='heading'
    it=tokens(zh,heading)
    x,y,right,bottom=b['frame']
    target=st['heading' if heading else 'body']
    source=b['size']
    low=max(st['min_body'],st['min_ratio']*source,target*.85)
    high=max(target,source if heading else low)
    for j in range(math.floor((high-low)*10+.01)+1):
        z=round(high-j*.1,3)
        for k in [1,.5,0]:
            rows=wrap(it,(right-x)/z,k)
            if not rows:continue
            step=min(st['max_leading']*z,(bottom-y-z)/max(1,len(rows)-1))
            if (bottom-y+.01<z or (len(rows)>1 and step+.001<st['min_leading']*z)):continue
            return z,k,rows,step
    raise ValueError(f"{b['id']} 放不下，检查相邻空白、段界或同段分片。禁止裁切和改写缩短。")

def draw(st,page,blocks,translations):
    f=io.BytesIO()
    H=page['h']
    c=Canvas(f,pagesize=(page['w'],H),pageCompression=1,invariant=1)
    records=[]
    for b in blocks:
        text=translations[b['id']]
        x,y,r,bot=b['frame']
        if page['kind']=='raster':
            c.setFillColorRGB(1,1,1)
            a,t,d,e=b['box'];c.rect(a,H-e,d-a,e-t,stroke=0,fill=1)
        z,k,rows,step=fit(b,text,st)
        for j,(row,natural,slots) in enumerate(rows):
            baseline=y+z*.83+j*step
            extra=min(st['letter_space'],max(0,((r-x)/z-natural)/max(1,slots))) if j<len(rows)-1 and b['role']!='heading' else 0
            pos=x;spans=[]
            for i,(t,font,cn,w,gap,cut,stretch,shift,factor,blue) in enumerate(row):
                if i:pos+=(gap*k+extra*stretch)*z
                spans.append((pos,baseline+shift*z,font,factor*z,t,blue or t.startswith('https://') or bool(re.fullmatch(r'(?:19|20)\d{2}[a-z]?',t) and re.search(r'[A-Za-zÀ-ž][^。；，]{0,32}'+re.escape(t),text))))
                pos+=w*z
            if pos>r+.03 or baseline+.17*z>bot+.03:raise ValueError('越界 '+b['id'])
            # Merge consecutive runs so copying/searching continuous Chinese works.
            i=0
            while i<len(spans):
                a,t,font,size,s,blue=spans[i];end=i+1;space=0
                while end<len(spans):
                    q=spans[end];prev=spans[end-1]
                    if q[1:4]!=(t,font,size) or blue!=q[5]:break
                    cs=q[0]-prev[0]-pm.stringWidth(prev[4],font,size)
                    if end==i+1:space=cs
                    if abs(space-cs)>.001 or (len(q[4])>1 or len(prev[4])>1) and abs(cs)>.001:break
                    s+=q[4];end+=1
                c.setFillColor(HexColor(st['link'] if blue else st['ink']))
                obj=c.beginText(a,H-t);obj.setFont(font,size);obj.setCharSpace(space)
                obj.textOut(s);obj.setCharSpace(0);c.drawText(obj)
                i=end
            records.append(dict(id=b['id'],text=''.join(t[0] for t in row),box=[x,baseline-.83*z,pos,baseline+.17*z],size=z,leading=round(step,3) if len(rows)>1 else None,links=[[t[4],t[0],t[1]-z*.8,t[0]+pm.stringWidth(t[4],t[2],t[3]),t[1]+z*.18] for t in spans if t[5]]))
    c.showPage();c.save()
    return f.getvalue(),records
