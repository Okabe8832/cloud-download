import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from email.message import Message
import sys
from cloud_download import bridge

TASK_ID = '12345678-1234-1234-1234-123456789abc'

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.patcher = patch.multiple(bridge, BASE=self.base, SETTINGS=self.base/'settings.json', TASKS=self.base/'tasks')
        self.patcher.start()
        bridge.TASKS.mkdir()
        bridge.SETTINGS.write_text(json.dumps({'rclone':'/fake/rclone','rcloneConfig':'/fake/config','remote':'testdav','destination':'testdav:/incoming/'}), encoding='utf-8')
        self.task = {'taskId':TASK_ID,'url':'https://release-assets.githubusercontent.com/file?secret=test', 'filename':'archive.zip','destination':'testdav:/incoming/'}
    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()
    def test_origin_validation(self):
        for url in ('http://github.com/a/b/archive/x.zip', 'https://localhost/x', 'https://github.com.evil.test/a', 'https://github.com/login', 'https://user:pass@github.com/a/b/archive/x.zip', 'file:///etc/passwd'):
            with self.assertRaises(bridge.BridgeError): bridge.validate_url(url)
        bridge.validate_url('https://github.com/a/b/releases/download/v1/a.zip')
        with self.assertRaises(bridge.BridgeError): bridge.SafeRedirect().redirect_request(None,None,302,'',{},'http://127.0.0.1/a')
    def test_paths_and_names(self):
        for dest in ('testdav:/../foo','other:/foo','testdav:/outside/'):
            with self.assertRaises(bridge.BridgeError): bridge.validate_task(dict(self.task,destination=dest))
        for name in ('../a','a/b','a\\b','a\nb',''):
            with self.assertRaises(bridge.BridgeError): bridge.validate_task(dict(self.task,filename=name))
    def test_framing_and_size_limit(self):
        data=json.dumps({'protocol':2,'type':'ping'}).encode()
        self.assertEqual(bridge.read_frame(io.BytesIO(struct.pack('=I',len(data))+data))['type'],'ping')
        for raw in (b'x',struct.pack('=I',bridge.MAX_FRAME+1),struct.pack('=I',20)+b'{}'):
            with self.assertRaises(bridge.BridgeError): bridge.read_frame(io.BytesIO(raw))
    def test_stats_keep_only_numeric_telemetry(self):
        event={'msg':'https://source.example/?secret=abc','stats':{'bytes':1024,'speed':512,'eta':3,'errors':0,'token':'private'}}
        fields=bridge.stats_fields(json.dumps(event))
        self.assertEqual(fields,{'rcloneBytes':1024,'speedBytesPerSecond':512,'etaSeconds':3,'rcloneErrors':0})
        self.assertEqual(bridge.stats_fields('not json'),{})
    def test_submit_is_idempotent_and_detached(self):
        with patch.object(bridge.subprocess,'Popen') as start:
            for _ in range(2):
                result=bridge.handle({'protocol':2,'type':'submit','task':self.task})
                self.assertEqual(result['status'],'queued')
            start.assert_called_once()
            self.assertTrue(start.call_args.kwargs.get('start_new_session') or start.call_args.kwargs.get('creationflags'))
            self.assertNotIn('secret', json.dumps(bridge.read_status(TASK_ID)))
    def run_worker(self, payload=b'abcd', length='4', returncode=0, reported_size=4, cancel_on_write=False):
        directory=bridge.task_dir(TASK_ID);directory.mkdir()
        bridge.write_json(directory/'request.json',self.task)
        bridge.write_json(directory/'status.json',{'protocol':2,'taskId':TASK_ID,'status':'queued'})
        response=MagicMock(); response.__enter__.return_value=response
        response.url=self.task['url'];response.status=200
        response.headers=Message();response.headers['Content-Type']='application/octet-stream'
        if length is not None: response.headers['Content-Length']=length
        response.read.side_effect=io.BytesIO(payload).read
        process=MagicMock();process.wait.return_value=returncode;process.poll.return_value=returncode
        if cancel_on_write:
            process.poll.return_value=None
            process.stdin.write.side_effect=lambda chunk:(directory/'cancel.requested').touch()
        result=MagicMock(returncode=0,stdout=json.dumps({'Size':reported_size}).encode())
        with patch.object(bridge.urllib.request,'build_opener') as opener, patch.object(bridge.subprocess,'Popen',return_value=process) as start, patch.object(bridge,'rclone',return_value=result) as remote:
            opener.return_value.open.return_value=response
            bridge.worker(TASK_ID)
            commands=[call.args[0] for call in remote.call_args_list]
        self.assertFalse((directory/'request.json').exists())
        status=bridge.read_status(TASK_ID)
        self.assertNotIn('secret',json.dumps(status))
        return status,start,commands
    def test_cancel_during_streaming_stops_worker_and_does_not_finalize(self):
        state,start,commands=self.run_worker(cancel_on_write=True)
        self.assertEqual(state['status'],'cancelled')
        self.assertEqual(state['errorCode'],'CANCELLED')
        self.assertNotIn('moveto',[c[0] for c in commands])
        start.return_value.terminate.assert_called()
    def test_cancel_queued_task_does_not_start_upload(self):
        with patch.object(bridge.subprocess,'Popen'):
            bridge.handle({'protocol':2,'type':'submit','task':self.task})
        state=bridge.cancel_task(TASK_ID)
        self.assertEqual(state['status'],'cancelling')
        with patch.object(bridge.subprocess,'Popen') as start:
            bridge.worker(TASK_ID)
            start.assert_not_called()
        self.assertEqual(bridge.read_status(TASK_ID)['status'],'cancelled')
    def test_success_only_after_size_check_and_final_rename(self):
        state,start,commands=self.run_worker()
        self.assertEqual(state['status'],'completed')
        self.assertEqual(state['bytesRead'],4)
        self.assertEqual([command[0] for command in commands],['lsf','lsjson','moveto'])
        self.assertIn('--size',start.call_args.args[0])
        self.assertEqual([e['stage'] for e in state['events']],['destination_check','source_connect','streaming','upload_finishing','size_check','finalizing','webdav_complete'])
    def test_browser_size_allows_stream_without_content_length(self):
        self.task['totalBytes']=4
        state,start,commands=self.run_worker(length=None)
        self.assertEqual(state['status'],'completed')
        self.assertEqual(state['sizeSource'],'chrome-download')
        self.assertIn('--size',start.call_args.args[0])
    def test_wrong_browser_size_cannot_finalize(self):
        self.task['totalBytes']=8
        state,_,commands=self.run_worker(length=None)
        self.assertEqual(state['status'],'failed')
        self.assertNotIn('moveto',[c[0] for c in commands])
    def test_invalid_browser_size_is_rejected(self):
        self.task['totalBytes']=True
        state,start,_=self.run_worker(length=None)
        self.assertEqual(state['status'],'failed');start.assert_not_called()
    def test_response_header_takes_priority_over_browser_hint(self):
        self.task['totalBytes']=99
        state,_,_=self.run_worker(length='4')
        self.assertEqual(state['status'],'completed')
        self.assertEqual(state['sizeSource'],'response-header')
    def test_smaller_browser_size_cannot_finalize(self):
        self.task['totalBytes']=2
        state,_,commands=self.run_worker(length=None)
        self.assertEqual(state['status'],'failed')
        self.assertNotIn('moveto',[c[0] for c in commands])
    def test_unknown_size_rejected_without_upload(self):
        state,start,_=self.run_worker(length=None)
        self.assertEqual(state['status'],'failed');start.assert_not_called()
    def test_truncated_source_never_completes(self):
        state,_,commands=self.run_worker(length='8')
        self.assertEqual(state['status'],'failed')
        self.assertNotIn('moveto',[c[0] for c in commands])
        self.assertEqual(state['errorCode'],'SOURCE_TRUNCATED')
        self.assertEqual(state['failedStage'],'streaming')
    def test_remote_size_mismatch_never_finalizes(self):
        state,_,commands=self.run_worker(reported_size=8)
        self.assertEqual(state['status'],'failed')
        self.assertNotIn('moveto',[c[0] for c in commands])

if __name__ == '__main__': unittest.main()
