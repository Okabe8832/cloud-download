import {canRetryRejected} from './core.js';
export const stageNames = {queued:'等待开始',destination_check:'检查保存位置',source_connect:'连接下载来源',streaming:'正在传输',upload_finishing:'正在收尾',size_check:'校验文件',finalizing:'整理文件',webdav_complete:'传输完成',failed:'传输失败',cancelled:'传输已取消'};
export const bytes = n => !Number.isFinite(n) || n < 0 ? '大小未知' : n >= 1073741824 ? `${(n / 1073741824).toFixed(2)} GiB` : n >= 1048576 ? `${(n / 1048576).toFixed(1)} MiB` : `${(n / 1024).toFixed(1)} KiB`;
export const duration = n => !Number.isFinite(n) || n < 0 ? '—' : n < 60 ? `${Math.ceil(n)} 秒` : `${Math.floor(n / 60)} 分 ${Math.floor(n % 60)} 秒`;
export function taskView(task) {
  const b = task.backend || {};
  const done = task.phase === 'webdav_complete';
  const failed = task.phase === 'backend_failed';
  const working = ['backend_running','submitting'].includes(task.phase);
  const uncertain = ['uncertain','handed_off'].includes(task.phase);
  const retry = canRetryRejected(task);
  const browserActive = task.browserState === 'in_progress';
  const canResume = (browserActive && task.paused) || (task.browserState === 'interrupted' && task.canResume);
  let label = '等待选择', note = '选择保存到云盘，或继续下载到电脑。', tone = 'waiting';
  if (done) {label='传输完成'; note='文件已交付 CloudDrive2，大小校验通过。'; tone='success';}
  else if (failed) {label=retry ? '需要修改设置' : '传输未完成'; note=friendlyError(task); tone='error';}
  else if (task.phase === 'backend_cancelled') {label='传输已取消';note='原浏览器下载保留，可选择继续下载到电脑。';tone='neutral';}
  else if (b.status === 'cancelling') {label='正在取消';note='正在停止传输，请稍候。';tone='active';}
  else if (working) {label=stageNames[b.stage] || '正在准备'; note='可以关闭此窗口，任务会在后台继续。';tone='active';}
  else if (uncertain) {label='状态待查询';note='暂时无法确认任务结果，请刷新状态后再操作。';tone='warning';}
  else if (task.phase === 'local_complete') {label='已下载到电脑';note='这次文件由浏览器保存，未交给云盘。';tone='neutral';}
  else if (task.phase === 'browser') {label='正在下载到电脑';note='可在 Chrome 下载列表中查看进度。';tone='neutral';}
  else if (['cancelled','interrupted'].includes(task.phase)) {label='下载已结束';note='浏览器下载已取消或中断。';tone='neutral';}
  else if (task.phase === 'unsupported') {label='暂不支持此下载';note='请使用浏览器完成下载。';tone='neutral';}
  else if (task.phase === 'missing') {label='记录已失效';note='浏览器中已找不到这次下载。';tone='neutral';}
  const total = b.totalBytes ?? task.totalBytes;
  const transferred = Math.max(0, b.rcloneBytes ?? b.bytesRead ?? 0);
  const percent = done ? 100 : total > 0 ? Math.min(99, transferred / total * 100) : null;
  return {done,failed,working,uncertain,retry,browserActive,canResume,label,note,tone,total,transferred,percent,
    canSubmit:browserActive && task.paused && !working && !uncertain && !done && (!task.backend || retry),
    canForget:!browserActive && !working && !uncertain};
}
export function friendlyError(task) {
  const code = task.backend?.errorCode;
  const messages = {
    DESTINATION_INVALID:'保存位置与本地配置不一致，请检查连接或重新运行配置向导。',
    DESTINATION_ROOT:'请先选择具体的保存目录，再重试此任务。',
    DESTINATION_UNAVAILABLE:'保存目录无法访问。请检查目录和 CloudDrive2 连接。',
    SOURCE_SIZE_UNKNOWN:'服务器和浏览器均未提供文件大小，暂未开始传输。请保留下载任务并提供下载页面排查。',
    SOURCE_TRUNCATED:'下载连接提前断开，请重新从网页发起下载。',
    SOURCE_SIZE_MISMATCH:'下载内容发生变化，请重新从网页发起下载。',
    RCLONE_FAILED:'文件传输中断，请检查 CloudDrive2 的连接和可用空间。',
    VERIFY_SIZE_FAILED:'文件校验未通过，请保留原下载并检查目标文件。',
    FINALIZE_FAILED:'文件已传输，但整理文件名失败。请查看详情中的临时文件位置。',
    TRANSFER_TIMEOUT:'连接等待超时，请检查网络和 CloudDrive2。',
    WORKER_EXITED:'传输程序意外退出，请查看诊断信息。',
    TRANSFER_IO_ERROR:'连接或传输发生异常，请检查网络和 CloudDrive2。'
  };
  if (messages[code]) return messages[code];
  if (code?.startsWith('SOURCE_HTTP_')) return '下载链接可能已过期或需要登录，请重新从网页发起下载。';
  if (canRetryRejected(task)) return '任务尚未开始，请检查保存目录后重试。';
  return '任务未能完成。展开详情查看原因和处理建议。';
}
