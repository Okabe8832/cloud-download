import io
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock, patch
from cloud_download import onboarding, config, cli

class OnboardingTests(unittest.TestCase):
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_missing_rclone_opens_official_page_and_rechecks(self,_):
        discover=MagicMock(side_effect=[ValueError('missing'),'/new/rclone'])
        with patch.object(onboarding.shutil,'which',return_value=None),patch.object(onboarding.webbrowser,'open') as browser,patch.object(onboarding.subprocess,'run') as run:
            result=onboarding.prepare_rclone(discover,MagicMock(side_effect=['1','']))
            self.assertEqual(result,'/new/rclone');browser.assert_called_once_with(onboarding.RCLONE_URL)
            run.assert_not_called()
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_brew_install_requires_yes_and_is_never_used_if_rclone_exists(self,_):
        with patch.object(onboarding.shutil,'which',return_value='/brew'),patch.object(onboarding.subprocess,'run',return_value=MagicMock(returncode=0)) as run:
            discover=MagicMock(side_effect=[ValueError('missing'),'/new/rclone'])
            onboarding.prepare_rclone(discover,MagicMock(side_effect=['2','no']))
            run.assert_not_called()
            discover=MagicMock(side_effect=[ValueError('missing'),'/new/rclone'])
            onboarding.prepare_rclone(discover,MagicMock(side_effect=['2','yes']))
            run.assert_called_once_with(['/brew','install','rclone'])
            run.reset_mock()
            onboarding.prepare_rclone(MagicMock(return_value='/already/rclone'),MagicMock())
            run.assert_not_called()
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_missing_cloud_app_guides_download_then_webdav_confirmation(self,_):
        with patch.object(onboarding,'cloud_apps',return_value=[]),patch.object(onboarding.webbrowser,'open') as browser:
            onboarding.prepare_clouddrive(MagicMock(side_effect=['1','','3','yes']))
            browser.assert_called_once_with(onboarding.CLOUDDRIVE_URL)
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_create_webdav_then_select_custom_unicode_name(self,_):
        invoke=MagicMock(side_effect=['[]','[{"name":"我的网盘","type":"webdav"}]'])
        with patch.object(onboarding.subprocess,'run',return_value=MagicMock(returncode=0)) as run:
            chosen=onboarding.choose_remote('/rclone','/config','webdav',MagicMock(side_effect=['new','我的网盘']),invoke)
            self.assertEqual(chosen,'我的网盘')
            run.assert_called_once_with(['/rclone','--config','/config','config'])
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_wrong_remote_type_is_not_accepted(self,_):
        invoke=MagicMock(return_value='[{"name":"driveSource","type":"drive"},{"name":"cloudTarget","type":"webdav"}]')
        chosen=onboarding.choose_remote('/rclone','/config','webdav',MagicMock(side_effect=['driveSource','cloudTarget']),invoke)
        self.assertEqual(chosen,'cloudTarget')
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_route_choices(self,_):
        for answer,expected in [('1',['google-drive']),('2',['plugin']),('3',['google-drive','plugin'])]:
            self.assertEqual(onboarding.choose_route(lambda *args:answer),expected)
    def test_google_only_requires_no_extension_id(self):
        cfg={'rclone':str(Path.cwd()/'fake-rclone'),'rcloneConfig':str(Path.cwd()/'fake.conf'),'remote':'我的网盘','destination':'我的网盘:/下载/','features':['google-drive'],'googleDriveRemote':'研究 drive'}
        checked=config.validate_settings(cfg)
        self.assertNotIn('extensionId',checked)
        with self.assertRaises(ValueError):config.validate_settings(dict(cfg,features=['plugin']))
    @patch('sys.stdout',new_callable=io.StringIO)
    def test_setup_google_route_skips_extension_prompt(self,_):
        from argparse import Namespace
        args=Namespace(rclone=None,rclone_config='/config',remote=None,destination=None,extension_id=None,google_drive_remote=None,non_interactive=False,mode=None)
        with patch.object(cli.platform,'system',return_value='Darwin'),patch.object(cli.config,'load',return_value={}),patch.object(onboarding,'prepare_rclone',return_value=str(Path.cwd()/'fake-rclone')),patch.object(onboarding,'prepare_clouddrive'),patch.object(onboarding,'choose_remote',side_effect=['my_cloud','my_drive']),patch.object(cli,'choose_directory',return_value='my_cloud:/incoming/'),patch.object(onboarding,'choose_route',return_value=['google-drive']),patch.object(onboarding,'remote_catalog',return_value={'my_cloud':'webdav','my_drive':'drive'}),patch.object(cli,'directories',return_value=[]),patch.object(cli,'prompt') as prompt,patch('cloud_download.install.install') as install:
            cli.setup(args)
            prompt.assert_not_called()
            self.assertNotIn('extensionId',install.call_args.args[0])
            self.assertEqual(install.call_args.args[0]['features'],['google-drive'])

if __name__=='__main__':unittest.main()
