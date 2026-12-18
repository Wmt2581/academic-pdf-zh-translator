"""Offline regression suite. Generate all fixtures in an unrelated working directory."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os,unittest,sys,io,json,contextlib,subprocess
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from PIL import Image
from pypdf import PdfReader
import pdfplumber
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import paper,analyze,typeset,publish

def sample(file):
    c=Canvas(str(file),pagesize=(510,695),invariant=1)
    def text(s,y,b=False,x=35,z=10):
        c.setFont('Times-Bold' if b else 'Times-Roman',z);c.drawString(x,y,s)
    def heading(s,y=635):text(s,y,True,z=12)
    heading('A study of a paddy field',655)
    text('A. Author',630);text('Keywords: nitrogen, paddy',600)
    heading('Abstract',550)
    text('Fertilization was associated with a 12% increase in yield [1].',525)
    c.showPage()
    heading('1. Introduction')
    for x,ss in [(35,['Soil stores organic carbon in different forms.','Several fractions have been measured.','The seasonal difference was examined','in two fields.']),(275,['Rice yield was monitored in both fields.','We used the same sampling depth.','The second site was irrigated.','We compared the treatments.'])]:
        for j,s in enumerate(ss):text(s,600-14*j,x=x)
    c.showPage()
    heading('2 Materials and Methods')
    text('Soil samples were taken at a depth of 15 cm.',590)
    text('x = a + b / (2 D)',550,x=150,z=11);text('(1)',550,x=450)
    text('The difference between the two sites was',510)
    c.showPage()
    text('estimated for the second growing season.',635)
    heading('3 Results and Discussion',580)
    text('The first site had the higher yield.',550)
    c.drawImage(ImageReader(Image.new('RGB',(42,36),(24,123,161))),75,255,280,235)
    text('Figure 1. Yield patterns at two sites.',232,z=8)
    c.showPage()
    text('Table 1. Soil measurements',620,True,z=9)
    for y in (592,567,542):c.line(35,y,420,y)
    for x in (35,175,420):c.line(x,542,x,592)
    text('Site',575);text('Carbon',575,x=211);text('A',550);text('4.53',550,x=211)
    text('Yield increased by 12% at the first site.',490)
    c.showPage()
    heading('4 Conclusions')
    text('The difference may reflect variation in soil carbon.',590)
    heading('Acknowledgments',505)
    text('We thank the field team.',472)
    heading('References',420);text('[1] Field notes.',380)
    c.showPage()
    text('Copyright and publishing information',530)
    c.save()

class Test(unittest.TestCase):
    def setUp(self):
        self.t=TemporaryDirectory();self.old=Path.cwd();os.chdir(self.t.name)
        self.job=Path('work');self.src=Path('study test.pdf')
    def tearDown(self):
        os.chdir(self.old);self.t.cleanup()
    def cli(self,*args):
        f=io.StringIO()
        with contextlib.redirect_stdout(f):
            paper.main([args[0],str(self.job),*map(str,args[1:])])
        return f.getvalue()
    def test_pipeline(self):
        sample(self.src);orig=paper.sha(self.src)
        self.cli('init','--source',self.src,'--journal','Journal of Agronomy','--title-zh','稻田研究')
        plan=paper.read(self.job/'plan.json');g=paper.read(self.job/'geometry.json')
        self.assertEqual(g[1]['columns'],2)
        self.assertEqual([l['role'] for l in g[2]['lines'] if l['en'].startswith('x =')],['equation'])
        self.assertNotIn('preview',plan)
        self.assertEqual(paper.read(self.job/'metadata.json')['title_zh'],'稻田研究')
        bs=[b for b in plan['regions'] if b['translate']]
        self.assertEqual(next(b['group'] for b in bs if 'was' in b['en'] and 'difference between' in b['en']),next(b['group'] for b in bs if b['en'].startswith('estimated')))
        self.assertTrue(any(b['section']=='combined' for b in bs))
        for b in bs:
            self.assertNotRegex(b['en'],r'Author|Keywords|Figure 1|Table 1|4\.53|x = a|field team|References|publishing')
        self.cli('review','--checked')
        self.assertRaises(ValueError,self.cli,'full')
        self.assertRaises(ValueError,self.cli,'init','--source',self.src)
        z=['摘要','施肥与产量提高12%有关[1]。','1. 引言','土壤碳形态多样。研究者测定了多个组分，并在两地考察了季节差异。','两地均监测产量，采样深度一致。第二处田块有灌溉。我们比较了各处理。','2 材料与方法','在15 cm深处采集土样。','两地间的差异','在第二个生长季进行估算。','3 结果与分析及讨论','第一处田块产量较高。','第一处田块增产12%。','4 结论','这种差异可能与土壤碳的变异有关。']
        self.assertEqual(len(bs),len(z),[b['en'] for b in bs])
        translations={b['id']:s for b,s in zip(bs,z)}
        def put(obj,*args):
            paper.write(Path('part.json'),obj);self.cli('put','--batch','part.json',*args)
        first=bs[0]['id'];last=bs[-1]['id']
        put({first:z[0]})
        self.assertRaises(ValueError,put,{'unknown':'其他'})
        self.assertRaises(ValueError,put,{first:'重复'})
        status=json.loads(subprocess.check_output([sys.executable,str(ROOT/'scripts/paper.py'),'status',str(self.job)],encoding='utf8'))
        self.assertEqual(status['saved'],1)
        self.assertNotIn(first,status['pending'])
        self.cli('pending','--limit',4)
        self.assertTrue((self.job/'pending.json').is_file())
        self.assertIn(last,status['pending'])
        put({k:v for k,v in translations.items() if k!=last})
        self.assertRaises(ValueError,self.cli,'full')
        put(translations)
        self.cli('full')
        pdfname='Journal of Agronomy+稻田研究.pdf'
        self.assertEqual(list(self.job.glob('*.pdf')),[self.job/pdfname])
        self.assertTrue((self.job/'Journal of Agronomy+稻田研究.md').is_file())
        with pdfplumber.open(self.job/pdfname) as pdf:
            self.assertEqual(len(pdf.pages),7)
            s=''.join(ch['text'] for p in pdf.pages for ch in p.chars)
            for t in ['摘要','引言','4.53','x = a','A. Author','Figure 1','field team','[1] Field notes','publishing information','可能']:self.assertIn(t,s)
            self.assertNotIn('Fertilization was',s)
            self.assertIn('A study of a paddy field',s)
            self.assertEqual(len(pdf.pages[3].images),1)
        self.assertEqual(orig,paper.sha(self.src))
        put({first:'摘　要'},'--revise')
        self.assertEqual(json.loads(self.cli('status'))['pending'],[])
        old=paper.sha(self.job/pdfname)
        self.cli('full')
        self.assertTrue((self.job/'version-2'/pdfname).exists())
        self.assertEqual(old,paper.sha(self.job/pdfname))
        self.src.write_bytes(self.src.read_bytes()+b'\n')
        self.assertRaises(ValueError,self.cli,'status')
    def test_resume_legacy_job(self):
        sample(self.src)
        self.cli('init','--source',self.src)
        plan=paper.read(self.job/'plan.json')
        plan['preview']=[1,2,3]
        paper.write(self.job/'plan.json',plan)
        self.cli('review','--checked')
        selected=[b for b in plan['regions'] if b['translate']]
        Path('part.json').write_text(json.dumps({selected[0]['id']:'摘要'}),encoding='utf8')
        self.cli('put','--batch','part.json')
        (self.job/'metadata.json').unlink()
        state=paper.read(self.job/'state.json')
        state.update(version=1,preview={'signature':'old'})
        paper.write(self.job/'state.json',state)
        status=json.loads(self.cli('status'))
        self.assertEqual(status['saved'],1)
        self.assertIn(selected[-1]['id'],status['pending'])
        self.assertTrue((self.job/'metadata.json').exists())
        self.cli('request','--limit','50')
        self.assertIn(selected[-1]['id'],paper.read(self.job/'request.json')['translations'])
    def test_names(self):
        self.assertEqual(paper.filename_stem(' Soil  & Crop ', '氮肥: N/P 与 CO₂? '),'Soil & Crop+氮肥： N／P 与 CO₂？')
        self.assertRaises(ValueError,paper.filename_stem,'','中文题名')
        self.assertRaises(ValueError,paper.filename_stem,'Journal','English only')
        self.assertRaises(ValueError,paper.filename_stem,'Journal','土'*260)
        self.assertEqual(paper.filename_stem('Journ/al','稻田“磷”|水稻*'),'Journ／al+稻田“磷”｜水稻＊')
    def test_safety(self):
        self.assertEqual(analyze.section('2. Results & Discussion'),'combined')
        self.assertEqual(analyze.section('Data Availability Statement'),'stop')
        self.assertEqual(analyze.section('Graphical abstract'),'stop')
        self.assertTrue(paper.diff({'en':'NPK increased by 3.1% [2].'},'NPK增加3.2%[1]。'))
        st=paper.read(ROOT/'assets/style.json');typeset.fonts(st,ROOT)
        self.assertRaises(ValueError,typeset.fit,dict(frame=[20,20,40,35],role='body',size=10,id='a'),'过长的文字放不下',st)
    def test_scan_not_silent(self):
        c=Canvas(str(self.src),pagesize=(420,560))
        c.drawImage(ImageReader(Image.new('RGB',(100,140),'white')),0,0,420,560)
        c.save()
        self.cli('init','--source',self.src)
        self.assertEqual(paper.read(self.job/'geometry.json')[0]['kind'],'raster')
        self.assertRaises(ValueError,self.cli,'review','--checked')
        self.assertRaises(ValueError,self.cli,'full')

if __name__=='__main__':unittest.main(verbosity=2)
