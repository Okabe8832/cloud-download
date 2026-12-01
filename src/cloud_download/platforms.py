"""Platform-specific paths and process primitives."""
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys

SYSTEM=platform.system()
WINDOWS=SYSTEM=='Windows'

def data_root(system=SYSTEM):
    if system=='Windows':return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'RcloneCloudBridge'
    if system=='Linux':return Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'cloud-download'
    return Path.home()/'Library/Application Support/RcloneCloudBridge'

def host_directory(base, system=SYSTEM):
    if system=='Windows':return base/'NativeMessagingHosts'
    if system=='Linux':return Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'google-chrome/NativeMessagingHosts'
    return Path.home()/'Library/Application Support/Google/Chrome/NativeMessagingHosts'

def bin_directory(base):
    return base/'bin' if WINDOWS else Path.home()/'.local/bin'

def launcher_name():return 'launch.cmd' if WINDOWS else 'launch.sh'
def command_name():return 'cloud-download.cmd' if WINDOWS else 'cloud-download'

def launcher_script(entry, mode, python=None, windows=WINDOWS):
    python=python or sys.executable
    if windows:
        def quote(value):
            value=str(value)
            if any(c in value for c in '\r\n"'):raise ValueError('安装路径含不支持的字符。')
            return '"'+value.replace('%','%%')+'"'
        return ('@echo off\r\nrem cloud-download managed launcher\r\nsetlocal DisableDelayedExpansion\r\nchcp 65001 >nul\r\n'
                +quote(python)+' -X utf8 '+quote(entry)+' '+mode+' %*\r\n')
    return '#!/bin/sh\n# cloud-download managed launcher\nexec '+shlex.quote(python)+' -X utf8 '+shlex.quote(str(entry))+' '+mode+' "$@"\n'

def detached_options():
    if WINDOWS:return {'creationflags':subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session':True}

def process_alive(pid):
    if not WINDOWS:
        try:os.kill(pid,0);return True
        except ProcessLookupError:return False
        except PermissionError:return True
    # os.kill(pid, 0) is NOT a safe existence probe on Windows.
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle:return ctypes.get_last_error()!=87
    try:
        code=wintypes.DWORD()
        return not kernel.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value==259
    finally:kernel.CloseHandle(handle)

def binary_stdio():
    if WINDOWS:
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(),os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(),os.O_BINARY)
