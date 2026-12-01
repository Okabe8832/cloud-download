import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from cloud_download import platforms, install

class PlatformTests(unittest.TestCase):
    def test_platform_paths(self):
        with patch.dict(os.environ,{'LOCALAPPDATA':'/test/local','XDG_DATA_HOME':'/test/data','XDG_CONFIG_HOME':'/test/config'}):
            self.assertEqual(platforms.data_root('Windows'),Path('/test/local/RcloneCloudBridge'))
            self.assertEqual(platforms.data_root('Linux'),Path('/test/data/cloud-download'))
            self.assertEqual(platforms.host_directory(Path('/base'),'Linux'),Path('/test/config/google-chrome/NativeMessagingHosts'))
    def test_windows_launcher_quotes_spaces_and_disables_expansion(self):
        script=platforms.launcher_script(r'C:\用户目录\Project %name%!\entry.py','native',r'C:\Program Files\Python\python.exe',windows=True)
        self.assertIn('DisableDelayedExpansion',script)
        self.assertIn('%%name%%',script)
        self.assertIn('"C:\\Program Files\\Python\\python.exe" -X utf8',script)
        self.assertIn('native %*',script)
    def test_registry_failure_rolls_back_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'manifest.json';path.write_bytes(b'old')
            def fail():raise OSError('registry unavailable')
            with self.assertRaises(OSError):install.commit_files([(path,b'new',0o600)],fail)
            self.assertEqual(path.read_bytes(),b'old')
    def test_process_probe_never_terminates_process(self):
        process=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'])
        try:
            self.assertTrue(platforms.process_alive(process.pid))
            self.assertIsNone(process.poll())
        finally:
            process.terminate();process.wait()
        self.assertFalse(platforms.process_alive(process.pid))

if __name__=='__main__':unittest.main()
