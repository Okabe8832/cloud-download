#!/usr/bin/env python3
"""Native Messaging host and detached, bounded-memory GitHub transfer worker."""
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import struct
import subprocess
import sys
import time
import threading
import urllib.error
import urllib.parse
import urllib.request

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloud_download import __version__, platforms
from cloud_download import config as app_config

BASE = app_config.BASE
SETTINGS = BASE / 'settings.json'
TASKS = BASE / 'tasks'
MAX_FRAME = 256 * 1024
CHUNK = 256 * 1024


class BridgeError(Exception):
    def __init__(self, message, code='REQUEST_INVALID', hint='请核对设置后重试。'):
        super().__init__(message)
        self.code = code
        self.hint = hint


def stats_fields(line):
    """Keep numeric telemetry only; raw logs can contain source credentials."""
    try:
        event = json.loads(line)
        stats = event.get('stats', {})
        result = {}
        for source, dest in [('bytes','rcloneBytes'), ('speed','speedBytesPerSecond'), ('eta','etaSeconds'), ('errors','rcloneErrors')]:
            value = stats.get(source)
            if isinstance(value, (float, int)) and value >= 0:
                result[dest] = value
        return result
    except (ValueError, TypeError, AttributeError):
        return {}


def write_json(path, data):
    app_config.atomic_json(path, data)

def settings():
    return json.loads(SETTINGS.read_text(encoding='utf-8'))


def task_dir(task_id):
    if not isinstance(task_id, str) or not re.fullmatch(r'[a-f0-9-]{36}', task_id):
        raise BridgeError('任务 ID 无效。')
    return TASKS / task_id


def validate_url(url):
    if not isinstance(url, str) or len(url) > 24000 or any(ord(c) < 32 for c in url):
        raise BridgeError('下载地址无效。')
    parsed = urllib.parse.urlsplit(url)
    try:
        port = parsed.port
    except ValueError:
        raise BridgeError('下载地址端口无效。')
    if parsed.scheme != 'https' or parsed.username or parsed.password or port not in (None, 443):
        raise BridgeError('第一版仅支持 GitHub 的 HTTPS 公开文件下载。')
    host = parsed.hostname
    valid = host in ('codeload.github.com', 'raw.githubusercontent.com',
                     'release-assets.githubusercontent.com', 'objects.githubusercontent.com')
    if host == 'github.com':
        valid = bool(re.match(r'^/[^/]+/[^/]+/(releases/download/|archive/)', parsed.path))
    if not valid:
        raise BridgeError('第一版仅接管 GitHub 公开仓库归档、Release 附件和 raw 文件；其他来源待适配。')
    return url


def validate_task(task):
    if not isinstance(task, dict):
        raise BridgeError('任务格式无效。')
    task_dir(task.get('taskId'))
    validate_url(task.get('url'))
    name = task.get('filename', '')
    if not isinstance(name, str) or not name or name in ('.', '..') or len(name.encode()) > 180 or re.search(r'[/\\\x00-\x1f]', name):
        raise BridgeError('文件名无效或过长。')
    try:
        dest = app_config.allowed_target(task.get('destination', ''), settings())
    except ValueError as error:
        raise BridgeError(str(error), 'DESTINATION_INVALID', '请在 configure 中选择目录，再回插件检查连接。')
    return {'taskId': task['taskId'], 'url': task['url'], 'filename': name,
            'totalBytes': task.get('totalBytes', -1),
            'destination': dest}


