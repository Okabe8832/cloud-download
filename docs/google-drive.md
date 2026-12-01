# Google Drive 路线

这条路线使用 Google Drive API 作为来源，通过 rclone 把文件送入已配置的 WebDAV 目标，与 Chrome 下载接管独立。

## 创建或选择连接

首次 setup 的路线菜单选 Google Drive，或之后运行：

```sh
./scripts/cloud-download google-drive
```

向导列出已有的 `drive` 类型连接，也可输入 new 创建：

1. 在 rclone 配置界面选 New remote，自行命名，例如 `研究 Drive`。
2. 存储类型选择 `drive`。
3. 按 rclone 提示配置 OAuth 客户端信息和所需访问范围。如果需要自建 Google Cloud 项目与 OAuth 客户端，按 [rclone 官方教程](https://rclone.org/drive/#making-your-own-client-id) 操作，启用 Google Drive API，并创建适用于桌面应用的 OAuth 客户端。
4. 选择浏览器授权，在浏览器中登录自己的 Google 账户，完成出现的二步验证和授权确认。
5. 若 OAuth 应用处于测试状态，按 Google 的要求设置有权测试的账户。
6. 授权成功后保存连接、退出 rclone 配置界面，在项目向导选择刚创建的名称。

向导随后检查来源和目标的读取权限，记录两端名称。仅检查读取权限，不会自动迁移任何文件。Google 授权凭据继续由 rclone 保存在其配置中。

## 配置之后怎样迁移

目前这条路线完成的是配置、授权引导和连接检查，尚未提供独立的图形迁移任务入口。可以使用 rclone 命令迁移。例如以下名称和路径仅为示例，应替换成自己的实际值：

```sh
# 先预览要复制的文件，不实际上传
rclone copy "研究 Drive:datasets" "我的网盘:/资料/datasets/" --dry-run

# 确认路径与范围后，执行复制并显示进度
rclone copy "研究 Drive:datasets" "我的网盘:/资料/datasets/" --progress
```

如果使用自定义 rclone 配置位置，两条命令都需添加 `--config "你的配置文件路径"`。`copy` 可能更新目标中同名但不同的文件；建议先选择一个新的目标子目录，检查 dry-run 结果再执行。分享链接/文件 ID 与正常目录路径不同，本版没有新增分享 ID 的自动迁移入口。

Google Drive 来源配置不是 Chrome 插件支持 Google Drive 网页下载的声明。插件当前的网站支持范围仍以 README 为准。
