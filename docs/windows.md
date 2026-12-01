# Windows 预览版

目标：Windows 10/11、Google Chrome、Python 3.10+，使用与系统架构兼容的 rclone 和 CloudDrive2。当前代码尚未在真实 Windows 机器中验收，不能当作稳定版；建议先用测试文件。

## 安装

1. 解压源码到固定目录，在该目录打开 PowerShell。
2. 运行 `.\scripts\setup-windows.ps1`。脚本会查找 python/python3/py；没有合适版本时引导到 Python 官方下载页。安装时启用可用的 Python 命令，安装后重新打开终端。
3. 按向导准备 rclone 和 CloudDrive2。Windows 目前引导官方下载和手动安装；不自动执行第三方下载脚本。CloudDrive2 安装好后自行启动，登录云盘、开启 WebDAV。
4. 创建自定义名称的 WebDAV 连接，选择目录，然后选择 Google Drive、插件或两者。
5. 选择插件路线时，在 Chrome 开发者模式加载 extension 目录，粘贴 ID，安装后在插件中检查连接。

如果系统策略不允许 PowerShell 脚本，可直接使用 Python，不需要全局放宽脚本策略：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -X utf8 -m cloud_download setup
```

配置后使用：

```powershell
& "$env:LOCALAPPDATA\RcloneCloudBridge\bin\cloud-download.cmd" doctor
& "$env:LOCALAPPDATA\RcloneCloudBridge\bin\cloud-download.cmd" tasks
```

## 本机文件

- 数据和版本副本：`%LOCALAPPDATA%\RcloneCloudBridge`
- Chrome manifest：上述目录的 `NativeMessagingHosts\com.rclone.cloud_download.json`
- Chrome 注册：`HKCU\Software\Google\Chrome\NativeMessagingHosts\com.rclone.cloud_download`，默认值指向 manifest。
- 无需管理员权限，不改系统级 HKLM 注册项，不全局修改 PATH。

Native Messaging 采用 Chrome 支持的批处理启动方式，Python 进程使用二进制 stdin/stdout。若企业策略禁用了用户级 host 或 cmd.exe，需由管理员评估策略，程序不会绕过限制。Chrome 的 `.cmd` 启动、中文路径及注册表视图仍需实机验证。

卸载使用 `cloud-download.cmd uninstall`，只注销本项目用户级注册和命令入口，保留配置、历史及程序副本。Windows 数据权限依赖当前用户 LOCALAPPDATA 目录的 NTFS ACL，POSIX chmod 不能替代 Windows ACL；不要把数据目录放到公共可写目录。

依据：[Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)、[Google 官方示例](https://github.com/GoogleChrome/chrome-extensions-samples/tree/main/api-samples/nativeMessaging)。
