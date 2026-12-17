#!/usr/bin/env python3
"""Offline preflight for any host. Never installs packages or transmits data."""
from pathlib import Path
import argparse,importlib,importlib.metadata,json,os,shutil,sys,tempfile

ROOT=Path(__file__).resolve().parents[1]
PACKAGES={'pypdf':'pypdf','pdfplumber':'pdfplumber','pdfminer.six':'pdfminer','pypdfium2':'pypdfium2','reportlab':'reportlab','Pillow':'PIL'}

def diagnose(base,style=None):
    base=Path(base).resolve()
    result={'python':sys.version.split()[0],'pdf':{},'fonts':{},'ocr':bool(shutil.which('tesseract')),'errors':[]}
    errors=result['errors']
    if sys.version_info<(3,11):errors.append('建议使用 Python 3.11 或更新版本')
    for package,module in PACKAGES.items():
        try:
            importlib.import_module(module)
            result['pdf'][package]=importlib.metadata.version(package)
        except Exception as exc:errors.append(f'{package} 加载失败 {exc}')
    try:
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            (Path(tmp)/'中文路径.txt').write_text('测试',encoding='utf8')
    except OSError as exc:errors.append('请指定存在且可写的工作目录 '+str(exc))
    if not errors:
        try:
            import typeset,analyze,publish
            from pypdf import PdfReader
            from io import BytesIO
            style=Path(style).resolve() if style else ROOT/'assets/style.json'
            st=json.loads(style.read_text('utf-8-sig'))
            result['fonts']={k:v[0] for k,v in typeset.fonts(st,style.parent).items()}
            b={'frame':[12,12,355,64],'box':[12,12,355,64],'role':'body','size':10,'id':'check'}
            pdf,_=typeset.draw(st,{'w':380,'h':80,'kind':'text'},[b],{'check':'土壤有机碳（SOC）增加 2.5%，CO₂，*p* < 0.05。'})
            if '土壤有机碳' not in ''.join(PdfReader(BytesIO(pdf)).pages[0].extract_text().split()):
                errors.append('中文检索回读失败')
        except Exception as exc:errors.append('本机排版测试失败 '+str(exc))
    result['ready']=not errors
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir',type=Path,default=Path.cwd())
    parser.add_argument('--style',type=Path)
    args=parser.parse_args()
    result=diagnose(args.workdir,args.style)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['ready'] else 1

if __name__=='__main__':sys.exit(main())
