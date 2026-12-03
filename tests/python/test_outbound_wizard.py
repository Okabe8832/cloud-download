import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,MagicMock
from cloud_download import config,outbound,outbound_wizard as wizard

class WizardTests(unittest.TestCase):
    def test_ssh_parser_extracts_parameters_without_running_commands(self):
        with patch.object(wizard.subprocess,'run') as run:
            value=wizard.parse_ssh('ssh -p 2222 -i /tmp/key alice@192.0.2.10')
            self.assertEqual(value,{'port':2222,'keyFile':'/tmp/key','user':'alice','host':'192.0.2.10'})
            run.assert_not_called()
        for text in ('ssh host-alias','ssh alice@host rm -rf /','ssh -J gateway alice@host','curl example.com'):
            with self.assertRaises(ValueError):wizard.parse_ssh(text)
    def test_offline_wizard_saves_plan_without_connecting(self):
        with tempfile.TemporaryDirectory() as temp:
            answers=['2','laboratory','','workstation.invalid','22','CHANGE_ME','1','~/.ssh/known_hosts','cloud:/data/','1','/data/CHANGE_ME','yes']
            with patch.object(config,'BASE',Path(temp)),patch.object(config,'load',return_value={}),patch.object(wizard,'ask',side_effect=answers),patch.object(wizard.subprocess,'run') as network,patch('sys.stdout',new_callable=io.StringIO):
                self.assertEqual(wizard.wizard(),0);network.assert_not_called()
            file=next(Path(temp).rglob('*.outbound.local.json'))
            profile=outbound.load_profile(file)
            self.assertEqual(profile['source'],'cloud:/data/')
    def test_browse_selects_a_file(self):
        with patch.object(wizard,'listing',return_value=[{'Name':'sample.zip','IsDir':False}]),patch.object(wizard,'ask',return_value='1'),patch('sys.stdout',new_callable=io.StringIO):
            self.assertEqual(wizard.browse({}, {}, 'cloud:/'),('cloud:/sample.zip','file'))
    def test_password_is_sent_on_stdin_and_not_written_to_profile(self):
        p=copy.deepcopy(outbound.TEMPLATE);p['target']['auth']='password'
        before=json.dumps(p)
        with patch.object(outbound.getpass,'getpass',return_value='not-a-real-password'),patch.object(outbound.subprocess,'run',return_value=MagicMock(returncode=0,stdout='opaque\n')) as call:
            env=outbound.auth_environment(p,{'rclone':'rclone'})
            self.assertEqual(call.call_args.args[0],['rclone','obscure','-'])
            self.assertEqual(call.call_args.kwargs['input'],'not-a-real-password\n')
            self.assertEqual(env[outbound.PREFIX+'PASS'],'opaque')
            self.assertEqual(json.dumps(p),before)
    def test_online_selection_runs_only_the_confirmed_mode(self):
        from cloud_download import cli
        for action in ('1','2'):
            with self.subTest(action=action),tempfile.TemporaryDirectory() as temp:
                answers=['1','lab','ssh alice@192.0.2.10','1','~/.ssh/known_hosts','cloud','/','yes',action]
                with patch.object(config,'BASE',Path(temp)),patch.object(config,'load',return_value={'rclone':'fake','rcloneConfig':'fake.conf'}),patch.object(wizard,'ask',side_effect=answers),patch.object(cli,'discover_rclone',return_value='fake'),patch.object(cli,'invoke',return_value='cloud:\n'),patch.object(outbound,'readiness'),patch.object(wizard,'browse',side_effect=[('cloud:/data.zip','file'),('cd_export_target:/data/incoming/','directory')]),patch.object(outbound,'run',return_value=0) as run,patch('sys.stdout',new_callable=io.StringIO):
                    self.assertEqual(wizard.wizard(),0)
                    self.assertEqual(run.call_args.args[0]['source'],'cloud:/data.zip')
                    self.assertEqual(run.call_args.args[0]['target']['directory'],'/data/incoming')
                    self.assertEqual(run.call_args.kwargs.get('dry_run',False),action=='1')
    def test_delivery_distinguishes_simulation_and_actual_size_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            for state in ({'taskId':'x','status':'completed','dryRun':True},{'taskId':'x','status':'completed','dryRun':False},{'taskId':'x','status':'failed','dryRun':False}):
                outbound.write_delivery(path,outbound.TEMPLATE,state)
                report=json.loads((path/'delivery.json').read_text(encoding='utf-8'))
                self.assertEqual(report['sizeCheckPassed'],state['status']=='completed' and not state['dryRun'])
                self.assertFalse(report['userConfirmedOnServer'])
                self.assertFalse(report['contentHashChecked'])

if __name__=='__main__':unittest.main()
