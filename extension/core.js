export const HOST = 'com.rclone.cloud_download';
export const PROTOCOL = 2;

// Browser state is authoritative for display; a successful pause call is only
// a past event. Keep independent backend state intact when it needs attention.
export function reconcileDownload(task, item) {
  if (['submitting', 'uncertain', 'handed_off', 'backend_running', 'backend_failed', 'backend_cancelled', 'webdav_complete'].includes(task.phase)) return task;
  if (!item) return {...task, phase: 'missing', note: '浏览器下载记录已移除，无法确认文件状态。'};
  if (item.state === 'complete') return {...task, phase: 'local_complete', note: '浏览器已完成本地下载，本插件未将此任务交给云盘。暂停未阻止文件完成；小文件可能在处理期间就已接收完毕。'};
  if (item.state === 'interrupted') return {...task, phase: 'interrupted', note: '浏览器下载已中断或取消，尚未交给云盘。'};
  if (task.phase === 'unsupported') return task;
  if (item.paused) return {...task, phase: 'paused', note: '浏览器当前已暂停，等待选择。尚未上传云盘。'};
  return {...task, phase: 'browser', note: '浏览器当前正在下载到本地，未保持暂停。尚未交给云盘。'};
}

export function isHttp(value) {
  try { return ['http:', 'https:'].includes(new URL(value).protocol); }
  catch { return false; }
}

export function filename(item) {
  const local = (item.filename || '').split(/[\\/]/).pop();
  if (local) return local;
  try { return decodeURIComponent(new URL(item.finalUrl || item.url).pathname.split('/').pop()) || '未命名文件'; }
  catch { return '未命名文件'; }
}

export function sourceHost(item) {
  try { return new URL(item.referrer || item.finalUrl || item.url).host; }
  catch { return '未知来源'; }
}

export function validateDestination(value) {
  if (typeof value !== 'string' || !/^[\p{L}\p{N}_][\p{L}\p{N}_. -]*:\//u.test(value) || /[\x00-\x1f\\]/.test(value)
      || value.split('/').some(part => part === '..' || part === '.')) throw new Error('请先运行安装向导，再检查连接以获取保存目录。');
  return value;
}

export function canRetryRejected(task) {
  return task.phase === 'backend_failed' && task.backend?.status === 'failed' && !task.backend.taskId;
}

export function makeTask(item, taskId, destination) {
  const url = item.finalUrl || item.url;
  if (!isHttp(url)) throw new Error('此下载不是可直接交给后端的 HTTP/HTTPS 请求。');
  return {
    taskId, downloadId: item.id, url, originalUrl: item.url,
    filename: filename(item), referrer: item.referrer || '',
    totalBytes: item.totalBytes ?? -1, destination: validateDestination(destination),
    requestContext: {method: null, headersCaptured: false, bodyCaptured: false}
  };
}

