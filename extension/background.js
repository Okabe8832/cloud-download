import {HOST, PROTOCOL, filename, sourceHost, isHttp, makeTask, validateDestination, reconcileDownload, canRetryRejected} from './core.js';

const key = id => `task:${id}`;
const locks = new Set();
const getTask = async id => (await chrome.storage.local.get(key(id)))[key(id)];
const save = task => chrome.storage.local.set({[key(task.id)]: task});

function native(message) {
  return new Promise((resolve, reject) => {
    const port = chrome.runtime.connectNative(HOST);
    let settled = false;
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      port.disconnect();
      error ? reject(error) : resolve(result);
    };
    const timer = setTimeout(() => finish(new Error('本地程序响应超时。')), 8000);
    port.onMessage.addListener(result => finish(null, result));
    port.onDisconnect.addListener(() => {
      const detail = chrome.runtime.lastError?.message;
      finish(new Error(detail ? `本地接管程序未连接：${detail}` : '本地程序断开连接。'));
    });
    port.postMessage(message);
  });
}

async function ping() {
  const reply = await native({protocol: PROTOCOL, type: 'ping'});
  if (reply?.protocol !== PROTOCOL || reply.status !== 'ready') throw new Error(reply?.message || '本地程序尚未就绪或接口版本不匹配。');
  if (typeof reply.destination === 'string') await chrome.storage.local.set({destination:validateDestination(reply.destination)});
  return reply;
}

async function badge() {
  const all = await chrome.storage.local.get(null);
  const pending = Object.entries(all).filter(([k]) => k.startsWith('task:'));
  const flags = await Promise.all(pending.map(async ([, task]) => {
    if (['submitting', 'uncertain', 'backend_running'].includes(task.phase)) return true;
    const [item] = await chrome.downloads.search({id: task.id});
    return item?.state === 'in_progress' && item.paused;
  }));
  const count = flags.filter(Boolean).length;
  const {enabled = false} = await chrome.storage.session.get('enabled');
  await chrome.action.setBadgeText({text: count ? String(count) : enabled ? 'ON' : ''});
  await chrome.action.setBadgeBackgroundColor({color: count ? '#b86119' : '#187568'});
}

async function capture(item) {
  const {enabled = false} = await chrome.storage.session.get('enabled');
  if (!enabled || item.incognito || item.byExtensionId || item.state !== 'in_progress') return;
  const task = {
    id: item.id, taskId: crypto.randomUUID(), createdAt: Date.now(),
    filename: filename(item), source: sourceHost(item), phase: 'capturing', note: ''
  };
  if (!isHttp(item.finalUrl || item.url)) {
    task.phase = 'unsupported';
    task.note = '此下载需要网站专用适配，浏览器继续原下载。';
    await save(task); return;
  }
  // Persist ownership before pausing, so a worker restart does not hide a paused task.
  await save(task);
  try {
    await chrome.downloads.pause(item.id);
    task.phase = 'paused';
    task.note = '等待选择。尚未上传云盘。';
  } catch {
    task.phase = 'not_paused';
    task.note = '未能暂停，可能已经完成或中断。请查看浏览器下载状态。';
  }
  await save(task);
  await badge();
}

chrome.downloads.onCreated.addListener(item => {
  capture(item).catch(() => chrome.action.setBadgeText({text: '!'}));
});
chrome.downloads.onChanged.addListener(delta => {
  if (delta.state || delta.paused || delta.filename) badge().catch(() => {});
});

async function snapshot() {
  const all = await chrome.storage.local.get(null);
  const {enabled = false} = await chrome.storage.session.get('enabled');
  const tasks = await Promise.all(Object.entries(all).filter(([k]) => k.startsWith('task:')).map(async ([, stored]) => {
    let task = stored;
    if (['submitting', 'uncertain', 'backend_running'].includes(task.phase) && !locks.has(task.id)) {
      locks.add(task.id);
      try {
        const reply = await native({protocol: PROTOCOL, type:'status', taskId:task.taskId});
        task = await applyBackend(task, reply);
        if (JSON.stringify(task) !== JSON.stringify(stored)) await save(task);
      } catch (error) { task = {...task, pollError: error.message}; }
      finally { locks.delete(task.id); }
    }
    const [item] = await chrome.downloads.search({id: task.id});
    return {...reconcileDownload(task, item), filename: item ? filename(item) : task.filename,
      browserState: item?.state || 'missing', paused: item?.paused || false,
      bytesReceived: item?.bytesReceived || 0, totalBytes: item?.totalBytes ?? -1,
      canResume: item?.canResume || false};
  }));
  return {enabled, destination: all.destination || '', tasks: tasks.sort((a, b) => b.createdAt - a.createdAt)};
}

