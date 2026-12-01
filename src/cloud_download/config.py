"""Local settings and target validation. Never read or export rclone secrets."""
import json
import os
from pathlib import Path
import re
import tempfile
from contextlib import contextmanager
from . import platforms
import time

HOST_NAME = 'com.rclone.cloud_download'
BASE = Path(os.environ.get('CLOUD_DOWNLOAD_HOME', platforms.data_root())).expanduser()

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(value, output, ensure_ascii=False, indent=2)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)

def load(base=BASE):
    path = base / 'settings.json'
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))

def destination(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w][\w .-]*:/[^\x00-\x1f\\]*', value):
        raise ValueError('保存位置格式应为 remote:/目录/。')
    remote, path = value.split(':', 1)
    components = [p for p in path.split('/') if p]
    if any(p in ('.', '..') for p in components):
        raise ValueError('保存目录不能含 . 或 .. 路径段。')
    return remote + ':/' + ('/'.join(components) + '/' if components else '')

def validate_settings(cfg):
    features = cfg.get('features', ['plugin'])
    if not isinstance(features, list) or not features or not set(features) <= {'plugin','google-drive'}:
        raise ValueError('请选择 Google Drive、插件或两者。')
    if 'plugin' in features and not re.fullmatch('[a-p]{32}', cfg.get('extensionId', '')):
        raise ValueError('请输入 Chrome 扩展卡片上的 32 位 ID。')
    for field in ('rclone', 'rcloneConfig'):
        if not Path(cfg.get(field, '')).is_absolute():
            raise ValueError(f'{field} 必须是绝对路径。')
    target = destination(cfg.get('destination'))
    if cfg.get('remote') != target.split(':', 1)[0]:
        raise ValueError('连接名称和保存目录不一致。')
    if 'google-drive' in features and not re.fullmatch(r'[\w][\w .-]*', cfg.get('googleDriveRemote','')):
        raise ValueError('请配置 Google Drive 来源连接。')
    return {**cfg, 'features': features, 'destination': target, 'schemaVersion': 2}

def allowed_target(value, cfg):
    target = destination(value)
    base = destination(cfg.get('destination'))
    if not target.startswith(base):
        raise ValueError('保存目录超出安装向导配置的范围。请运行 configure 修改保存位置。')
    return target

@contextmanager
def control_lock(base=BASE):
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = base / '.control.lock'
    with open(path, 'a+b') as lock:
        os.chmod(path, 0o600)
        if platforms.WINDOWS:
            import msvcrt
            if path.stat().st_size==0:lock.write(b'0');lock.flush()
            lock.seek(0)
            deadline=time.monotonic()+30
            while True:
                try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);break
                except OSError as error:
                    if error.errno not in (11,13,36) or time.monotonic()>deadline:raise
                    time.sleep(0.1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if platforms.WINDOWS:
                lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(lock, fcntl.LOCK_UN)
