"""Cloud-to-workstation export through SFTP. No full-file local staging."""
import argparse
import getpass
import copy
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import threading
import time
import uuid
from . import config
from .bridge import stats_fields

REMOTE='cd_export_target'
PREFIX='RCLONE_CONFIG_CD_EXPORT_TARGET_'
TEMPLATE={
    'schemaVersion':1,'name':'lab-workstation','source':'my_cloud:/datasets/',
    'sourceKind':'directory',
    'target':{'host':'workstation.invalid','port':22,'user':'CHANGE_ME','directory':'/data/CHANGE_ME',
              'knownHostsFile':'~/.ssh/known_hosts','auth':'agent','keyFile':None}
}

class ExportError(ValueError):pass

def clean_path(value, absolute=False):
    if not isinstance(value,str) or not value or any(ord(c)<32 for c in value) or '\\' in value:
        raise ExportError('文件路径无效。')
    if absolute and not value.startswith('/'):
        raise ExportError('工作站目录需要填写 SFTP 可见的绝对路径。')
    if any(part in ('.','..') for part in value.split('/')):
        raise ExportError('路径不能含 . 或 .. 路径段。')
    return value

def validate(profile):
    p=copy.deepcopy(profile)
    if p.get('schemaVersion')!=1:raise ExportError('迁出配置版本不支持。')
    if not isinstance(p.get('name'),str) or not re.fullmatch(r'[\w .-]{1,80}',p['name']):raise ExportError('配置名称无效。')
    source=p.get('source','')
    if not isinstance(source,str) or not re.fullmatch(r'[\w][\w .-]*:/[^\x00-\x1f\\]*',source):
        raise ExportError('来源必须是已有 rclone 连接，例如 my_cloud:/datasets/。')
    if source.split(':',1)[0].lower()==REMOTE:raise ExportError('来源连接名称与内部 SFTP 连接冲突。')
    clean_path(source.split(':',1)[1],True)
    if p.get('sourceKind') not in ('file','directory'):raise ExportError('sourceKind 只能是 file 或 directory。')
    if p['sourceKind']=='file' and (source.endswith('/') or not PurePosixPath(source.split(':',1)[1]).name):
        raise ExportError('单文件来源需要完整文件名。')
    t=p.get('target')
    if not isinstance(t,dict):raise ExportError('缺少工作站配置。')
    if not isinstance(t.get('host'),str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.:-]*',t['host']):raise ExportError('工作站 host 需要 IP 或主机名，不含用户名或 URL。')
    if type(t.get('port')) is not int or not 1<=t['port']<=65535:raise ExportError('SSH 端口必须为 1–65535。')
    if not isinstance(t.get('user'),str) or not re.fullmatch(r'[\w][\w.@-]*',t['user']):raise ExportError('SSH 用户名无效。')
    clean_path(t.get('directory'),True)
    if t['directory'].strip('/')=='':raise ExportError('请选择工作站的具体保存目录，不使用 / 根目录。')
    t['directory']=t['directory'].rstrip('/')
    if t.get('auth') not in ('agent','key','password'):raise ExportError('auth 请选择 agent、key 或 password。')
    for field in ('knownHostsFile','keyFile'):
        value=t.get(field)
        if field=='keyFile' and value is None and t['auth'] in ('agent','password'):continue
        if not isinstance(value,str) or not value.strip() or value.lower()=='none':raise ExportError(f'{field} 需要有效文件路径。')
        clean_path(value)
        expanded=Path(value).expanduser()
        if not expanded.is_absolute():raise ExportError(f'{field} 必须为绝对路径或 ~/ 路径。')
        t[field]=str(expanded)
    if any(k.lower() in ('password','pass','key_pem','token') for k in t):
        raise ExportError('配置中不要保存密码或私钥内容；密码仅在运行时输入，或使用 SSH agent / 私钥文件路径。')
    return p

def load_profile(path):
    try:return validate(json.loads(Path(path).read_text(encoding='utf-8')))
    except (TypeError,AttributeError) as error:raise ExportError('迁出配置格式无效。') from error

def target_for(p):
    root=REMOTE+':'+p['target']['directory']
    if p['sourceKind']=='file':return root+'/'+PurePosixPath(p['source'].split(':',1)[1]).name
    return root+'/'

def plan(p):
    return {'name':p['name'],'source':p['source'],'sourceKind':p['sourceKind'],
            'workstation':p['target']['host'],'user':p['target']['user'],'port':p['target']['port'],
            'destination':target_for(p).split(':',1)[1],
            'operation':'copyto' if p['sourceKind']=='file' else 'copy',
            'sourceDeleted':False,'overwriteDifferentFiles':False,'localFileStaging':False,
            'verification':'size-only','networkUsed':False,'transport':'sftp','format':'original',
            'note':'目录迁出复制目录内的内容；rclone 不完整落盘，CloudDrive2 自身缓存仍需实测。'}

