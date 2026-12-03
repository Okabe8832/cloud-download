"""Interactive macOS setup and read-only diagnostics."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from . import __version__
from . import config, platforms


def invoke(binary, args, cfg=None, timeout=12):
    command = [binary] + (['--config', str(cfg)] if cfg else []) + args
    result = subprocess.run(command, capture_output=True, timeout=timeout, text=True)
    if result.returncode:
        raise ValueError('rclone 检查失败。请检查连接、授权和 CloudDrive2 服务；未输出可能含凭据的原始日志。')
    return result.stdout


def discover_rclone(candidate=None):
    found = candidate or shutil.which('rclone')
    if not found:
        for path in ('/opt/homebrew/bin/rclone','/usr/local/bin/rclone'):
            if Path(path).is_file(): found=path;break
    if not found or not Path(found).is_file() or not os.access(found, os.X_OK):
        raise ValueError('找不到 rclone。请按 https://rclone.org/install/ 安装，或使用 --rclone 指定路径。')
    return str(Path(found).resolve())


def discover_config(binary):
    explicit = os.environ.get('RCLONE_CONFIG')
    if explicit:
        return str(Path(explicit).expanduser().resolve())
    lines = invoke(binary, ['config','file']).strip().splitlines()
    if not lines or not Path(lines[-1]).is_absolute():
        raise ValueError('无法确定 rclone 配置路径，请使用 --rclone-config 指定。')
    return lines[-1]


def directories(binary, cfg, target):
    raw = invoke(binary, ['lsjson',target,'--dirs-only','--max-depth','1','--contimeout','3s','--timeout','5s','--retries','1','--low-level-retries','1'], cfg)
    return sorted(item['Name'] for item in json.loads(raw) if item.get('IsDir'))


def prompt(text, default=''):
    answer=input(text + (f' [{default}]' if default else '') + ': ').strip()
    return answer or default


def choose_directory(binary, cfg, remote, initial=None):
    target = config.destination(initial or remote + ':/')
    while True:
        children = directories(binary, cfg, target)
        print('\n当前目录：' + target)
        print('  0. 使用当前目录')
        for i, name in enumerate(children, 1): print(f'  {i}. {name}/')
        print('  u. 返回上一级')
        answer = prompt('请选择目录', '0')
        if answer == '0': return target
        if answer == 'u':
            parts=target.split(':/',1)[1].strip('/').split('/')
            target=config.destination(remote + ':/' + '/'.join(parts[:-1]))
        elif answer.isdigit() and 1 <= int(answer) <= len(children):
            target=config.destination(target + children[int(answer)-1])
        else: print('请输入列表中的编号。')


def setup(args):
    if platform.system() not in ('Darwin','Windows','Linux'): raise ValueError('目前支持 macOS、Windows 和 Linux。')
    from .install import install
    from .onboarding import prepare_rclone, prepare_clouddrive, choose_route, choose_remote, remote_catalog
    old=config.load()
    interactive=not args.non_interactive
    if interactive:
        print(f'Cloud Download {__version__} · 首次使用向导')
        binary=prepare_rclone(discover_rclone,prompt,args.rclone or old.get('rclone'))
        prepare_clouddrive(prompt)
    else:
        binary=discover_rclone(args.rclone or old.get('rclone'))
    cfg_path=str(Path(args.rclone_config or old.get('rcloneConfig') or discover_config(binary)).expanduser().resolve())
    remote=args.remote or old.get('remote')
    dest=args.destination or old.get('destination')
    extension=args.extension_id or old.get('extensionId')
    source=args.google_drive_remote or old.get('googleDriveRemote')
    if interactive:
        print(f'\n使用 rclone：{binary}\n配置文件：{cfg_path}')
        remote=choose_remote(binary,cfg_path,'webdav',prompt,invoke,remote)
        dest=choose_directory(binary,cfg_path,remote,dest if dest and dest.startswith(remote+':/') else None)
    previous=old.get('features',['plugin'])
    default_mode='both' if len(previous)>1 else previous[0]
    mode=args.mode or default_mode
    if interactive and not args.mode:
        features=choose_route(prompt,default_mode)
    else:
        features=['google-drive','plugin'] if mode=='both' else [mode]
    if interactive and 'google-drive' in features:
        source=choose_remote(binary,cfg_path,'drive',prompt,invoke,source)
    if interactive and 'plugin' in features:
        print('\n在 Chrome 打开 chrome://extensions，启用开发者模式，加载项目的 extension 文件夹。')
        extension=prompt('粘贴插件 ID',extension or '')
    candidate=config.validate_settings({'rclone':binary,'rcloneConfig':cfg_path,'remote':(remote or '').rstrip(':'),'destination':dest,
        'features':features,**({'extensionId':extension} if 'plugin' in features else {}),
        **({'googleDriveRemote':source} if 'google-drive' in features else {})})
    catalog=remote_catalog(binary,cfg_path,invoke)
    if catalog.get(candidate['remote']) != 'webdav': raise ValueError('目标连接必须是 rclone 中已创建的 WebDAV 类型连接。')
    directories(binary,cfg_path,candidate['destination'])
    if 'google-drive' in features:
        if catalog.get(source) != 'drive': raise ValueError('Google Drive 来源必须是已创建的 drive 类型连接。')
        directories(binary,cfg_path,source+':/')
    install(candidate)
    print('\n配置完成。命令入口：'+str(platforms.bin_directory(config.BASE)/platforms.command_name()))
    if 'plugin' in features:
        print('插件路线已配置：刷新插件并检查连接，同步保存位置。')
    if 'google-drive' in features:
        print('Google Drive 路线已配置：来源 '+source+': → 目标 '+candidate['destination'])
        print('此步骤只完成配置和读取检查，没有开始迁移文件。具体迁移命令见 docs/google-drive.md。')
    print('目录可读取；写入权限和真实入云结果请用自己的测试文件验证。')


def doctor(as_json=False):
    from .install import HOSTS
    results=[]
    def check(name, fn):
        try:
            detail=fn();results.append({'check':name,'ok':True,'detail':detail or '通过'})
        except Exception as error:
            results.append({'check':name,'ok':False,'detail':str(error) if isinstance(error,ValueError) else '检查失败，请核对本地配置。'})
    def require(condition, message):
        if not condition: raise ValueError(message)
    check('操作系统',lambda:require(platform.system() in ('Darwin','Windows','Linux'),'不支持的操作系统。'))
    check('Python',lambda:require(sys.version_info >= (3,10),'需要 Python 3.10+。'))
    settings=config.load()
    check('项目配置',lambda:bool(config.validate_settings(settings)))
    check('rclone',lambda:invoke(discover_rclone(settings.get('rclone')),['version']).splitlines()[0])
    check('保存目录',lambda:directories(settings['rclone'],settings['rcloneConfig'],settings['destination']) is not None)
    def native_check():
        path=HOSTS/(config.HOST_NAME+'.json')
        if not path.exists(): raise ValueError('未注册 Native Messaging host，请运行 setup。')
        if platforms.WINDOWS:
            from .windows_registry import read
            if read()!=str(path):raise ValueError('Chrome 注册表项与安装位置不一致，请重新运行 setup。')
        registration=json.loads(path.read_text(encoding='utf-8'))
        if registration.get('allowed_origins') != [f"chrome-extension://{settings['extensionId']}/"]: raise ValueError('插件 ID 与注册信息不匹配。')
        launcher=registration.get('path','')
        if not os.access(launcher,os.X_OK): raise ValueError('本地程序启动入口不存在或不可执行。')
        from .protocol import call_native
        reply=call_native(launcher, settings['extensionId'], {'protocol':2,'type':'ping'})
        if reply.get('status') != 'ready': raise ValueError(reply.get('message','本地程序未就绪。'))
        if reply.get('version') != __version__: raise ValueError('安装副本与当前源码版本不同，请运行 setup 升级。')
        return '通信正常；Chrome 内部加载仍需在插件中检查'
    features=settings.get('features',['plugin'])
    if 'plugin' in features: check('Chrome 本地连接',native_check)
    if 'google-drive' in features:
        check('Google Drive 来源',lambda:directories(settings['rclone'],settings['rcloneConfig'],settings['googleDriveRemote']+':/') is not None)
    if as_json: print(json.dumps({'version':__version__,'checks':results},ensure_ascii=False,indent=2))
    else:
        for result in results: print(f"{'✓' if result['ok'] else '✗'} {result['check']}：{result['detail']}")
        print('本诊断只读取状态，不上传测试文件。')
    return 0 if all(r['ok'] for r in results) else 1


def tasks(as_json=False):
    from .bridge import read_status
    items=[read_status(p.parent.name) for p in (config.BASE/'tasks').glob('*/status.json')]
    if as_json: print(json.dumps(items,ensure_ascii=False,indent=2))
    elif not items: print('暂无任务。')
    else:
        for item in sorted(items,key=lambda v:v.get('updatedAt',0),reverse=True):
            print(f"{item['taskId']}  {item['status']}  {item.get('message','')}")


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(prog='cloud-download',description='Cloud Download · 跨平台安装与诊断')
    parser.add_argument('--version',action='version',version=__version__)
    sub=parser.add_subparsers(dest='command')
    for name in ('setup','configure'):
        p=sub.add_parser(name,help='安装/升级和交互配置')
        for arg in ('rclone','rclone-config','remote','destination','extension-id','google-drive-remote'):p.add_argument('--'+arg)
        p.add_argument('--non-interactive',action='store_true')
        p.add_argument('--mode',choices=('plugin','google-drive','both'),help='配置插件、Google Drive 或两者')
    sub.add_parser('doctor',help='只读环境诊断').add_argument('--json',action='store_true')
    sub.add_parser('tasks',help='查看任务').add_argument('--json',action='store_true')
    sub.add_parser('cancel',help='取消后台传输，保留原浏览器下载').add_argument('task_id')
    sub.add_parser('uninstall',help='注销入口，保留配置及历史').add_argument('--yes',action='store_true')
    sub.add_parser('google-drive',help='打开 rclone 配置向导，按需配置 Google Drive')
    from . import outbound
    outbound.add_parser(sub)
    args=parser.parse_args()
    try:
        if args.command is None:
            print('Cloud Download\n1. 安装/配置\n2. 迁出到工作站\n3. 查看任务\n4. 检查环境\nq. 退出')
            choice=prompt('请选择','2')
            if choice=='q':return 0
            command={'1':'setup','2':'outbound','3':'tasks','4':'doctor'}.get(choice)
            if not command:raise ValueError('请输入有效菜单编号。')
            args=parser.parse_args([command])
        if args.command=='outbound': return outbound.main(args)
        elif args.command in ('setup','configure'): setup(args)
        elif args.command=='doctor': return doctor(args.json)
        elif args.command=='tasks': tasks(args.json)
        elif args.command=='cancel':
            from .bridge import cancel_task
            print(cancel_task(args.task_id)['message'])
        elif args.command=='google-drive':
            old=config.load()
            mode='both' if 'plugin' in old.get('features',[]) or old.get('extensionId') else 'google-drive'
            setup(argparse.Namespace(rclone=None,rclone_config=None,remote=None,destination=None,extension_id=None,google_drive_remote=None,non_interactive=False,mode=mode))
        elif args.command=='uninstall':
            if not args.yes and prompt('注销本项目连接和命令入口？配置与历史保留（yes/no）','no')!='yes':return 0
            from .install import uninstall
            print(uninstall())
        return 0
    except (ValueError,OSError,subprocess.TimeoutExpired,EOFError) as error:
        print('未完成：'+(str(error) if isinstance(error,ValueError) else '本地配置或连接不可用，请运行 doctor 检查。'),file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('\n已退出配置；不会自动开始传输。',file=sys.stderr);return 130
