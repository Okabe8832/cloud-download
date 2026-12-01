import test from 'node:test';
import assert from 'node:assert/strict';
import {isHttp, filename, sourceHost, validateDestination, makeTask, reconcileDownload, canRetryRejected} from '../../extension/core.js';

test('destination format is generic; configured boundaries are enforced by the host', () => {
  assert.equal(validateDestination('my_cloud:/incoming/'),'my_cloud:/incoming/');
  assert.equal(validateDestination('my_cloud:/'),'my_cloud:/');
  assert.equal(validateDestination('我的网盘:/资料/'),'我的网盘:/资料/');
  assert.equal(validateDestination('Research Drive:/incoming/'),'Research Drive:/incoming/');
  for (const path of ['','my_cloud:/../','my_cloud:/./','/tmp/file']) assert.throws(() => validateDestination(path));
});
test('retry is offered only for pre-task rejection, never a running or failed worker', () => {
  assert.equal(canRetryRejected({phase:'backend_failed',backend:{status:'failed'}}),true);
  assert.equal(canRetryRejected({phase:'backend_failed',backend:{status:'failed',taskId:'a'}}),false);
  assert.equal(canRetryRejected({phase:'uncertain',backend:{status:'failed'}}),false);
});

test('completed tiny download overrides historical pause success without claiming a cloud upload', () => {
  const task = {phase:'paused',note:'等待选择。尚未上传云盘。'};
  const result = reconcileDownload(task,{state:'complete',paused:false,totalBytes:478});
  assert.equal(result.phase,'local_complete');
  assert.match(result.note,/本地下载/);
  assert.doesNotMatch(result.note,/等待选择/);
  assert.equal(task.phase,'paused');
});
test('actual browser states replace stale waiting state but preserve backend uncertainty', () => {
  const task = {phase:'paused'};
  assert.equal(reconcileDownload(task,{state:'in_progress',paused:false}).phase,'browser');
  assert.equal(reconcileDownload(task,{state:'in_progress',paused:true}).phase,'paused');
  assert.equal(reconcileDownload(task,{state:'interrupted'}).phase,'interrupted');
  assert.equal(reconcileDownload(task,undefined).phase,'missing');
  for (const phase of ['submitting','uncertain','handed_off']) {
    assert.equal(reconcileDownload({phase},{state:'complete'}).phase,phase);
  }
});

test('only replayable URL schemes are passed to the backend', () => {
  assert.equal(isHttp('https://example.test/file'), true);
  for (const url of ['blob:https://example.test/id', 'data:text/plain,hi', 'file:///tmp/file', 'invalid']) {
    assert.equal(isHttp(url), false);
    assert.throws(() => makeTask({url}, 'task', 'duya:/'));
  }
});
test('task preserves signed URLs but never claims to know the HTTP method or cookies', () => {
  const url = 'https://cdn.test/f?signature=abc%2F123';
  const task = makeTask({id:1, url:'https://site.test/download',finalUrl:url,filename:'/tmp/a.zip',referrer:'https://site.test/page'}, 'uuid', 'duya:/datasets/');
  assert.equal(task.url,url);
  assert.equal(task.filename,'a.zip');
  assert.equal(task.requestContext.method,null);
  assert.equal(task.requestContext.headersCaptured,false);
  assert.equal(sourceHost({referrer:'https://site.test/page?secret=1'}),'site.test');
  assert.equal(filename({url:'https://site.test/%E6%96%87%E4%BB%B6.zip'}),'文件.zip');
});
test('destination rejects unsafe paths', () => {
  assert.equal(validateDestination('duya:/datasets/'),'duya:/datasets/');
  for (const value of ['duya:/../', 'duya:/a\nb', '/tmp/']) assert.throws(() => validateDestination(value));
});