def environment(p, original=None):
    env=dict(os.environ if original is None else original)
    for key in list(env):
        if key.upper().startswith(PREFIX) or key.upper().startswith('RCLONE_SFTP_'):del env[key]
    t=p['target']
    fields={'TYPE':'sftp','HOST':t['host'],'PORT':str(t['port']),'USER':t['user'],
            'KNOWN_HOSTS_FILE':t['knownHostsFile'],'KEY_USE_AGENT':'true' if t['auth']=='agent' else 'false',
            'DISABLE_HASHCHECK':'true','USE_INSECURE_CIPHER':'false'}
    if t.get('keyFile'):fields['KEY_FILE']=t['keyFile']
    env.update({PREFIX+k:v for k,v in fields.items()})
    return env

def auth_environment(p,cfg):
    env=environment(p)
    if p['target']['auth']=='password':
        secret=getpass.getpass('工作站 SSH 密码（不显示、不保存）：')
        if not secret or '\n' in secret or '\r' in secret:raise ExportError('密码为空或含换行，无法使用。')
        result=subprocess.run([cfg['rclone'],'obscure','-'],input=secret+'\n',capture_output=True,text=True,encoding='utf-8',timeout=10)
        secret=None
        if result.returncode or not result.stdout.strip():raise ExportError('无法准备本次认证。')
        env[PREFIX+'PASS']=result.stdout.strip()
    return env

def readiness(p,cfg):
    t=p['target']
    if 'CHANGE_ME' in json.dumps(p) or t['host'].endswith('.invalid'):raise ExportError('请先填写工作站参数；模板可离线预览，不能直接执行。')
    if not Path(t['knownHostsFile']).is_file():raise ExportError('找不到 known_hosts 文件。请先向管理员核对主机指纹并完成可信 SSH 连接。')
    if t['auth']=='key' and not Path(t['keyFile']).is_file():raise ExportError('找不到 SSH 私钥文件。')
    if not Path(cfg.get('rclone','')).is_file() or not Path(cfg.get('rcloneConfig','')).is_file():
        raise ExportError('请先完成项目配置，或用 --rclone / --rclone-config 指定现有环境。')
    # Discover stored remotes BEFORE adding our transient environment remote.
    discovery_env={k:v for k,v in os.environ.items() if not k.upper().startswith(PREFIX)}
    result=subprocess.run([cfg['rclone'],'--config',cfg['rcloneConfig'],'listremotes'],env=discovery_env,capture_output=True,text=True,encoding='utf-8',timeout=15)
    if result.returncode:raise ExportError('无法读取 rclone 连接列表。')
    # Avoid falling back to unexpected options in a same-named file remote.
    if REMOTE+':' in result.stdout.splitlines():raise ExportError('rclone 中已存在内部保留名称 cd_export_target，请先改名该连接。')

def base_command(cfg):
    return [cfg['rclone'],'--config',cfg['rcloneConfig'],'--contimeout','10s','--timeout','60s',
            '--retries','1','--low-level-retries','1']

def copy_command(p,cfg,dry_run=False):
    command=base_command(cfg)+[plan(p)['operation'],p['source'],target_for(p),
        '--immutable','--transfers','1','--checkers','2','--buffer-size','8M','--multi-thread-streams','0',
        '--use-json-log','--stats','1s','--stats-log-level','NOTICE']
    if dry_run:command.append('--dry-run')
    return command

def stat(cfg,env,path):
    result=subprocess.run(base_command(cfg)+['lsjson',path,'--stat'],env=env,capture_output=True,text=True,encoding='utf-8',timeout=75)
    if result.returncode:raise ExportError('无法读取来源或工作站路径，请检查网络、主机指纹、授权和目录。')
    try:return json.loads(result.stdout)
    except ValueError as error:raise ExportError('rclone 返回的文件信息无效。') from error

def check(p,cfg,env):
    source=stat(cfg,env,p['source'])
    if bool(source.get('IsDir'))!=(p['sourceKind']=='directory'):raise ExportError('来源类型与 sourceKind 不一致。')
    target=stat(cfg,env,REMOTE+':'+p['target']['directory'])
    if not target.get('IsDir'):raise ExportError('工作站保存路径不是目录。')
    return source

