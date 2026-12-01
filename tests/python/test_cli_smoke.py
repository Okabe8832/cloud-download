"""End-to-end CLI installation in a disposable HOME; never touches real rclone."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]

@unittest.skipUnless(platform.system() in ('Darwin','Linux'),'POSIX installer smoke test')
class CliSmokeTests(unittest.TestCase):
    def test_fresh_install_doctor_upgrade_uninstall(self):
        with tempfile.TemporaryDirectory(prefix='cloud-download-test-') as directory:
            home=Path(directory)/'isolated home';home.mkdir()
            base=home/'Library/Application Support/RcloneCloudBridge'
            fake=home/'fake rclone'
            fake.write_text('#!'+sys.executable+'\n'+'''import json,sys
args=sys.argv[1:]
if 'listremotes' in args: print(json.dumps([{'name':'example_cloud','type':'webdav'},{'name':'my drive','type':'drive'}]) if '--json' in args else 'example_cloud: webdav\\nmy drive: drive')
elif 'lsjson' in args: print(json.dumps([{'Name':'incoming','IsDir':True}]))
elif 'lsf' in args: print('incoming/')
elif 'version' in args: print('rclone fake-test-only')
else: sys.exit(2)
''', encoding='utf-8')
            fake.chmod(0o700)
            rc=home/'rclone test.conf';rc.write_text('test-only-no-credentials', encoding='utf-8')
            env={**os.environ,'HOME':str(home),'CLOUD_DOWNLOAD_HOME':str(base),'PYTHONPATH':str(ROOT/'src')}
            env.pop('RCLONE_CONFIG',None)
            def command(*args, installed=False):
                prefix=[str(home/'.local/bin/cloud-download')] if installed else [sys.executable,'-m','cloud_download']
                process=subprocess.run(prefix+list(args),env=env,cwd=home,capture_output=True,text=True,timeout=15)
                self.assertEqual(process.returncode,0,process.stdout+process.stderr)
                return process.stdout
            args=('setup','--non-interactive','--rclone',str(fake),'--rclone-config',str(rc),'--remote','example_cloud','--destination','example_cloud:/incoming/','--extension-id','a'*32)
            # A fresh Google-only installation must work with no extension ID.
            command(*args[:-2],'--mode','google-drive','--google-drive-remote','my drive')
            self.assertFalse((home/('.config/google-chrome/NativeMessagingHosts/com.rclone.cloud_download.json' if platform.system()=='Linux' else 'Library/Application Support/Google/Chrome/NativeMessagingHosts/com.rclone.cloud_download.json')).exists())
            first_cfg=json.loads((base/'settings.json').read_text(encoding='utf-8'))
            self.assertNotIn('extensionId',first_cfg)
            self.assertEqual(first_cfg['features'],['google-drive'])
            command(*args,'--mode','plugin')
            checks=json.loads(command('doctor','--json',installed=True))
            self.assertTrue(all(item['ok'] for item in checks['checks']))
            command(*args,'--mode','plugin')
            self.assertTrue((base/'settings.previous.json').exists())
            command(*args,'--mode','google-drive','--google-drive-remote','my drive')
            self.assertFalse((home/('.config/google-chrome/NativeMessagingHosts/com.rclone.cloud_download.json' if platform.system()=='Linux' else 'Library/Application Support/Google/Chrome/NativeMessagingHosts/com.rclone.cloud_download.json')).exists())
            cfg=json.loads((base/'settings.json').read_text(encoding='utf-8'))
            self.assertEqual(cfg['features'],['google-drive'])
            self.assertNotIn('extensionId',cfg)
            checks=json.loads(command('doctor','--json',installed=True))
            self.assertTrue(all(item['ok'] for item in checks['checks']))
            self.assertFalse(any(item['check']=='Chrome 本地连接' for item in checks['checks']))
            command('uninstall','--yes',installed=True)
            self.assertFalse((home/'.local/bin/cloud-download').exists())
            self.assertTrue((base/'settings.json').exists())
            self.assertEqual(rc.read_text(encoding='utf-8'),'test-only-no-credentials')

if __name__=='__main__':unittest.main()
