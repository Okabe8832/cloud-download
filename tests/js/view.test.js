import test from 'node:test';
import assert from 'node:assert/strict';
import {taskView} from '../../extension/view.js';
const paused={phase:'paused',browserState:'in_progress',paused:true,totalBytes:100};
test('waiting task offers cloud and local choices',()=>{
 const v=taskView(paused);assert.equal(v.canSubmit,true);assert.equal(v.canResume,true);assert.equal(v.label,'等待选择');
});
test('100 percent source read does not mark ongoing upload complete',()=>{
 const v=taskView({...paused,phase:'backend_running',backend:{bytesRead:100,totalBytes:100,status:'running',stage:'streaming'}});
 assert.equal(v.done,false);assert.equal(v.percent,99);assert.equal(v.canSubmit,false);
});
test('progress prefers actual rclone accounting over source buffering',()=>{
 assert.equal(taskView({...paused,phase:'backend_running',backend:{bytesRead:100,rcloneBytes:30,totalBytes:100}}).percent,30);
});
test('completion is scoped to CloudDrive2 and has no retry action',()=>{
 const v=taskView({...paused,phase:'webdav_complete',browserState:'interrupted',paused:false,backend:{status:'completed',totalBytes:100}});
 assert.equal(v.percent,100);assert.equal(v.canSubmit,false);assert.equal(v.canForget,true);assert.match(v.note,/CloudDrive2/);
});
test('preflight rejection has a useful correction and retry action',()=>{
 const v=taskView({...paused,phase:'backend_failed',backend:{status:'failed',errorCode:'DESTINATION_ROOT'}});
 assert.equal(v.canSubmit,true);assert.match(v.note,/目录/);
});
test('unknown outcome cannot be restarted or removed',()=>{
 const v=taskView({...paused,phase:'uncertain'});assert.equal(v.canSubmit,false);assert.equal(v.canForget,false);
});
test('cancelled backend preserves the browser option without offering another upload',()=>{
 const v=taskView({...paused,phase:'backend_cancelled',backend:{status:'cancelled',taskId:'a'}});
 assert.equal(v.canSubmit,false);assert.equal(v.canResume,true);assert.equal(v.label,'传输已取消');
});