def execute(command,env,status_path,update):
    process=subprocess.Popen(command,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    stop=threading.Event()
    cancel_path=status_path.parent/'cancel.requested'
    def watch():
        while not stop.wait(0.2):
            if cancel_path.exists() and process.poll() is None:
                process.terminate()
                try:process.wait(timeout=3)
                except subprocess.TimeoutExpired:process.kill()
                return
    watcher=threading.Thread(target=watch,daemon=True);watcher.start()
    try:
        for line in process.stderr:
            fields=stats_fields(line)
            if fields:
                update(**fields)
                print(f"已传输 {fields.get('rcloneBytes',0)/1048576:.1f} MiB · {fields.get('speedBytesPerSecond',0)/1048576:.1f} MiB/s",flush=True)
        code=process.wait()
        if cancel_path.exists():raise KeyboardInterrupt()
        if code:raise ExportError('rclone 迁出未完成。可能是连接中断、空间/权限不足或目标同名文件冲突；未自动重试。')
    except BaseException:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        raise
    finally:
        stop.set();watcher.join(timeout=4)
        close=getattr(process.stderr,'close',None)
        if close:close()

def run(p,cfg,dry_run=False,session_env=None):
    readiness(p,cfg);env=session_env if session_env is not None else auth_environment(p,cfg)
    task_id=str(uuid.uuid4());directory=config.BASE/'tasks'/task_id
    state={'taskId':task_id,'type':'outbound','status':'queued','pid':os.getpid(),'source':p['source'],
           'target':plan(p)['destination'],'profile':p['name'],'startedAt':time.time(),'dryRun':dry_run}
    def update(**fields):
        state.update(fields,updatedAt=time.time());config.atomic_json(directory/'status.json',state)
    with config.control_lock():directory.mkdir(parents=True,mode=0o700);update(message='准备迁出')
    print('任务 ID：'+task_id,flush=True)
    def active():
        if (directory/'cancel.requested').exists():raise KeyboardInterrupt()
    try:
        active();update(stage='checking',message='检查来源和工作站（只读）')
        source=check(p,cfg,env);active()
        update(status='running',stage='preview' if dry_run else 'transferring',message='在线模拟迁出' if dry_run else '正在迁出至工作站')
        execute(copy_command(p,cfg,dry_run),env,directory/'status.json',update);active()
        if not dry_run:
            update(status='verifying',stage='verifying',message='核对目标文件大小')
            if p['sourceKind']=='file':
                dest=stat(cfg,env,target_for(p))
                if dest.get('IsDir') or type(source.get('Size')) is not int or source['Size']<0 or dest.get('Size')!=source['Size']:
                    raise ExportError('工作站目标文件大小核对失败。')
            else:
                execute(base_command(cfg)+['check',p['source'],target_for(p),'--one-way','--size-only','--use-json-log','--stats','1s','--stats-log-level','NOTICE'],env,directory/'status.json',update)
        active();update(status='completed',stage='completed',message='在线模拟完成，没有复制文件' if dry_run else '迁出完成，工作站文件大小校验通过（不是内容哈希校验）')
        write_delivery(directory,p,state)
        print(state['message']);print('服务器保存位置：'+state['target']);print('交付检查报告：'+str(directory/'delivery.json'));return 0
    except KeyboardInterrupt:
        update(status='cancelled',stage='cancelled',message='迁出已取消；工作站可能保留部分文件，云盘源文件保留')
        write_delivery(directory,p,state)
        print(state['message']);return 130
    except Exception as error:
        update(status='failed',stage='failed',message=str(error) if isinstance(error,ExportError) else '迁出过程异常，请检查连接与本机环境')
        write_delivery(directory,p,state)
        print(state['message'],file=sys.stderr);return 1

def write_delivery(directory,p,state):
    success=state['status']=='completed' and not state.get('dryRun')
    report={'taskId':state['taskId'],'status':state['status'],'dryRun':state.get('dryRun',False),
      'source':p['source'],'sourceKind':p['sourceKind'],'host':p['target']['host'],
      'serverLocation':plan(p)['destination'],'transport':'sftp','format':'original',
      'sourceRetained':True,'sizeCheckPassed':success,'contentHashChecked':False,
      'userConfirmedOnServer':False,'message':state.get('message',''),
      'nextStep':'请在目标服务器查看上述保存位置，确认文件可用。' if success else '尚未交付成功；请核对错误或模拟结果。'}
    config.atomic_json(directory/'delivery.json',report)

def add_parser(sub):
    parser=sub.add_parser('outbound',help='迁出：云盘 → SSH/SFTP 工作站')
    actions=parser.add_subparsers(dest='outbound_action')
    actions.add_parser('wizard',help='交互选择迁出数据、工作站和保存方式')
    actions.add_parser('template',help='生成无凭据配置模板').add_argument('--output',required=True)
    for name in ('plan','check','run'):
        cmd=actions.add_parser(name)
        cmd.add_argument('--profile',required=True)
        if name!='plan':
            cmd.add_argument('--rclone');cmd.add_argument('--rclone-config')
        if name=='run':cmd.add_argument('--dry-run',action='store_true',help='连接两端但不复制；不同于离线 plan')

def main(args):
    if args.outbound_action in (None,'wizard'):
        from .outbound_wizard import wizard
        return wizard()
    if args.outbound_action=='template':
        output=Path(args.output).expanduser()
        if output.exists():raise ExportError('模板输出文件已经存在，不覆盖。')
        config.atomic_json(output,TEMPLATE);print('模板已生成：'+str(output));return 0
    p=load_profile(args.profile)
    if args.outbound_action=='plan':
        print(json.dumps(plan(p),ensure_ascii=False,indent=2));return 0
    cfg=config.load()
    if args.rclone:cfg['rclone']=str(Path(args.rclone).expanduser().resolve())
    if args.rclone_config:cfg['rcloneConfig']=str(Path(args.rclone_config).expanduser().resolve())
    readiness(p,cfg)
    if args.outbound_action=='check':
        check(p,cfg,auth_environment(p,cfg));print('两端路径可读取、主机校验通过；尚未验证写权限、空间或传输速度。');return 0
    return run(p,cfg,args.dry_run)