def rclone(args, timeout=8):
    cfg = settings()
    try:
        return subprocess.run([cfg['rclone'], '--config', cfg['rcloneConfig'], *args,
            '--contimeout', '3s', '--timeout', '5s', '--retries', '1', '--low-level-retries', '1'],
            capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise BridgeError('rclone 未能执行或连接超时，请检查 CloudDrive2。')


def read_status(task_id):
    path = task_dir(task_id) / 'status.json'
    if not path.exists():
        return {'protocol': 2, 'taskId': task_id, 'status': 'unknown', 'message': '没有找到后端任务，不会自动重新提交。'}
    result = json.loads(path.read_text(encoding='utf-8'))
    if result['status'] in ('queued', 'running', 'verifying') and result.get('pid'):
        if not platforms.process_alive(result['pid']):
            result.update(status='failed', message='任务进程已退出，未确认完成。请检查目标临时文件。', errorCode='WORKER_EXITED', hint='核对远端临时文件，再重新发起网页下载。')
            write_json(path,result)
    if result['status'] == 'queued' and not result.get('pid') and time.time()-result.get('updatedAt',time.time())>60:
        result.update(status='failed', errorCode='WORKER_NOT_STARTED', message='传输进程未能启动。')
        write_json(path,result)
    if (path.parent / 'cancel.requested').exists() and result['status'] in ('queued','running','verifying'):
        result = {**result,'status':'cancelling','message':'正在停止传输，原浏览器下载保持不变。'}
    return result


def cancel_task(task_id):
    with app_config.control_lock(BASE):
        state=read_status(task_id)
        if state['status'] not in ('queued','running','verifying','cancelling'):
            return state
        (task_dir(task_id)/'cancel.requested').touch(mode=0o600)
        return {**state,'status':'cancelling','message':'已请求取消后台传输；临时文件可能保留。'}


def handle(message):
    if isinstance(message,dict) and message.get('type')=='cancel' and message.get('protocol')==2:
        return cancel_task(message.get('taskId'))
    if isinstance(message,dict) and message.get('type')=='submit':
        with app_config.control_lock(BASE):
            return _handle(message)
    return _handle(message)


def _handle(message):
    if not isinstance(message, dict) or message.get('protocol') != 2:
        raise BridgeError('插件与本地程序接口不匹配，请升级后重试。')
    kind = message.get('type')
    if kind == 'ping':
        cfg = settings()
        try:
            target = app_config.destination(cfg.get('destination'))
        except ValueError:
            raise BridgeError('请运行 cloud-download setup 完成本地配置。')
        result = rclone(['lsf', target, '--dirs-only', '--max-depth', '1'], timeout=6)
        if result.returncode:
            raise BridgeError('本地程序已连接，但无法访问配置的保存目录。请启动 CloudDrive2 并开启 WebDAV。')
        return {'protocol': 2, 'status': 'ready', 'message': '本地程序和 WebDAV 已连接。', 'version': __version__, 'destination':target, 'remote':cfg['remote']}
    if kind == 'status':
        return read_status(message.get('taskId'))
    if kind != 'submit':
        raise BridgeError('未知请求类型。')
    task = validate_task(message.get('task'))
    directory = task_dir(task['taskId'])
    try:
        directory.mkdir(mode=0o700, parents=False)
    except FileExistsError:
        return read_status(task['taskId'])
    initial = {'protocol': 2, 'taskId': task['taskId'], 'status': 'queued',
               'bytesRead': 0, 'totalBytes': -1, 'message': '等待读取来源文件。', 'updatedAt': time.time(), 'startedAt':time.time(), 'stage':'queued', 'cloudStatus':'unverified', 'events':[]}
    write_json(directory / 'status.json', initial)
    write_json(directory / 'request.json', task)
    try:
        subprocess.Popen([sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), '--worker', task['taskId']],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, **platforms.detached_options())
    except OSError:
        initial.update(status='failed', message='无法启动传输进程。')
        write_json(directory / 'status.json', initial)
        (directory / 'request.json').unlink(missing_ok=True)
    return initial


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def worker(task_id):
    directory = task_dir(task_id)
    state = read_status(task_id)
    state['pid'] = os.getpid()
    lock = threading.RLock()
    monitor = None
    stop_watcher = threading.Event()
    cancelled = threading.Event()
    def update(**fields):
        with lock:
            if fields.get('stage') and fields['stage'] != state.get('stage'):
                events = state.get('events', [])
                events.append({'time':time.time(), 'stage':fields['stage'], 'message':fields.get('message','')})
                state['events'] = events[-30:]
            state.update(fields, updatedAt=time.time())
            write_json(directory / 'status.json', state)
    def read_stats(pipe):
        for line in pipe:
            fields = stats_fields(line)
            if fields:
                update(**fields)
    process = None
    def ensure_active():
        if cancelled.is_set() or (directory/'cancel.requested').exists():
            raise BridgeError('传输已取消，原浏览器下载保持不变。', 'CANCELLED', '可继续浏览器下载；远端临时文件请按需清理。')
    def watch_cancel():
        while not stop_watcher.wait(0.25):
            if (directory/'cancel.requested').exists():
                cancelled.set()
                current=process
                if current and current.poll() is None:
                    current.terminate()
                    try: current.wait(timeout=2)
                    except subprocess.TimeoutExpired: current.kill()
                return
    watcher=threading.Thread(target=watch_cancel,daemon=True)
    watcher.start()
    try:
        ensure_active()
        request_path = directory / 'request.json'
        task = validate_task(json.loads(request_path.read_text(encoding='utf-8')))
        request_path.unlink()  # Signed URLs are not retained after worker startup.
        update(status='queued', stage='destination_check', message='正在检查目标目录。')
        target_check = rclone(['lsf', task['destination'], '--dirs-only', '--max-depth', '1'])
        if target_check.returncode:
            raise BridgeError('目标目录不可访问。请填写 CloudDrive2 中已有的存储目录。', 'DESTINATION_UNAVAILABLE', '确认 CloudDrive2 正在运行、WebDAV 已开启且目标目录存在。')
        # Unique output names avoid overwriting an existing user file.
        name = Path(task['filename'])
        final = task['destination'] + name.stem + '__' + task_id + name.suffix
        temporary = final + '.uploading'
        ensure_active()
        update(stage='source_connect', target=final, temporaryTarget=temporary, message='正在连接下载来源。')
        # python.org macOS installs may lack their own CA bundle. Use the
        # system's CA file as a verified fallback; never disable TLS checks.
        ca_file = '/etc/ssl/cert.pem' if platforms.SYSTEM=='Darwin' and not ssl.get_default_verify_paths().cafile else None
        context = ssl.create_default_context(cafile=ca_file)
        opener = urllib.request.build_opener(SafeRedirect(), urllib.request.HTTPSHandler(context=context))
        request = urllib.request.Request(task['url'], headers={'User-Agent':'CloudDownload/' + __version__, 'Accept-Encoding':'identity'})
        with opener.open(request, timeout=30) as response:
            ensure_active()
            validate_url(response.url)
            if response.status != 200:
                raise BridgeError('来源未返回完整文件。')
            mime = response.headers.get_content_type()
            if mime in ('text/html', 'application/xhtml+xml', 'application/json'):
                raise BridgeError('来源返回网页或接口响应，未作为文件上传。')
            length = response.headers.get('Content-Length')
            browser_size = task.get('totalBytes', -1)
            if length and length.isascii() and length.isdigit():
                total = int(length)
                size_source = 'response-header'
            elif type(browser_size) is int and 0 < browser_size <= 2**53 - 1:
                total = browser_size
                size_source = 'chrome-download'
            else:
                raise BridgeError('无法确定文件大小：服务器未提供长度，Chrome 也未提供可用大小。', 'SOURCE_SIZE_UNKNOWN', '这不是文件格式错误。请提供下载页面排查；原浏览器下载保留。')
            update(sizeSource=size_source, totalBytes=total)
            cfg = settings()
            process = subprocess.Popen([cfg['rclone'], '--config', cfg['rcloneConfig'],
                'rcat', temporary, '--size', str(total), '--buffer-size', '1M',
                '--streaming-upload-cutoff', '1M', '--contimeout', '10s', '--timeout', '60s',
                '--retries', '1', '--low-level-retries', '1', '--use-json-log', '--stats', '1s', '--stats-log-level', 'NOTICE'],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            update(status='running', stage='streaming', totalBytes=total, message='正在流式读取并交给 rclone；原浏览器下载保持暂停。')
            monitor = threading.Thread(target=read_stats, args=(process.stderr,), daemon=True)
            monitor.start()
            digest = hashlib.sha256()
            last = 0
            count = 0
            while True:
                ensure_active()
                chunk = response.read(CHUNK)
                ensure_active()
                if not chunk:
                    break
                count += len(chunk)
                if count > total:
                    raise BridgeError('来源长度与响应头不一致。', 'SOURCE_SIZE_MISMATCH', '不要使用临时文件，请从网页重新发起下载。')
                process.stdin.write(chunk)
                digest.update(chunk)
                if time.monotonic() - last > 0.5:
                    update(bytesRead=count)
                    last = time.monotonic()
            process.stdin.close()
            if count != total:
                raise BridgeError('来源连接提前结束，文件不完整。', 'SOURCE_TRUNCATED', '检查网络后重新从网页发起下载。')
            update(status='verifying', stage='upload_finishing', bytesRead=count, message='来源读取完成，等待 WebDAV 接收完成。')
            if process.wait(timeout=90) != 0:
                raise BridgeError('rclone 上传失败；临时文件可能残留，原浏览器下载未自动取消。', 'RCLONE_FAILED', '检查 CloudDrive2 的上传错误和空间，再核对远端临时文件。')
            monitor.join(timeout=2)
            update(stage='size_check', message='正在核对 WebDAV 文件大小。')
            stat = rclone(['lsjson', temporary, '--stat'], timeout=10)
            if stat.returncode or json.loads(stat.stdout).get('Size') != total:
                raise BridgeError('WebDAV 文件大小核对失败。', 'VERIFY_SIZE_FAILED', '保留原浏览器下载，检查目标临时文件。')
            ensure_active()
            update(stage='finalizing', message='正在将临时文件命名为最终文件。')
            moved = rclone(['moveto', temporary, final, '--immutable'], timeout=20)
            if moved.returncode:
                raise BridgeError('临时文件已上传，但最终文件命名失败。', 'FINALIZE_FAILED', '检查界面显示的临时文件路径，不要重复上传。')
            update(status='completed', stage='webdav_complete', completedAt=time.time(), sha256=digest.hexdigest(), message='WebDAV 已接收，文件大小已核对。CloudDrive2 向云盘的最终上传状态请在其界面确认。')
    except Exception as error:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        # Do not persist exceptions that may contain signed URLs or credentials.
        if monitor:
            monitor.join(timeout=2)
        if cancelled.is_set() or (directory/'cancel.requested').exists():
            error = BridgeError('传输已取消，原浏览器下载保持不变。', 'CANCELLED', '远端临时文件可能保留，可按需清理。')
        if isinstance(error, BridgeError):
            message, code, hint = str(error), error.code, error.hint
        elif isinstance(error, urllib.error.HTTPError):
            message, code, hint = f'下载来源返回 HTTP {error.code}。', f'SOURCE_HTTP_{error.code}', '链接可能过期或需要登录，请重新从网页发起下载。'
        elif isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
            message, code, hint = '网络或上传等待超时。', 'TRANSFER_TIMEOUT', '检查网络和 CloudDrive2 状态，再核对远端临时文件。'
        else:
            message, code, hint = '来源连接或传输进程发生错误。', 'TRANSFER_IO_ERROR', '检查网络、证书及 CloudDrive2；保留原下载并提供任务诊断信息。'
        update(status='cancelled' if code == 'CANCELLED' else 'failed', failedStage=state.get('stage'), stage='cancelled' if code == 'CANCELLED' else 'failed', errorCode=code, hint=hint, message=message)
    finally:
        stop_watcher.set()
        watcher.join(timeout=3)
        (directory / 'request.json').unlink(missing_ok=True)


def read_frame(stream):
    header = stream.read(4)
    if not header:
        return None
    if len(header) != 4:
        raise BridgeError('协议头不完整。')
    length = struct.unpack('=I', header)[0]
    if length > MAX_FRAME:
        raise BridgeError('消息过大。')
    data = bytearray()
    while len(data) < length:
        part = stream.read(length - len(data))
        if not part:
            raise BridgeError('消息不完整。')
        data.extend(part)
    return json.loads(data)


def main():
    platforms.binary_stdio()
    os.umask(0o077)
    TASKS.mkdir(parents=True, exist_ok=True, mode=0o700)
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        worker(sys.argv[2])
        return
    allowed = 'chrome-extension://' + settings()['extensionId'] + '/'
    if len(sys.argv) < 2 or sys.argv[1] != allowed:
        return
    while True:
        try:
            message = read_frame(sys.stdin.buffer)
            if message is None:
                return
            response = handle(message)
        except Exception as error:
            response = {'protocol':2, 'status':'error', 'message':str(error) if isinstance(error, BridgeError) else '本地程序处理失败。', 'errorCode':error.code if isinstance(error, BridgeError) else 'HOST_ERROR', 'hint':error.hint if isinstance(error, BridgeError) else '请提供任务诊断信息。'}
        encoded = json.dumps(response, ensure_ascii=False).encode()
        try:
            sys.stdout.buffer.write(struct.pack('=I', len(encoded)) + encoded)
            sys.stdout.buffer.flush()
        except BrokenPipeError:
            return


if __name__ == '__main__':
    main()
