"""First-run preparation; external installation requires an explicit menu choice."""
from pathlib import Path
import shutil
import subprocess
import webbrowser
from . import platforms

RCLONE_URL='https://rclone.org/install/'
CLOUDDRIVE_URL='https://www.clouddrive2.com/download.html'
PYTHON_URL='https://www.python.org/downloads/macos/'

def prepare_rclone(discover, prompt, candidate=None):
    while True:
        try:
            return discover(candidate)
        except ValueError:
            print('\n尚未找到 rclone。已有安装可填写其路径；没有安装可选择以下方式。')
        brew=shutil.which('brew')
        print('  1. 打开 rclone 官方安装说明，安装后返回')
        if brew: print('  2. 使用现有 Homebrew 安装 rclone（将执行 brew install rclone）')
        print('  3. 填写已安装 rclone 的路径\n  4. 安装完成，重新检测\n  q. 退出，稍后继续')
        answer=prompt('请选择','1')
        if answer=='q': raise ValueError('已退出安装向导；准备好依赖后重新运行 setup。')
        if answer=='1':
            print(RCLONE_URL)
            webbrowser.open(RCLONE_URL)
            prompt('安装完成后按回车继续')
            candidate=None
        elif answer=='2' and brew:
            if prompt('确认执行 brew install rclone？输入 yes 继续','no')=='yes':
                result=subprocess.run([brew,'install','rclone'])
                if result.returncode: print('安装没有完成，可选择官方说明或手动指定路径。')
            candidate=None
        elif answer=='3': candidate=str(Path(prompt('rclone 可执行文件路径')).expanduser())
        elif answer=='4': candidate=None

def cloud_apps():
    if platforms.SYSTEM != 'Darwin':return []
    return [path for root in (Path('/Applications'),Path.home()/'Applications')
            for name in ('CloudDrive.app','CloudDrive2.app') if (path:=root/name).exists()]

def prepare_clouddrive(prompt):
    while True:
        apps=cloud_apps()
        print('\nCloudDrive2：'+('检测到 '+str(apps[0]) if apps else '未检测到本机应用'))
        print('  1. 下载或安装 CloudDrive2（打开官方网站）')
        if platforms.SYSTEM=='Linux':print('Linux 请按官网安装核心服务或 Docker；也可以连接其他设备上的 WebDAV。')
        if apps: print('  2. 打开已有 CloudDrive2')
        print('  3. 已准备好 WebDAV 服务（本机或其他设备），继续\n  q. 退出，稍后继续')
        answer=prompt('请选择','3' if apps else '1')
        if answer=='q': raise ValueError('已退出安装向导；准备好 CloudDrive2 后重新运行 setup。')
        if answer=='1':
            print(CLOUDDRIVE_URL)
            webbrowser.open(CLOUDDRIVE_URL)
            prompt('安装完成后按回车返回')
        elif answer=='2' and apps:
            subprocess.run(['open',str(apps[0])],check=False)
        elif answer=='3':
            print('请在 CloudDrive2 中登录、添加目标云盘、开启 WebDAV，并记录服务地址、用户名和密码。')
            print('地址和端口以你的 CloudDrive2 设置为准；云盘授权、扫码和二步验证由你完成。')
            if prompt('WebDAV 已开启并准备好以上信息？输入 yes 继续','no')=='yes': return

def choose_route(prompt, default='plugin'):
    options={'1':['google-drive'],'2':['plugin'],'3':['google-drive','plugin']}
    defaults={'google-drive':'1','plugin':'2','both':'3'}
    print('\n接下来使用哪种入口？\n  1. Google Drive → 目标云盘\n  2. Chrome 网页下载插件\n  3. 两个都配置')
    while True:
        answer=prompt('请选择',defaults.get(default,'2'))
        if answer in options:return options[answer]

def remote_catalog(binary,cfg,invoke):
    import json
    try:
        entries=json.loads(invoke(binary,['listremotes','--json'],cfg))
        if not isinstance(entries,list):raise ValueError('invalid remote list')
        return {item['name']:item['type'] for item in entries if isinstance(item,dict) and 'name' in item and 'type' in item}
    except (ValueError,TypeError):
        # --long is available on older rclone releases. Split at the colon so
        # user-selected names may include spaces or non-ASCII characters.
        entries={}
        for line in invoke(binary,['listremotes','--long'],cfg).splitlines():
            name,sep,info=line.partition(':')
            if sep and info.strip():entries[name]=info.strip().split()[0]
        return entries

def choose_remote(binary,cfg,kind,prompt,invoke,default=None):
    label='WebDAV 目标' if kind=='webdav' else 'Google Drive 来源'
    while True:
        catalog=remote_catalog(binary,cfg,invoke)
        choices=[name for name,remote_type in catalog.items() if remote_type==kind]
        print(f'\n{label}连接：'+(', '.join(choices) or '尚未创建'))
        print('输入已有连接名称，或输入 new 创建。名称由你决定，不要求固定名称。')
        selected=prompt('连接名称',default if default in choices else 'new')
        if selected=='new':
            print(f'\n即将进入 rclone 配置界面：选择 n / New remote → 自己命名 → 类型填写 {kind}。')
            if kind=='webdav':
                print('填写 CloudDrive2 WebDAV 地址；vendor 选 other；用户名和密码与服务设置一致。保存后退出配置界面。')
            else:
                print('按提示填写 Google OAuth 客户端信息，选择浏览器授权；在浏览器完成登录和二步验证。保存后退出。')
                print('配置说明：https://rclone.org/drive/')
            if subprocess.run([binary,'--config',cfg,'config']).returncode:raise ValueError('rclone 配置未完成，可重新进入向导继续。')
            continue
        name=selected[:-1] if selected.endswith(':') else selected
        if name in choices:return name
        print(f'请选择类型为 {kind} 的已有连接。其他类型不会被当作{label}。')
