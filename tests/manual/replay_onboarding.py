"""Replay the shipped wizard from a ZIP in disposable homes (macOS/Linux).
External installers, rclone and OAuth are fixtures; no real cloud writes occur.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
archive=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist/cloud-download-0.7.0-source.zip'
FAKE = '''import json,sys,os
from pathlib import Path
state=Path(os.environ['DEMO_REMOTES'])
items=json.loads(state.read_text()) if state.exists() else []
a=sys.argv[1:]
if 'config' in a:
    item={'name':'我的云盘','type':'webdav'} if not items else {'name':'研究 Drive','type':'drive'}
    items.append(item);state.write_text(json.dumps(items))
    print('[模拟 rclone 配置界面：创建 '+item['name']+'，类型 '+item['type']+'；不使用真实账号]')
elif 'listremotes' in a: print(json.dumps(items))
elif 'lsjson' in a: print(json.dumps([{'Name':'下载文件','IsDir':True}] if a[a.index('lsjson')+1].endswith(':/') else []))
elif 'lsf' in a: print('下载文件/')
elif 'version' in a: print('rclone demo-fixture')
else: sys.exit(2)
'''
DRIVER = '''import builtins,json,os,sys
from cloud_download import cli,onboarding
answers=iter(json.loads(os.environ['DEMO_ANSWERS']))
def answer(prompt=''):
    value=next(answers)
    print(prompt+value,flush=True)
    return value
builtins.input=answer
onboarding.cloud_apps=lambda:[]
onboarding.webbrowser.open=lambda url:print('[模拟打开浏览器] '+url)
onboarding.shutil.which=lambda name:None
first=True
def discover(candidate=None):
    global first
    if first:
        first=False;raise ValueError('not installed')
    return os.environ['DEMO_RCLONE']
cli.discover_rclone=discover
sys.argv=['cloud-download','setup','--rclone-config',os.environ['DEMO_CONFIG']]
raise SystemExit(cli.main())
'''
if os.name=='nt':raise SystemExit('This replay fixture runs on macOS/Linux; Windows real testing is separate.')
with tempfile.TemporaryDirectory(prefix='cloud-download-replay-') as directory:
    temporary=Path(directory)
    with ZipFile(archive) as z:
        z.extractall(temporary/'source')
    project=next((temporary/'source').iterdir())
    driver=temporary/'replay.py';driver.write_text(DRIVER,encoding='utf-8')
    all_reports=[]
    for route in ('2','1','3'):
        home=temporary/('home-'+route);home.mkdir()
        fake=home/'rclone-fixture';fake.write_text('#!'+sys.executable+'\n'+FAKE,encoding='utf-8');fake.chmod(0o700)
        answers=['1','','1','','3','yes','new','我的云盘','1','0',route]
        if route in ('1','3'):answers+=['new','研究 Drive']
        if route in ('2','3'):answers+=['a'*32]
        base=home/'data'
        env={**os.environ,'HOME':str(home),'CLOUD_DOWNLOAD_HOME':str(base),'PYTHONPATH':str(project/'src'),'PYTHONUTF8':'1','PYTHONUNBUFFERED':'1','XDG_CONFIG_HOME':str(home/'.config'),
             'DEMO_REMOTES':str(home/'remotes.json'),'DEMO_RCLONE':str(fake),'DEMO_CONFIG':str(home/'rclone.conf'),'DEMO_ANSWERS':json.dumps(answers)}
        run=subprocess.run([sys.executable,str(driver)],cwd=project,env=env,capture_output=True,text=True,timeout=20)
        assert run.returncode==0,run.stdout+run.stderr
        cfg=json.loads((base/'settings.json').read_text(encoding='utf-8'))
        assert cfg['remote']=='我的云盘'
        assert cfg['destination']=='我的云盘:/下载文件/'
        assert ('extensionId' in cfg)==(route in ('2','3'))
        manifest=home/('Library/Application Support/Google/Chrome/NativeMessagingHosts/com.rclone.cloud_download.json' if sys.platform=='darwin' else '.config/google-chrome/NativeMessagingHosts/com.rclone.cloud_download.json')
        assert manifest.exists()==(route in ('2','3'))
        command=home/'.local/bin/cloud-download'
        entry=project/'scripts'/('setup-macos.sh' if sys.platform=='darwin' else 'setup-linux.sh')
        shell=subprocess.run(['bash',str(entry),'--non-interactive'],cwd=project,env=env,capture_output=True,text=True,timeout=20)
        assert shell.returncode==0,shell.stdout+shell.stderr
        check=subprocess.run([str(command),'doctor','--json'],cwd=home,env=env,capture_output=True,text=True,timeout=15)
        assert check.returncode==0,check.stdout+check.stderr
        report='路线 '+route+'（模拟外部服务；实际运行压缩包中的向导）\n'+run.stdout.replace(directory,'<临时目录>')+'\n实际 Shell 入口重复安装：通过\n安装后 doctor：全部通过\n'
        all_reports.append(report)
    out=ROOT/'dist/onboarding-replay.txt';out.write_text('\n\n'.join(all_reports),encoding='utf-8')
    print('3 onboarding routes passed from extracted source archive. Transcript: '+str(out))
    print(all_reports[0])
