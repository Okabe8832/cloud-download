"""Install owned runtime only; keep credentials and task history intact."""
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
import uuid
from . import __version__, platforms
from .config import BASE, HOST_NAME, validate_settings, control_lock

HOSTS = platforms.host_directory(BASE)
BIN = platforms.bin_directory(BASE)

def assert_idle(base):
    for path in (base / 'tasks').glob('*/status.json'):
        state = json.loads(path.read_text(encoding='utf-8'))
        if state.get('status') in ('queued', 'running', 'verifying', 'cancelling'):
            raise ValueError('有未结束的任务，请等待完成或取消后再配置、升级或卸载。')

def replace_file(path, data, mode):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.'+path.name, dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as output:
            output.write(data);output.flush();os.fsync(output.fileno())
        os.chmod(temporary,mode)
        os.replace(temporary,path)
    finally:
        Path(temporary).unlink(missing_ok=True)

def commit_files(changes, finalize=None):
    """Rollback ordinary write errors or Ctrl-C; not a power-loss transaction."""
    originals=[]
    for path,_,_ in changes:
        if path.is_symlink():
            raise ValueError(f'安装目标为符号链接，请先核对：{path}')
        if path.exists() and not path.is_file():
            raise ValueError(f'安装目标不是普通文件：{path}')
        originals.append((path,path.read_bytes() if path.exists() else None,path.stat().st_mode & 0o777 if path.exists() else 0o600))
    touched=[]
    try:
        for i,(path,data,mode) in enumerate(changes):
            touched.append(i)
            replace_file(path,data,mode)
        if finalize:finalize()
    except BaseException:
        failed=[]
        for i in reversed(touched):
            try:replace_file(*originals[i])
            except OSError:failed.append(str(originals[i][0]))
        if failed:
            raise ValueError('安装回滚未能恢复以下文件，请核对权限：'+', '.join(failed))
        raise

def encoded(value):
    return json.dumps(value,ensure_ascii=False,indent=2).encode()

def install(cfg, base=BASE, hosts=HOSTS, binary_dir=BIN):
    cfg = validate_settings(cfg)
    with control_lock(base):
        assert_idle(base)
        launcher=base/platforms.launcher_name()
        command=binary_dir/platforms.command_name()
        manifest=hosts/(HOST_NAME+'.json')
        existing=base/'settings.json'
        # Check ownership before changing settings, backups or any entry point.
        for path in (launcher,command,manifest,existing,base/'settings.previous.json'):
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f'安装目标不是普通文件，请先核对：{path}')
        if command.exists() and 'cloud-download managed launcher' not in command.read_text(encoding='utf-8'):
            raise ValueError(f'{command} 已存在且不是本项目安装的文件。')
        if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')).get('path')!=str(launcher):
            raise ValueError('发现其他安装位置的同名 Native Host，请先核对。')
        if platforms.WINDOWS:
            from . import windows_registry as registry
            registered=registry.read()
            if registered and os.path.normcase(registered)!=os.path.normcase(str(manifest)):
                raise ValueError('同名 Chrome 注册表项属于其他安装位置，请先核对。')
        base.chmod(0o700)
        release=base/'versions'/(__version__+'-'+uuid.uuid4().hex[:8])
        release.mkdir(parents=True,mode=0o700)
        try:
            shutil.copytree(Path(__file__).parent,release/'cloud_download',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            (release/'entry.py').write_text('import sys\nmode = sys.argv.pop(1)\nif mode == "native":\n    from cloud_download.bridge import main\nelse:\n    from cloud_download.cli import main\nraise SystemExit(main())\n', encoding='utf-8')
            cfg={**cfg,'version':__version__,'runtime':str(release),'python':sys.executable}
            plugin='plugin' in cfg['features']
            changes=[]
            if existing.exists():changes.append((base/'settings.previous.json',existing.read_bytes(),0o600))
            changes.extend([
                (existing,encoded(cfg),0o600),
                (launcher,platforms.launcher_script(release/'entry.py','native').encode('utf-8') if plugin else None,0o700),
                (command,platforms.launcher_script(release/'entry.py','cli').encode('utf-8'),0o700),
                (manifest,encoded({'name':HOST_NAME,'description':'Cloud Download','type':'stdio','path':str(launcher),'allowed_origins':[f"chrome-extension://{cfg['extensionId']}/"]}) if plugin else None,0o600)
            ])
            commit_files(changes,(lambda:registry.change(str(manifest) if plugin else None)) if platforms.WINDOWS else None)
        except BaseException:
            # If rollback itself failed, keep the runtime that an entry may use.
            active_reference=any(p.is_file() and str(release).replace('%','%%') in p.read_text(encoding='utf-8') for p in (launcher,command))
            if existing.is_file():
                try:active_reference=active_reference or json.loads(existing.read_text(encoding='utf-8')).get('runtime')==str(release)
                except ValueError:active_reference=True
            if not active_reference:shutil.rmtree(release)
            raise
        return cfg

def uninstall(base=BASE, hosts=HOSTS, binary_dir=BIN):
    with control_lock(base):
        assert_idle(base)
        manifest=hosts/(HOST_NAME+'.json')
        command=binary_dir/platforms.command_name()
        changes=[]
        if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')).get('path')==str(base/platforms.launcher_name()):
            changes.append((manifest,None,0o600))
        if command.exists() and 'cloud-download managed launcher' in command.read_text(encoding='utf-8'):
            changes.append((command,None,0o700))
        changes.append((base/platforms.launcher_name(),None,0o700))
        finalize=None
        if platforms.WINDOWS:
            from . import windows_registry as registry
            if registry.read()==str(manifest):finalize=lambda:registry.change(None)
        commit_files(changes,finalize)
        return '已注销浏览器连接和命令入口；保留配置、任务记录及程序副本。未修改 rclone 或云盘文件。'
