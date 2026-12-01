# 配置与数据

settings.json 保存在用户的 Application Support/RcloneCloudBridge 目录，包含：schemaVersion、version、features（启用的路线）、可选的 extensionId / googleDriveRemote、rclone（可执行文件绝对路径）、rcloneConfig（已有配置文件绝对路径）、remote、destination、python 和 runtime。它不包含云盘密码。

首次发现顺序：命令行参数 → 已有项目配置 → 当前 PATH / Homebrew 常见安装位置。rclone 配置文件通过 `RCLONE_CONFIG` 或 `rclone config file` 发现，而不是假定固定目录。

命令行参数例子（这些是示例值）：

```sh
./scripts/cloud-download setup --non-interactive \
  --rclone /opt/homebrew/bin/rclone \
  --rclone-config "$HOME/.config/rclone/rclone.conf" \
  --remote cloud \
  --destination cloud:/downloads/ \
  --extension-id YOUR_32_LETTER_EXTENSION_ID
```

也可以去掉 non-interactive，由向导逐步询问。新建 WebDAV 连接时交给 rclone 自带配置程序，密码由 rclone 接收，本项目不重复保存。加密的 rclone 配置可能需要你配置兼容的解锁方式；首版不提供密码管理器集成，不建议把解密密码写入浏览器或启动器。

每个后台任务目录 tasks/UUID 中含 status.json、运行前的 request.json 以及可选的取消请求标记。请求可能短暂包含签名 URL，权限限制为当前用户，worker 读取后删除。状态只保留数值统计和预定义错误，不存原始来源 URL 或 rclone 原始日志。任务和历史不自动删除。

程序版本保存在 versions/ 下；settings.previous.json 是上次配置备份。非交互配置适合脚本部署，不能绕过已有任务检查。不要在传输运行时手动修改配置。

`CLOUD_DOWNLOAD_HOME` 用于测试隔离项目数据；Chrome 注册位置和命令目录仍按 HOME 计算。测试若需要完全隔离，必须同时设置临时 HOME。不要仅设置这个环境变量就对生产环境执行 setup。

## 路线选择

`setup` 默认交互询问使用 Google Drive、插件或两者，也可用 `--mode plugin`、`--mode google-drive` 或 `--mode both` 指定。选 Google Drive 时需要 `--google-drive-remote`，不需要扩展 ID；选插件才要求扩展 ID。目标必须是 WebDAV，来源必须是 drive 类型，名称不限定；支持中文、英文、数字、下划线、空格和连字符等。

非交互 Google Drive 路线示例：

```sh
./scripts/cloud-download setup --non-interactive --mode google-drive \
  --remote "我的网盘" --destination "我的网盘:/资料/" \
  --google-drive-remote "研究 Drive"
```

非交互模式不会安装缺少的依赖或打开浏览器，依赖和连接需先准备好。直接选择单一路线会替换项目启用的路线；从插件切换到仅 Google Drive 时注销本项目 Chrome host。选择“两个都配置”可保留两者。`google-drive` 快捷命令在已有插件配置时默认配置两者。

## 安装异常恢复

安装和卸载在同一控制锁内进行。先检查文件归属，再更新配置与启动入口。普通文件写入错误或 Ctrl-C 会触发回滚，恢复本轮操作前的文件内容和权限。若系统权限变化导致恢复也失败，程序会列出未恢复的文件。此机制不是断电或进程被强制终止时的事务保证；这种情况下需核对 settings.previous.json 与已保留的运行副本，再重新执行 setup。

## Windows 与 Linux 路径

Windows 使用 LOCALAPPDATA 下的 RcloneCloudBridge，Linux 使用 XDG_DATA_HOME 下的 cloud-download。详见 windows.md / linux.md。Windows Chrome 注册使用 HKCU，不需要管理员权限；仅有 Google Drive 路线时不注册 host。文件权限在 Windows 上由 NTFS ACL 决定。
