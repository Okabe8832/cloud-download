import argparse
import copy
import io
import json
from pathlib import Path
import tempfile
import shutil
import sys
import threading
import time
import unittest
from unittest.mock import patch,MagicMock
from cloud_download import outbound,config

class OutboundTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.p=copy.deepcopy(outbound.TEMPLATE)
        self.p['target'].update(host='192.0.2.10',user='researcher',directory='/data/datasets',knownHostsFile=str(self.root/'known_hosts'))
        (self.root/'known_hosts').write_text('test-only',encoding='utf-8')
        self.p=outbound.validate(self.p)
        self.cfg={'rclone':str(self.root/'rclone'),'rcloneConfig':str(self.root/'rclone.conf')}
        for path in self.cfg.values():Path(path).touch()
    def tearDown(self):self.temp.cleanup()
    def test_template_can_be_planned_without_files_or_network(self):
        p=outbound.validate(outbound.TEMPLATE)
        with patch.object(outbound.subprocess,'run') as call:
            result=outbound.plan(p)
            call.assert_not_called();self.assertFalse(result['networkUsed'])
        with self.assertRaises(outbound.ExportError):outbound.readiness(p,self.cfg)
    def test_targets_file_and_directory_are_unambiguous(self):
        self.assertEqual(outbound.target_for(self.p),'cd_export_target:/data/datasets/')
        p=copy.deepcopy(self.p);p.update(source='my_cloud:/folder/data.zip',sourceKind='file')
        self.assertEqual(outbound.target_for(outbound.validate(p)),'cd_export_target:/data/datasets/data.zip')
    def test_traversal_and_credentials_rejected(self):
        for directory in ('/','relative','/data/../other','/data/./other'):
            p=copy.deepcopy(self.p);p['target']['directory']=directory
            with self.assertRaises(outbound.ExportError):outbound.validate(p)
        p=copy.deepcopy(self.p);p['target']['password']='do-not-store'
        with self.assertRaises(outbound.ExportError):outbound.validate(p)
        p=copy.deepcopy(self.p);p['target']['knownHostsFile']='none'
        with self.assertRaises(outbound.ExportError):outbound.validate(p)
    def test_command_never_moves_deletes_or_stages_locally(self):
        args=outbound.copy_command(self.p,self.cfg)
        self.assertIn('copy',args);self.assertIn('--immutable',args)
        for bad in ('move','sync','delete','--ignore-existing'):self.assertNotIn(bad,args)
        self.assertEqual(args[args.index('--buffer-size')+1],'8M')
        self.assertIn('--dry-run',outbound.copy_command(self.p,self.cfg,True))
    def test_sftp_env_enforces_host_check_and_clears_inherited_overrides(self):
        env=outbound.environment(self.p,{'RCLONE_SFTP_KNOWN_HOSTS_FILE':'none',outbound.PREFIX+'PASS':'oldsecret','PATH':'keep'})
        self.assertNotIn('RCLONE_SFTP_KNOWN_HOSTS_FILE',env)
        self.assertNotIn(outbound.PREFIX+'PASS',env)
        self.assertEqual(env[outbound.PREFIX+'KNOWN_HOSTS_FILE'],self.p['target']['knownHostsFile'])
        self.assertEqual(env[outbound.PREFIX+'DISABLE_HASHCHECK'],'true')
    def test_reserved_remote_prevents_config_option_fallback(self):
        with patch.object(outbound.subprocess,'run',return_value=MagicMock(returncode=0,stdout='cd_export_target:\n')):
            with self.assertRaises(outbound.ExportError):outbound.readiness(self.p,self.cfg)
    def test_readiness_does_not_inject_its_own_remote_into_discovery(self):
        with patch.object(outbound.subprocess,'run',return_value=MagicMock(returncode=0,stdout='my_cloud:\n')) as call:
            outbound.readiness(self.p,self.cfg)
            self.assertNotIn(outbound.PREFIX+'TYPE',call.call_args.kwargs['env'])
    @unittest.skipUnless(shutil.which('rclone'),'optional real rclone local-only check')
    def test_real_rclone_config_discovery_is_offline(self):
        cfg=dict(self.cfg,rclone=shutil.which('rclone'))
        # Empty config and fake known_hosts; no connection or file copy occurs.
        outbound.readiness(self.p,cfg)
    def test_readiness_requires_known_host_file(self):
        Path(self.p['target']['knownHostsFile']).unlink()
        with self.assertRaises(outbound.ExportError):outbound.readiness(self.p,self.cfg)
    def scenario(self,kind='directory',dry=False,fail=False,target_size=42):
        p=copy.deepcopy(self.p)
        if kind=='file':p.update(source='my_cloud:/data.zip',sourceKind='file')
        executions=[]
        def execute(command,env,path,update):
            executions.append(command)
            if fail:raise outbound.ExportError('simulated network failure')
            update(rcloneBytes=42)
        with patch.object(config,'BASE',self.root),patch.object(config,'control_lock',side_effect=lambda:config_lock(self.root)),patch.object(outbound,'readiness'),patch.object(outbound,'check',return_value={'Size':42}),patch.object(outbound,'stat',return_value={'Size':target_size,'IsDir':False}),patch.object(outbound,'execute',side_effect=execute),patch('sys.stdout',new_callable=io.StringIO),patch('sys.stderr',new_callable=io.StringIO):
            result=outbound.run(p,self.cfg,dry)
        status=json.loads(next((self.root/'tasks').glob('*/status.json')).read_text(encoding='utf-8'))
        return result,status,executions
    def test_directory_copy_then_size_check(self):
        result,state,commands=self.scenario()
        self.assertEqual(result,0);self.assertEqual(state['status'],'completed')
        self.assertEqual(len(commands),2);self.assertIn('--one-way',commands[1]);self.assertIn('--size-only',commands[1])
    def test_single_file_size_verification(self):
        result,state,commands=self.scenario(kind='file')
        self.assertEqual(result,0);self.assertIn('copyto',commands[0]);self.assertEqual(len(commands),1)
    def test_single_file_size_mismatch_is_not_success(self):
        result,state,_=self.scenario(kind='file',target_size=41)
        self.assertEqual(result,1);self.assertEqual(state['status'],'failed')
    def test_dry_run_skips_completion_verification(self):
        result,state,commands=self.scenario(dry=True)
        self.assertEqual(result,0);self.assertTrue(state['dryRun']);self.assertEqual(len(commands),1);self.assertIn('--dry-run',commands[0])
    def test_failure_does_not_run_verification(self):
        result,state,commands=self.scenario(fail=True)
        self.assertEqual(result,1);self.assertEqual(state['status'],'failed');self.assertEqual(len(commands),1)
    def test_cancel_marker_stops_process(self):
        task=self.root/'task';task.mkdir();(task/'cancel.requested').touch()
        process=MagicMock();process.stderr=iter([]);process.wait.return_value=0;process.poll.return_value=0
        with patch.object(outbound.subprocess,'Popen',return_value=process):
            with self.assertRaises(KeyboardInterrupt):outbound.execute(['rclone'],{},task/'status.json',lambda **kw:None)
    def test_real_local_child_stops_when_cancel_is_requested(self):
        task=self.root/'task';task.mkdir()
        timer=threading.Timer(0.3,lambda:(task/'cancel.requested').touch())
        started=time.monotonic();timer.start()
        try:
            with self.assertRaises(KeyboardInterrupt):
                outbound.execute([sys.executable,'-c','import time; time.sleep(30)'],dict(outbound.os.environ),task/'status.json',lambda **kw:None)
            self.assertLess(time.monotonic()-started,8)
        finally:timer.cancel();timer.join()

config_lock=config.control_lock
if __name__=='__main__':unittest.main()
