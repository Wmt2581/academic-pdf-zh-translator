#!/usr/bin/env python3
"""Build or install isolated clients from one source tree using only stdlib."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, sys, tempfile, zipfile, io

ROOT=Path(__file__).resolve().parents[1]
NAME='academic-pdf-zh-translator'
HOSTS=('codex','claude-code','trae','doubao','deepseek-harness','python')
DIRS={'codex':('.agents','.agents'),'claude-code':('.claude','.claude'),'trae':('.trae-cn','.trae'),
      'deepseek-harness':('.dsh','.dsh')}
SHARED=('requirements.txt','assets/style.json','references/layout.md','references/translation.md',
        'references/terms.tsv','references/exchange.md','scripts/doctor.py','scripts/paper.py',
        'scripts/typeset.py','scripts/analyze.py','scripts/publish.py')

def source(path):
    f=ROOT/path
    if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(ROOT):
        raise ValueError('缺少源文件或文件指向目录外 '+path)
    return f.read_bytes()

def package(host):
    if host not in HOSTS:raise ValueError('不支持的客户端')
    out={k:source(k) for k in SHARED}
    readme=source('README.md').decode('utf-8-sig').replace('\r\n','\n')
    if '## 运行环境\n' not in readme:raise ValueError('运行说明不完整')
    readme='# '+NAME+'\n\n## 运行环境\n'+readme.split('## 运行环境\n',1)[1]
    if host!='python':readme=readme.split('## 验证')[0].rstrip()+'\n'
    else:readme=readme.split('## 验证')[0].rstrip()+'\n\n## 验证\n\n运行 `python tests/test_workflow.py` 执行完全离线的测试。\n'
    out['README.md']=readme.encode()
    if host=='python':
        out['tests/test_workflow.py']=source('tests/test_workflow.py')
        return out
    skill=source('SKILL.md').decode('utf-8-sig').replace('\r\n','\n')
    if skill.count('## 默认流程')!=1 or not skill.startswith('---\nname: '+NAME+'\n'):
        raise ValueError('缺少技能名称或流程入口')
    intro=source('platforms/'+host+'.md').decode('utf8').strip()
    skill=skill.replace('## 默认流程',intro+'\n\n## 默认流程')
    out['SKILL.md']=skill.encode('utf8')
    if host=='codex':out['agents/openai.yaml']=source('agents/openai.yaml')
    return out

def archive(files):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,content in sorted(files.items()):
            if len(content)>2*1024**2:raise ValueError('单个资源过大 '+name)
            info=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            z.writestr(info,content,compress_type=zipfile.ZIP_DEFLATED)
    if sum(len(b) for b in files.values())>16*1024**2 or len(buf.getvalue())>16*1024**2:
        raise ValueError('技能包过大')
    with zipfile.ZipFile(buf,'r') as z:
        if 'SKILL.md' not in z.namelist() or z.testzip() or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError('归档校验失败')
    return buf.getvalue()

def sha(b):return hashlib.sha256(b).hexdigest()

def emit(target,files):
    # Never merge into an edited skill or replace an unrelated directory.
    if target.is_symlink():raise ValueError('不写入符号链接 '+str(target))
    if target.exists():
        present={f.relative_to(target).as_posix() for f in target.rglob('*') if f.is_file() and '__pycache__' not in f.parts}
        if present==set(files) and all((target/k).read_bytes()==v for k,v in files.items()):
            return 'unchanged'
        raise ValueError('目标已存在且内容不同，请选择新目录 '+str(target))
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.prepare-',dir=target.parent) as tmp:
        draft=Path(tmp)/NAME
        for path,content in files.items():
            f=draft/path
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(content)
            if sha(f.read_bytes())!=sha(content):raise OSError('复制校验失败 '+path)
        if target.exists():raise FileExistsError(str(target))
        draft.rename(target)
    return 'written'

def build(out,hosts,archives=False):
    files={};summary={}
    for host in hosts:
        payload=package(host)
        folder=host+'/'+NAME+'/'
        files.update({folder+k:v for k,v in payload.items()})
        summary[host]={k:sha(v) for k,v in payload.items()}
        if archives and host in ('trae','doubao'):
            key='imports/'+NAME+'-'+host+'.zip'
            files[key]=archive(payload)
            summary[host]['archive_sha256']=sha(files[key])
    files['checksums.json']=(json.dumps(summary,indent=2,sort_keys=True)+'\n').encode()
    return emit(out,files)

def install_dir(host,project=None,skills_root=None):
    if host not in DIRS:raise ValueError('此平台请使用生成目录或客户端导入')
    if skills_root is not None:return skills_root.expanduser().resolve()/NAME
    if project is not None:
        project=project.expanduser().resolve(strict=True)
        if not project.is_dir():raise ValueError('项目目录不存在')
        return project/DIRS[host][1]/'skills'/NAME
    if host=='deepseek-harness' and os.environ.get('DSH_HOME'):
        return Path(os.environ['DSH_HOME']).expanduser().resolve()/'skills'/NAME
    return Path.home()/DIRS[host][0]/'skills'/NAME

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    b=sub.add_parser('build',help='按白名单生成平台目录')
    b.add_argument('--out',type=Path,default=Path.cwd()/'dist')
    b.add_argument('--target',choices=HOSTS+('all',),default='all')
    b.add_argument('--archives',action='store_true',help='额外生成 TRAE 和豆包工作导入文件')
    ins=sub.add_parser('install',help='仅安装所选本地客户端')
    ins.add_argument('host',choices=list(DIRS))
    group=ins.add_mutually_exclusive_group()
    group.add_argument('--project',type=Path)
    group.add_argument('--skills-root',type=Path)
    ins.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    if args.action=='build':
        target=args.out.expanduser().absolute()
        hosts=HOSTS if args.target=='all' else (args.target,)
        print(build(target,hosts,args.archives),target)
        for host in hosts:print(host,target/host/NAME)
    else:
        target=install_dir(args.host,args.project,args.skills_root)
        files=package(args.host)
        print('dry-run' if args.dry_run else emit(target,files),target)

if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as exc:sys.exit('未完成。'+str(exc))
