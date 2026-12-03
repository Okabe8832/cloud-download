"""User-facing export flow; no JSON editing required."""
import copy
import json
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import uuid
from . import config, outbound

def ask(text,default=''):
    value=input(text+(f' [{default}]' if default else '')+': ').strip()
    return value or default

def parse_ssh(text):
    parts=shlex.split(text)
    if not parts or parts.pop(0)!='ssh':raise ValueError('请填写 ssh 用户@主机，可包含 -p 端口和 -i 密钥路径。')
    result={'port':22};destination=None
    while parts:
        item=parts.pop(0)
        if item in ('-p','-i'):
            if not parts:raise ValueError('SSH 参数缺少值。')
            value=parts.pop(0)
            if item=='-p':result['port']=int(value)
            else:result['keyFile']=str(Path(value).expanduser())
        elif item.startswith('-') or destination is not None:
            raise ValueError('此处仅解析直连 SSH，不执行命令；跳板机或其他参数请先单独配置。')
        else:destination=item
    if not destination or destination.count('@')!=1:raise ValueError('请明确填写 SSH 用户@主机，暂不展开 SSH 别名。')
    result['user'],result['host']=destination.split('@')
    return result

def listing(cfg,env,path,dirs_only=False):
    args=outbound.base_command(cfg)+['lsjson',path,'--max-depth','1']
    if dirs_only:args.append('--dirs-only')
    result=subprocess.run(args,env=env,capture_output=True,text=True,encoding='utf-8',timeout=75)
    if result.returncode:raise ValueError('无法浏览该目录，请核对连接、指纹和权限。')
    rows=json.loads(result.stdout)
    return sorted(rows,key=lambda v:(not v.get('IsDir',False),v['Name']))

def browse(cfg,env,start,dirs_only=False):
    current=start.rstrip('/')+'/'
    while True:
        rows=listing(cfg,env,current,dirs_only)
        print('\n当前位置：'+current)
        print('  0. 选择当前目录\n  u. 上一级')
        for i,row in enumerate(rows,1):print(f"  {i}. {row['Name']}{'/' if row.get('IsDir') else ''}")
        choice=ask('选择编号','0')
        if choice=='0':return current,'directory'
        if choice=='u':
            remote,path=current.split(':',1)
            current=remote+':'+str(PurePosixPath(path.rstrip('/')).parent).rstrip('/')+'/'
        elif choice.isdigit() and 1<=int(choice)<=len(rows):
            row=rows[int(choice)-1]
            # Remote filenames are data, never commands or arbitrary paths.
            name=row['Name']
            if '/' in name or '\\' in name or name in ('.','..'):raise ValueError('目录返回了异常文件名。')
            if row.get('IsDir'):current+=name+'/'
            elif not dirs_only:return current+name,'file'
        else:print('请输入列表中的编号。')

def wizard():
    cfg=config.load();p=copy.deepcopy(outbound.TEMPLATE)
    print('\n迁出到工作站：选择数据 → 选择保存位置 → 确认 → 传输 → 检查交付')
    online=ask('1.连接并选择文件  2.先离线准备方案','2')=='1'
    p['name']=ask('工作站/方案名称','lab-workstation')
    text=ask('粘贴常用 SSH 命令；留空则逐项填写')
    if text:p['target'].update(parse_ssh(text))
    else:
        p['target']['host']=ask('工作站 IP 或主机名','workstation.invalid' if not online else '')
        p['target']['port']=int(ask('SSH 端口','22'))
        p['target']['user']=ask('SSH 用户名','CHANGE_ME' if not online else '')
    print('已有 SSH 窗口可以保留；本脚本会另外建立 SFTP 连接。')
    auth=ask('认证方式：1.SSH agent  2.私钥文件  3.本次输入密码','1')
    if auth not in ('1','2','3'):raise ValueError('请选择支持的认证方式。')
    p['target']['auth']={'1':'agent','2':'key','3':'password'}[auth]
    if auth=='2':p['target']['keyFile']=ask('私钥文件路径',p['target'].get('keyFile') or '~/.ssh/id_ed25519')
    elif auth=='3':p['target']['keyFile']=None
    p['target']['knownHostsFile']=ask('已核对指纹的 known_hosts 文件','~/.ssh/known_hosts')
    p['target']['directory']='/pending-selection'
    env=None
    if online:
        from .cli import discover_rclone,discover_config,invoke
        cfg['rclone']=discover_rclone(cfg.get('rclone'))
        cfg['rcloneConfig']=cfg.get('rcloneConfig') or discover_config(cfg['rclone'])
        names=invoke(cfg['rclone'],['listremotes'],cfg['rcloneConfig']).splitlines()
        print('已有云盘连接：'+', '.join(names))
        remote=ask('选择来源连接名称',cfg.get('remote','')).rstrip(':')
        if remote+':' not in names:raise ValueError('来源连接不存在。')
        p['source']=remote+':/'
        p=outbound.validate(p);outbound.readiness(p,cfg)
        env=outbound.auth_environment(p,cfg)
        p['source'],p['sourceKind']=browse(cfg,env,p['source'])
        print('选择工作站接收目录（目录迁出复制里面的内容，保留其相对结构）。')
        start=ask('工作站目录浏览起点','/')
        outbound.clean_path(start,True)
        selected,_=browse(cfg,env,outbound.REMOTE+':'+start,True)
        p['target']['directory']=selected.split(':',1)[1]
    else:
        p['source']=ask('云盘来源路径',cfg.get('destination') or 'my_cloud:/datasets/')
        choice=ask('数据类型：1.文件夹  2.单文件','1')
        if choice not in ('1','2'):raise ValueError('请选择文件夹或单文件。')
        p['sourceKind']='directory' if choice=='1' else 'file'
        p['target']['directory']=ask('工作站保存目录','/data/CHANGE_ME')
    print('迁出方式：SFTP（SSH 加密传输），复制并保留云盘源文件。')
    print('文件格式：保持原格式和相对目录结构；ZIP 等压缩包保持压缩，不自动解压、打包或转换。')
    if ask('是否按上述方式保存方案？输入 yes 继续','no')!='yes':
        print('已退出，没有开始迁出。');return 0
    p=outbound.validate(p)
    result=outbound.plan(p)
    print('\n来源：'+result['source']+'\n目标：'+result['user']+'@'+result['workstation']+':'+result['destination'])
    stored=config.BASE/'outbound-profiles'/(str(uuid.uuid4())+'.outbound.local.json')
    config.atomic_json(stored,p)
    print('方案已保存到本机：'+str(stored))
    if not online:
        print('当前为离线准备，没有连接工作站、没有传输。交付时可运行 outbound run --profile 指向此文件。');return 0
    action=ask('1.只做在线模拟  2.确认开始迁出  3.仅保存方案','3')
    if action=='1':return outbound.run(p,cfg,dry_run=True,session_env=env)
    if action=='2':
        return outbound.run(p,cfg,session_env=env)
    # Distinguish simulation from a saved plan without asking for credentials again.
    print('可用 outbound run --profile 配置路径 --dry-run 单独运行在线模拟。当前未开始传输。')
    return 0
