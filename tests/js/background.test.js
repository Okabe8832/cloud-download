import test from 'node:test';
import assert from 'node:assert/strict';

function event() {
  const listeners = [];
  return {addListener: fn => listeners.push(fn), emit: (...args) => listeners.forEach(fn => fn(...args))};
}
function storage() {
  const data = {};
  return {
    async get(keys) {return structuredClone(keys == null ? data : Object.fromEntries((Array.isArray(keys) ? keys : [keys]).filter(k => k in data).map(k => [k,data[k]])));},
    async set(values) {Object.assign(data, structuredClone(values));},
    async remove(k) {delete data[k];}
  };
}
async function eventually(fn) {
  for (let i=0;i<100;i++) {if(await fn()) return; await new Promise(resolve => setImmediate(resolve));}
  throw new Error('Expected event processing did not complete');
}

test('browser lifecycle: off, capture, missing backend, recovery, unsupported, and acknowledged handoff', async () => {
  const items = new Map(); const cancelled = []; let backend = 'missing'; let lookupStatus;
  const chrome = globalThis.chrome = {
    storage:{local:storage(),session:storage()},
    action:{async setBadgeText(){},async setBadgeBackgroundColor(){}},
    downloads:{
      onCreated:event(),onChanged:event(),
      async search({id}){return items.has(id) ? [structuredClone(items.get(id))] : [];},
      async pause(id){items.get(id).paused=true;},
      async resume(id){items.get(id).paused=false;},
      async cancel(id){cancelled.push(id);items.get(id).state='interrupted';items.get(id).paused=false;}
    },
    runtime:{
      id:'test',getURL:path=>`chrome-extension://test/${path}`,
      onMessage:event(),onStartup:event(),onInstalled:event(),
      connectNative(){
        if(backend==='missing') throw new Error('Native host not found');
        const port={onMessage:event(),onDisconnect:event(),disconnect(){},postMessage(message){
          queueMicrotask(()=>port.onMessage.emit(message.type==='ping' ? {protocol:2,status:'ready'} : {protocol:2,taskId:message.task?.taskId || message.taskId,status:message.type==='status' ? lookupStatus || backend : backend}));
        }};
        return port;
      }
    }
  };
  await import('../../extension/background.js');
  const send = message => new Promise(resolve => chrome.runtime.onMessage.emit(message,{id:'test',url:chrome.runtime.getURL('panel.html')},resolve));
  const start = id => {
    const item={id,url:'https://example.test/file',filename:'/tmp/test.zip',state:'in_progress',paused:false,totalBytes:10000};
    items.set(id,item);chrome.downloads.onCreated.emit(structuredClone(item));return item;
  };
  const task = async id => (await chrome.storage.local.get(`task:${id}`))[`task:${id}`];

  start(1); await new Promise(resolve=>setImmediate(resolve));
  assert.equal(await task(1),undefined);
  await send({type:'settings',enabled:true,destination:'duya:/测试目录/'});
  start(2);await eventually(async()=> (await task(2))?.phase==='paused');
  assert.equal(items.get(2).paused,true);
  const missing=await send({type:'submit',id:2});
  assert.equal(missing.ok,false); assert.equal(items.get(2).paused,true); assert.deepEqual(cancelled,[]);
  assert.equal((await send({type:'resume',id:2})).ok,true);
  assert.equal(items.get(2).paused,false);

  start(3);await eventually(async()=> (await task(3))?.phase==='paused');
  backend='accepted';await send({type:'submit',id:3});
  assert.equal((await task(3)).phase,'uncertain'); assert.deepEqual(cancelled,[]);
  assert.equal((await send({type:'submit',id:3})).ok,false);
  assert.equal((await send({type:'resume',id:3})).ok,false);
  assert.equal((await send({type:'resume',id:3,confirmed:true})).ok,true);

  const blob={id:4,url:'blob:https://example.test/id',state:'in_progress'};
  items.set(4,blob);chrome.downloads.onCreated.emit(blob);
  await eventually(async()=> (await task(4))?.phase==='unsupported');
  assert.equal(items.get(4).paused,undefined);

  start(5);await eventually(async()=> (await task(5))?.phase==='paused');
  backend='running';await send({type:'submit',id:5});
  assert.deepEqual(cancelled,[]);assert.equal((await task(5)).phase,'backend_running');
  backend='completed';await send({type:'snapshot'});
  assert.deepEqual(cancelled,[5]);assert.equal((await task(5)).phase,'webdav_complete');
  const snapshot=await send({type:'snapshot'});
  assert.equal(snapshot.data.tasks.length,4);
  assert.equal(JSON.stringify(await chrome.storage.local.get(null)).includes('https://'),false);
  start(6);await eventually(async()=> (await task(6))?.phase==='paused');
  backend='error';await send({type:'submit',id:6});
  assert.equal((await task(6)).phase,'backend_failed');
  backend='running';lookupStatus='running';
  assert.equal((await send({type:'submit',id:6})).ok,false);
  lookupStatus='unknown';
  assert.equal((await send({type:'submit',id:6})).ok,true);
  assert.equal((await task(6)).phase,'backend_running');
  assert.deepEqual(cancelled,[5]);
  backend='cancelling';await send({type:'cancel_backend',id:6});
  assert.equal((await task(6)).phase,'backend_running');
  lookupStatus='cancelled';await send({type:'snapshot'});
  assert.equal((await task(6)).phase,'backend_cancelled');
  assert.equal(items.get(6).paused,true);
  assert.deepEqual(cancelled,[5]);
  delete globalThis.chrome;
});
