"""Exercise every distribution from a fresh Unicode working directory. No network."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tests'))
import portable
from test_workflow import sample
from pypdf import PdfReader
import pdfplumber


class Portability(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name)/'论文 跨平台'
        self.base.mkdir()
        self.out=self.base/'export'
        portable.build(self.out,portable.HOSTS,True)
        self.job=self.base/'job'
        self.src=self.base/'study synthetic.pdf'

    def run_cli(self,host,*args,ok=True,script='paper.py'):
        path=self.out/host/portable.NAME/'scripts'/script
        env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
        env.pop('PYTHONPATH',None)
        p=subprocess.run([sys.executable,str(path),*map(str,args)],cwd=self.base,env=env,
                         capture_output=True,text=True,encoding='utf8',timeout=120)
        self.assertEqual(p.returncode==0,ok,(host,args,p.stdout[-400:],p.stderr[-600:]))
        return p.stdout if ok else p.stderr

    def op(self,host,cmd,*args,ok=True):
        return self.run_cli(host,cmd,self.job,*args,ok=ok)

    def test_distributions(self):
        manifest=json.loads((self.out/'checksums.json').read_text('utf8'))
        self.assertEqual(set(manifest),set(portable.HOSTS))
        for host in portable.HOSTS:
            folder=self.out/host/portable.NAME
            self.assertTrue((folder/'SKILL.md').exists()==(host!='python'))
            if host!='python':
                skill=(folder/'SKILL.md').read_text('utf8')
                self.assertTrue(skill.startswith('---\nname: '+portable.NAME+'\ndescription:'))
                self.assertIn((ROOT/'platforms'/(host+'.md')).read_text('utf8').strip(),skill)
            for k in portable.SHARED:
                self.assertEqual((folder/k).read_bytes(),(ROOT/k).read_bytes())
                self.assertEqual(portable.sha((folder/k).read_bytes()),manifest[host][k])
            self.assertFalse(any(p.suffix.lower() in ('.pdf','.png','.ttf','.ttc') for p in folder.rglob('*')))
            if host in ('doubao','trae'):
                data=(self.out/'imports'/(portable.NAME+'-'+host+'.zip')).read_bytes()
                self.assertEqual(data,portable.archive(portable.package(host)))
                with ZipFile(io.BytesIO(data)) as z:
                    self.assertIn('SKILL.md',z.namelist())
                    self.assertEqual(set(z.namelist()),set(portable.package(host)))
                    self.assertIsNone(z.testzip())
            env=json.loads(self.run_cli(host,script='doctor.py'))
            self.assertTrue(env['ready'])
        self.assertEqual(portable.build(self.out,portable.HOSTS,True),'unchanged')

    def test_installs(self):
        for host,sub in [('codex','.agents'),('claude-code','.claude'),('trae','.trae'),('deepseek-harness','.dsh')]:
            dest=portable.install_dir(host,project=self.base)
            self.assertEqual(dest,self.base/sub/'skills'/portable.NAME)
            self.assertEqual(portable.emit(dest,portable.package(host)),'written')
            self.assertEqual(portable.emit(dest,portable.package(host)),'unchanged')
            f=dest/'SKILL.md'
            f.write_text('local edits','utf8')
            self.assertRaises(ValueError,portable.emit,dest,portable.package(host))
            self.assertEqual(f.read_text('utf8'),'local edits')
        with patch.dict(os.environ,{'DSH_HOME':str(self.base/'custom DSH')}):
            self.assertEqual(portable.install_dir('deepseek-harness'),self.base/'custom DSH'/'skills'/portable.NAME)
        self.assertRaises(ValueError,portable.install_dir,'doubao')

    def init_job(self):
        sample(self.src)
        self.op('deepseek-harness','init','--source',self.src)
        self.op('codex','review','--checked')

    def request(self,host,limit=4):
        self.op(host,'request','--limit',str(limit))
        self.assertNotIn(str(self.src),(self.job/'request.txt').read_text('utf8'))
        req=json.loads((self.job/'request.json').read_text('utf8'))
        req.pop('limit')
        return req

    def save(self,batch):
        path=self.base/'reply.json'
        path.write_text(json.dumps(batch,ensure_ascii=False),'utf8')
        return path

    def test_batch_defences(self):
        self.init_job()
        req=self.request('doubao',1)
        key=next(iter(req['translations']))
        req['translations'][key]='摘要'
        orig=(self.job/'drafts.json').read_bytes()
        for bad in [dict(req,batch='stale'),dict(req,translations={}),dict(req,translations={key:'摘要','other':'多余'}),
                    dict(req,translations={key:''}),dict(req,translations={key:'中\n文'})]:
            self.op('python','accept','--batch',self.save(bad),ok=False)
            self.assertEqual((self.job/'drafts.json').read_bytes(),orig)
        f=self.save(req)
        f.write_text(f.read_text('utf8').replace('"摘要"','"摘要", "'+key+'": "重复"'),'utf8')
        self.assertIn('重复',self.op('python','accept','--batch',f,ok=False))
        self.request('claude-code',2)
        self.op('trae','accept','--batch',self.save(req),ok=False)
        self.assertEqual((self.job/'drafts.json').read_bytes(),orig)
        self.assertFalse(json.loads(self.op('deepseek-harness','status'))['approved'])

    def test_resume_between_hosts(self):
        self.init_job()
        plan=json.loads((self.job/'plan.json').read_text('utf8'))
        ids=[r['id'] for r in plan['regions'] if r['translate']]
        zh=['摘要','施肥与产量增加12%有关[1]。','1. 引言','土壤碳形态多样。测定了多个组分并比较两地季节差异。','两地均监测产量，采样深度相同。第二处有灌溉。我们比较了各处理。',
            '2 材料与方法','在15 cm深处取土。','两地间的差异','在第二个生长季估算。','3 结果与分析及讨论','第一处田块产量较高。','第一处田块增产12%。','4 结论','这种差异可能与土壤碳变异有关。']
        text=dict(zip(ids,zh,strict=True))
        first=self.request('doubao',2)
        for k in first['translations']:first['translations'][k]=text[k]
        self.op('python','accept','--batch',self.save(first))
        self.op('trae','accept','--batch',self.save(first),ok=False)
        req=self.request('deepseek-harness',50)
        self.assertFalse(set(first['translations']) & set(req['translations']))
        self.assertNotIn(ids[-1],req['translations'])
        for k in req['translations']:req['translations'][k]=text[k]
        self.op('claude-code','accept','--batch',self.save(req))
        self.op('codex','preview')
        self.assertEqual(len(PdfReader(self.job/'preview.pdf').pages),5)
        self.assertEqual(len(PdfReader(self.job/'preview_comparison.pdf').pages),5)
        self.op('deepseek-harness','full',ok=False)
        self.op('trae','approve','--confirmed')  # Simulated confirmation on a synthetic paper only.
        req=self.request('doubao',50)
        for k in req['translations']:req['translations'][k]=text[k]
        self.op('python','accept','--batch',self.save(req))
        self.op('deepseek-harness','full')
        self.assertEqual(json.loads(self.op('codex','status'))['pending'],[])
        with pdfplumber.open(self.job/'translated.pdf') as pdf:
            self.assertEqual(len(pdf.pages),7)
            s=''.join(ch['text'] for p in pdf.pages for ch in p.chars)
            for v in ('摘要','引言','4.53','x = a','Figure 1','References','可能'):self.assertIn(v,s)
        self.assertTrue((self.job/'quality_report.md').exists())


if __name__=='__main__':unittest.main(verbosity=2)
