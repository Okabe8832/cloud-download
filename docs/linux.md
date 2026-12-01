# Linux 预览版

目标：有 Python 3.10+ 的桌面 Linux，优先按 Ubuntu/Debian 的普通桌面环境验收。尚未在真实 Linux Chrome 和云盘上验证。默认注册 Google Chrome；Chromium、Snap/Flatpak 沙盒浏览器没有声明支持。

```sh
bash scripts/setup-linux.sh
```

Python 请使用发行版包管理器安装。rclone 由向导引导到官方安装说明，已有安装直接复用。CloudDrive2 按官网安装适用的核心服务或 Docker，也可以连接另一台设备上的 WebDAV 服务。CloudDrive2 启动、云盘登录、授权及 WebDAV 开启仍由用户完成。

后续流程与 macOS 一致：选择/创建 WebDAV 连接，自定名称，选择保存目录，再选 Google Drive、插件或两者。

- 数据：`$XDG_DATA_HOME/cloud-download`，默认 `~/.local/share/cloud-download`。
- Chrome host：`$XDG_CONFIG_HOME/google-chrome/NativeMessagingHosts`，默认 `~/.config/google-chrome/NativeMessagingHosts`。
- 命令：`~/.local/bin/cloud-download`，无需 root，不改系统级目录。
- 没有图形浏览器时，向导会打印官方下载地址。Google Drive 的无浏览器授权需按 rclone 官方远程授权流程操作；Chrome 插件路线需要可用的桌面 Chrome，不能在纯 SSH 会话中完成。

当前不提供 systemd 常驻服务、Docker 一键部署或容器内 Chrome host 注册。后台任务作为用户独立进程运行；系统关机或用户会话清理可能结束任务，需要手动处理失败状态。

[CloudDrive2 官方下载](https://www.clouddrive2.com/download.html) · [rclone 安装说明](https://rclone.org/install/)
