import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cloud_download import config, install, cli, platforms, windows_registry

class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)/'Application Support/Bridge'
        self.hosts=Path(self.temp.name)/'hosts'
        self.bin=Path(self.temp.name)/'bin'
        self.registry=None
        self.registry_read=patch.object(windows_registry,'read',side_effect=lambda:self.registry);self.registry_read.start()
        self.registry_change=patch.object(windows_registry,'change',side_effect=lambda value:setattr(self,'registry',value));self.registry_change.start()
        self.cfg={'extensionId':'a'*32,'rclone':str(self.base/'fake-rclone'),'rcloneConfig':str(self.base/'fake.conf'),'remote':'my_cloud','destination':'my_cloud:/incoming/'}
    def tearDown(self):
        self.registry_read.stop();self.registry_change.stop();self.temp.cleanup()
    def install(self):return install.install(self.cfg,self.base,self.hosts,self.bin)
    def test_install_upgrade_uninstall_preserves_settings_and_history(self):
        first=self.install()
        registration=json.loads((self.hosts/(config.HOST_NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(registration['allowed_origins'],['chrome-extension://'+'a'*32+'/'])
        self.assertEqual(registration['path'],str(self.base/platforms.launcher_name()))
        self.assertTrue(os.access(self.base/platforms.launcher_name(),os.X_OK))
        if not platforms.WINDOWS:self.assertEqual((self.base/'settings.json').stat().st_mode & 0o777,0o600)
        history=self.base/'tasks/id/status.json';history.parent.mkdir(parents=True)
        history.write_text('{"status":"completed"}', encoding='utf-8')
        second=self.install()
        self.assertNotEqual(first['runtime'],second['runtime'])
        self.assertEqual(config.load(self.base)['destination'],'my_cloud:/incoming/')
        install.uninstall(self.base,self.hosts,self.bin)
        self.assertTrue(history.exists());self.assertTrue((self.base/'settings.json').exists())
        self.assertFalse((self.base/platforms.launcher_name()).exists())
        self.assertFalse((self.hosts/(config.HOST_NAME+'.json')).exists())
        self.assertFalse((self.bin/platforms.command_name()).exists())
    def test_active_tasks_block_changes(self):
        self.install()
        history=self.base/'tasks/id/status.json';history.parent.mkdir(parents=True)
        history.write_text('{"status":"running"}', encoding='utf-8')
        original=(self.base/'settings.json').read_bytes()
        for action in (self.install,lambda:install.uninstall(self.base,self.hosts,self.bin)):
            with self.assertRaises(ValueError):action()
        self.assertEqual(original,(self.base/'settings.json').read_bytes())
    def test_unrelated_launcher_is_not_overwritten(self):
        self.bin.mkdir();(self.bin/platforms.command_name()).write_text('my existing command', encoding='utf-8')
        with self.assertRaises(ValueError):self.install()
        self.assertEqual((self.bin/platforms.command_name()).read_text(encoding='utf-8'),'my existing command')
    def test_failed_upgrade_restores_every_entry_and_configuration(self):
        self.install()
        paths=[self.base/'settings.json',self.base/'settings.previous.json',self.base/platforms.launcher_name(),self.bin/platforms.command_name(),self.hosts/(config.HOST_NAME+'.json')]
        before={p:p.read_bytes() if p.exists() else None for p in paths}
        versions=set((self.base/'versions').iterdir())
        real=install.replace_file
        failed=False
        def write(path,data,mode):
            nonlocal failed
            if path==paths[-1] and not failed:
                failed=True
                raise OSError('simulated disk error')
            real(path,data,mode)
        self.cfg['extensionId']='b'*32
        with patch.object(install,'replace_file',side_effect=write):
            with self.assertRaises(OSError):self.install()
        self.assertEqual(before,{p:p.read_bytes() if p.exists() else None for p in paths})
        self.assertEqual(versions,set((self.base/'versions').iterdir()))
    def test_failed_uninstall_restores_registration(self):
        self.install()
        command=self.bin/platforms.command_name()
        manifest=self.hosts/(config.HOST_NAME+'.json')
        saved=manifest.read_bytes()
        real=install.replace_file
        failed=False
        def remove(path,data,mode):
            nonlocal failed
            if path==command and data is None and not failed:
                failed=True;raise OSError('simulated delete failure')
            real(path,data,mode)
        with patch.object(install,'replace_file',side_effect=remove):
            with self.assertRaises(OSError):install.uninstall(self.base,self.hosts,self.bin)
        self.assertEqual(manifest.read_bytes(),saved)
        self.assertTrue(command.exists());self.assertTrue((self.base/platforms.launcher_name()).exists())
    @unittest.skipIf(platforms.WINDOWS,'Windows symlink creation may require elevation')
    def test_symlink_destination_is_not_followed(self):
        self.install()
        original=(self.base/'settings.json').read_bytes()
        other=Path(self.temp.name)/'unrelated';other.write_text('keep me', encoding='utf-8')
        (self.base/platforms.launcher_name()).unlink();(self.base/platforms.launcher_name()).symlink_to(other)
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(other.read_text(encoding='utf-8'),'keep me')
        self.assertEqual((self.base/'settings.json').read_bytes(),original)
    def test_keyboard_interrupt_rolls_back_route_change(self):
        self.install()
        settings_before=(self.base/'settings.json').read_bytes()
        manifest=self.hosts/(config.HOST_NAME+'.json')
        manifest_before=manifest.read_bytes()
        real=install.replace_file
        interrupted=False
        def write(path,data,mode):
            nonlocal interrupted
            if path==manifest and not interrupted:
                interrupted=True;raise KeyboardInterrupt()
            real(path,data,mode)
        self.cfg.update(features=['google-drive'],googleDriveRemote='my_source')
        with patch.object(install,'replace_file',side_effect=write):
            with self.assertRaises(KeyboardInterrupt):self.install()
        self.assertEqual((self.base/'settings.json').read_bytes(),settings_before)
        self.assertEqual(manifest.read_bytes(),manifest_before)
        self.assertTrue((self.base/platforms.launcher_name()).exists())
    def test_target_boundary_and_root_are_explicit_config(self):
        self.assertEqual(config.allowed_target('my_cloud:/incoming/sub/',self.cfg),'my_cloud:/incoming/sub/')
        for target in ('my_cloud:/incoming-sibling/','other:/incoming/','my_cloud:/incoming/../','my_cloud:/incoming/./'):
            with self.assertRaises(ValueError):config.allowed_target(target,self.cfg)
        root=dict(self.cfg,destination='my_cloud:/')
        self.assertEqual(config.allowed_target('my_cloud:/',root),'my_cloud:/')
    def test_installed_native_origin_and_protocol_without_network(self):
        self.install()
        import subprocess,struct
        request=json.dumps({'protocol':999,'type':'ping'}).encode()
        env={**os.environ,'CLOUD_DOWNLOAD_HOME':str(self.base)}
        def launch(origin):
            return subprocess.run([str(self.base/platforms.launcher_name()),origin],input=struct.pack('=I',len(request))+request,capture_output=True,env=env,timeout=5)
        result=launch('chrome-extension://'+'a'*32+'/')
        self.assertEqual(result.returncode,0,result.stderr)
        reply=json.loads(result.stdout[4:]);self.assertEqual(reply['status'],'error')
        self.assertEqual(launch('chrome-extension://'+'b'*32+'/').stdout,b'')
    def test_doctor_missing_configuration_never_starts_transfer(self):
        with patch.object(cli.config,'load',return_value={}),patch.object(cli,'discover_rclone',side_effect=ValueError('missing')),patch('sys.stdout',new_callable=io.StringIO) as output:
            self.assertEqual(cli.doctor(True),1)
            result=json.loads(output.getvalue());self.assertTrue(any(not c['ok'] for c in result['checks']))
    def test_directory_picker_navigates_before_selecting(self):
        with patch.object(cli,'directories',side_effect=[['incoming'],['nested']]),patch('builtins.input',side_effect=['1','0']),patch('sys.stdout',new_callable=io.StringIO):
            self.assertEqual(cli.choose_directory('fake','fake','my_cloud'),'my_cloud:/incoming/')

if __name__=='__main__':unittest.main()
