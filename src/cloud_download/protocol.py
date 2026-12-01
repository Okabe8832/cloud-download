"""Native protocol probe, used only for read-only doctor checks."""
import json
import struct
import subprocess

def call_native(launcher, extension_id, request):
    payload=json.dumps(request).encode()
    process=subprocess.run([launcher,f'chrome-extension://{extension_id}/'],input=struct.pack('=I',len(payload))+payload,capture_output=True,timeout=10)
    if process.returncode or len(process.stdout)<4:raise ValueError('本地程序无法启动或没有返回协议消息。')
    length=struct.unpack('=I',process.stdout[:4])[0]
    if length>1024*1024 or len(process.stdout)!=length+4:raise ValueError('本地程序回复格式不正确。')
    return json.loads(process.stdout[4:])
