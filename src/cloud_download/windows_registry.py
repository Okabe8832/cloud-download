"""Current-user Chrome registration only; no administrator privileges."""
from .config import HOST_NAME

KEY=r'Software\Google\Chrome\NativeMessagingHosts' + chr(92) + HOST_NAME

def read():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,KEY,0,winreg.KEY_READ) as key:
            return winreg.QueryValueEx(key,None)[0]
    except FileNotFoundError:return None

def write(value):
    import winreg
    if value is None:
        try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,KEY)
        except FileNotFoundError:pass
    else:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,KEY) as key:
            winreg.SetValueEx(key,None,0,winreg.REG_SZ,str(value))

def change(value):
    previous=read()
    try:write(value)
    except OSError:
        write(previous)
        raise
