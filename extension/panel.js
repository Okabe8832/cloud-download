import {taskView, stageNames, bytes, duration} from './view.js';
const $ = id => document.getElementById(id);
let busy = false, refreshing = false;
const openDetails = new Set();
if (new URLSearchParams(location.search).has('expanded')) document.body.classList.add('expanded');
function feedback(message, error=false) {
  $('feedback').hidden = !message; $('feedback').textContent = message;
  $('feedback').className = error ? 'error' : '';
}
async function send(message) {
  const response = await chrome.runtime.sendMessage(message);
  if (!response?.ok) throw new Error(response?.error || '暂时无法连接，请刷新扩展后重试。');
  return response.data;
}
function element(tag, text='', className='') {
  const node=document.createElement(tag);node.textContent=text;node.className=className;return node;
}
async function run(action) {
  if (busy) return;
  busy=true; feedback('');
  document.querySelectorAll('button').forEach(b=>b.disabled=true);
  try {await action();} catch(error) {feedback(error.message,true);}
  finally {busy=false;await refresh().catch(error=>feedback(error.message,true));}
}
function button(container,text,action,style='') {
  const b=element('button',text,style);b.disabled=busy;
  b.addEventListener('click',()=>run(action));container.append(b);
}
async function saveSettings() {
  await send({type:'settings',enabled:$('enabled').checked,destination:$('destination').value});
}
function renderTask(task) {
  const v=taskView(task), b=task.backend || {};
  const card=element('article','','task');
  const heading=element('div','','task-heading');
  heading.append(element('h3',task.filename),element('span',v.label,`tag ${v.tone}`));card.append(heading);
  card.append(element('p',`${task.source} · ${bytes(v.total)}`,'meta'));
  card.append(element('p',v.note,v.failed ? 'note error-note' : 'note'));
  if (v.working) {
    const row=element('div','','progress-head');
    row.append(element('span',stageNames[b.stage] || '准备传输'),element('span',v.percent == null ? '' : `${Math.floor(v.percent)}%`));
    const progress=element('progress');progress.max=100;
    if(v.percent != null) progress.value=v.percent;
    progress.setAttribute('aria-label','传输到 CloudDrive2 的进度');
    const stats=element('div','','progress-meta');
    stats.append(element('span',`${bytes(v.transferred)} / ${bytes(v.total)}`));
    const moving=b.status === 'running' && b.speedBytesPerSecond > 0;
    stats.append(element('span',moving ? `${bytes(b.speedBytesPerSecond)}/s${b.etaSeconds > 0 ? ' · 约剩 '+duration(b.etaSeconds) : ''}` : '正在等待响应'));
    card.append(row,progress,stats);
  }
  if (v.done && b.startedAt && b.completedAt) card.append(element('p',`用时 ${duration(b.completedAt-b.startedAt)}`,'meta'));
  if (task.pollError) card.append(element('p','连接暂时中断，当前显示上次结果。请稍后刷新。','stale'));
  else if (v.working && b.updatedAt && Date.now()/1000-b.updatedAt>15) card.append(element('p','最近暂无进度更新，正在等待网络或目标响应。','stale'));
  const actions=element('div','','buttons');
  if(v.working && b.taskId && b.status !== 'cancelling') button(actions,'取消传输',async()=>{
    if (!confirm('停止这次后台传输？浏览器原下载将保留，远端临时文件可能需要清理。')) return;
    await send({type:'cancel_backend',id:task.id});
  });
  if(v.canSubmit) button(actions,v.retry ? '修改后重试' : '保存到云盘',async()=>{await saveSettings();await send({type:'submit',id:task.id});},'primary');
  const resume=async()=>{
    if((v.working || v.uncertain || v.done) && !confirm('云盘任务可能仍在进行。继续下载到电脑会产生另一份下载，确定继续？')) return;
    await send({type:'resume',id:task.id,confirmed:v.working || v.uncertain || v.done});
  };
  const cancel=async()=>{
    if(!confirm(v.working || v.uncertain ? '只取消浏览器原下载，云盘传输不会停止。继续？' : '取消这次浏览器下载？')) return;
    await send({type:'cancel',id:task.id});
  };
  if(!v.working && !v.uncertain && !v.done) {
    if(v.canResume) button(actions,'下载到电脑',resume);
    if(v.browserActive) button(actions,'取消',cancel,'quiet');
  }
  if(v.canForget) button(actions,'移除记录',()=>send({type:'forget',id:task.id}),'quiet');
  card.append(actions);
  const details=element('details','','task-details');details.dataset.taskId=String(task.id);
  details.open=openDetails.has(String(task.id));
  details.append(element('summary','文件位置与详情'));
  if(b.target) {details.append(element('p','保存位置','detail-title'),element('p',b.target,'path'));}
  if(b.temporaryTarget && !v.done) details.append(element('p',`临时文件：${b.temporaryTarget}`,'path'));
  if(v.done) details.append(element('p','完成范围：文件已交付 CloudDrive2 并通过大小校验；最终云盘同步由 CloudDrive2 管理。'));
  details.append(element('p',`浏览器原下载：${task.browserState==='complete' ? '已完成' : task.paused ? '已暂停' : task.browserState==='in_progress' ? '下载中' : '已结束'} · 本地已接收 ${bytes(task.bytesReceived)}`));
  if(v.working || v.uncertain || v.done) {
    const original=element('div','','buttons');
    if(v.canResume) button(original,'恢复浏览器下载',resume);
    if(v.browserActive) button(original,'取消浏览器原下载',cancel);
    details.append(original);
  }
  if(b.events?.length) {
    details.append(element('p','处理记录','detail-title'));
    for(const event of b.events) details.append(element('p',`${new Date(event.time*1000).toLocaleTimeString()} · ${stageNames[event.stage] || event.stage}`));
  }
  if(v.failed || v.uncertain) {
    details.append(element('p','故障信息','detail-title'));
    details.append(element('p',task.note || '未收到完整结果。'));
    if(b.errorCode) details.append(element('p',`错误代码：${b.errorCode}`,'diagnostics'));
    if(b.failedStage) details.append(element('p',`发生于：${stageNames[b.failedStage] || b.failedStage}`));
    if(b.hint) details.append(element('p',b.hint));
  }
  if(b.updatedAt) details.append(element('p',`最后更新：${new Date(b.updatedAt*1000).toLocaleTimeString()}`));
  const tools=element('div','','buttons');
  button(tools,'复制诊断信息',async()=>{
    await navigator.clipboard.writeText(JSON.stringify({version:chrome.runtime.getManifest().version,taskId:task.taskId,filename:task.filename,source:task.source,phase:task.phase,browserState:task.browserState,note:task.note,backend:task.backend,pollError:task.pollError},null,2));
    feedback('已复制诊断信息，可发给开发者排查。');
  },'quiet');
  details.append(tools);card.append(details);return card;
}
async function refresh(initial=false) {
  if(refreshing) return;
  refreshing=true;
  try {
    const state=await send({type:'snapshot'});
    if(initial) {$('enabled').checked=state.enabled;$('destination').value=state.destination;}
    $('mode-description').textContent=state.enabled ? '已开启，新下载将暂停等待选择。' : '开启后，下载会暂停等待你的选择。';
    $('count').textContent=state.tasks.length;
    document.querySelectorAll('details[data-task-id]').forEach(d=>d.open ? openDetails.add(d.dataset.taskId) : openDetails.delete(d.dataset.taskId));
    const container=$('tasks');
    // Retain focus across periodic updates and preserve expanded task details.
    const focused=document.activeElement;
    const focusedCard=focused?.closest('.task');
    const focusedId=focusedCard?.querySelector('details')?.dataset.taskId;
    const focusedLabel=focused?.textContent;
    container.replaceChildren(...state.tasks.map(renderTask));
    if(!state.tasks.length) {
      const empty=element('div','','empty');empty.append(element('strong','等待你的下一次下载'),element('span',state.enabled ? '去网页点击下载，任务会出现在这里。' : '开启上方开关并保存，然后去网页点击下载。'));container.append(empty);
    }
    if(focusedId) for(const card of container.querySelectorAll('.task')) {
      if(card.querySelector('details').dataset.taskId===focusedId) {
        [...card.querySelectorAll('button,summary')].find(n=>n.textContent===focusedLabel)?.focus({preventScroll:true});
      }
    }
  } finally {
    refreshing=false;
    document.querySelectorAll('#save,#ping,#expand,#refresh').forEach(b=>b.disabled=busy);
  }
}
$('save').addEventListener('click',()=>run(async()=>{await saveSettings();feedback('设置已保存。');}));
$('ping').addEventListener('click',()=>run(async()=>{
  $('connection').textContent='正在检查连接…';
  try {const reply = await send({type:'ping'});if(reply.destination) $('destination').value=reply.destination;$('connection').textContent='已连接 · 可以接收任务';$('connection').className='connected';}
  catch(error){$('connection').textContent='连接不可用';$('connection').className='';throw error;}
}));
$('expand').addEventListener('click',()=>chrome.tabs.create({url:chrome.runtime.getURL('panel.html?expanded=1')}));
$('refresh').addEventListener('click',()=>run(()=>refresh()));
chrome.storage.onChanged.addListener(()=>{if(!busy) refresh().catch(()=>{});});
setInterval(()=>{if(!busy) refresh().catch(error=>feedback(error.message,true));},2000);
refresh(true).catch(error=>feedback(error.message,true));