async function applyBackend(task, reply) {
  if (reply?.protocol !== PROTOCOL || reply.taskId !== task.taskId) throw new Error(reply?.message || '本地程序回复不匹配。');
  const next = {...task, backend:reply, note:reply.message || ''};
  if (['queued','running','verifying','cancelling'].includes(reply.status)) next.phase = 'backend_running';
  else if (reply.status === 'cancelled') next.phase = 'backend_cancelled';
  else if (reply.status === 'failed') next.phase = 'backend_failed';
  else if (reply.status === 'completed') {
    next.phase = 'webdav_complete';
    const [item] = await chrome.downloads.search({id:task.id});
    if (item?.state === 'in_progress' && item.paused) {
      try { await chrome.downloads.cancel(task.id); }
      catch { next.note += ' 浏览器原下载取消失败，请手动处理。'; }
    }
  } else { next.phase = 'uncertain'; next.note = reply.message || '后端状态待核对。'; }
  return next;
}

async function act(message) {
  if (message.type === 'snapshot') return snapshot();
  if (message.type === 'ping') return ping();
  if (message.type === 'settings') {
    await chrome.storage.local.set({destination: validateDestination(message.destination)});
    await chrome.storage.session.set({enabled: Boolean(message.enabled)});
    await badge(); return {};
  }
  if (!['resume', 'cancel', 'cancel_backend', 'submit', 'forget'].includes(message.type)) throw new Error('未知操作。');
  if (locks.has(message.id)) throw new Error('此任务正在处理，请稍候。');
  locks.add(message.id);
  try {
    let task = await getTask(message.id);
    if (!task) throw new Error('找不到任务。');
    const [item] = await chrome.downloads.search({id: task.id});
    if (message.type === 'forget') {
      if (item?.state === 'in_progress' || ['submitting', 'uncertain', 'backend_running'].includes(task.phase)) throw new Error('请先处理活动任务，不能移除待核对的任务。');
      await chrome.storage.local.remove(key(task.id)); return {};
    }
    if (message.type === 'cancel_backend') {
      const reply = await native({protocol:PROTOCOL,type:'cancel',taskId:task.taskId});
      task = await applyBackend(task,reply);
    } else if (message.type === 'resume') {
      if (['submitting', 'uncertain', 'handed_off', 'backend_running', 'webdav_complete'].includes(task.phase) && !message.confirmed) throw new Error('请先确认后端没有重复传输。');
      await chrome.downloads.resume(task.id);
      if (!['submitting', 'uncertain', 'backend_running', 'webdav_complete'].includes(task.phase)) {
        task.phase = 'browser'; task.note = '继续保存到本地。';
      }
    } else if (message.type === 'cancel') {
      await chrome.downloads.cancel(task.id);
      if (!['submitting', 'uncertain', 'backend_running', 'webdav_complete'].includes(task.phase)) task.phase = 'cancelled';
      task.note = '已取消浏览器下载；不会停止可能存在的后端任务。';
    } else {
      if (canRetryRejected(task)) {
        const previous = await native({protocol:PROTOCOL, type:'status', taskId:task.taskId});
        if (previous?.protocol !== PROTOCOL || previous.taskId !== task.taskId || previous.status !== 'unknown') {
          throw new Error('后端存在任务或无法确认状态，不能重复提交。');
        }
        task = {...task, phase:'paused'};
        delete task.backend;
      }
      if (task.backend || ['submitting', 'uncertain', 'handed_off'].includes(task.phase)) throw new Error('该任务已经提交，不重复提交。失败后请重新从网页发起下载。');
      if (!item || item.state !== 'in_progress' || !item.paused) throw new Error('只接管当前仍处于暂停状态的下载。');
      await ping(); // Failure here cannot have started a cloud task.
      const {destination = ''} = await chrome.storage.local.get('destination');
      const payload = makeTask(item, task.taskId, destination);
      task.phase = 'submitting'; task.note = '正在请求本地程序接管。';
      await save(task);
      try {
        const reply = await native({protocol:PROTOCOL, type:'submit', task:payload});
        if (reply?.protocol === PROTOCOL && reply.status === 'error') {
          task.phase = 'backend_failed'; task.note = reply.message || '本地程序拒绝任务。';
          task.backend = {status:'failed', errorCode:reply.errorCode, hint:reply.hint};
        } else task = await applyBackend(task, reply);
      } catch (error) {
        task.phase = 'uncertain'; task.note = `${error.message} 不会自动重试，以免重复传输。`;
      }
    }
    await save(task);
    return {};
  } finally { locks.delete(message.id); await badge(); }
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || !sender.url?.startsWith(chrome.runtime.getURL(''))) return false;
  act(message).then(data => respond({ok: true, data}), error => respond({ok: false, error: error.message}));
  return true;
});
chrome.runtime.onStartup.addListener(() => badge().catch(() => {}));
chrome.runtime.onInstalled.addListener(() => badge().catch(() => {}));
