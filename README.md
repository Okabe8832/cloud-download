# Cloud Download

在电脑上配置 rclone 与 CloudDrive2，用于 Google Drive 文件迁移，或通过 Chrome 插件接管网页下载。

**macOS / Windows / Linux 公开预览版 · 0.9.1 · MIT**

本项目包含 Chrome 扩展、Python 本地程序及安装向导。已有原型在 Apple Silicon Mac 上跑通 GitHub Release 文件传输；本次通用安装版本仍需真实用户验收。Intel Mac 尚未实机验证。Windows 和 Linux 已实现安装适配，但尚未在真实系统中完成 Chrome 和云盘验收。GitHub Actions 已配置三平台测试，尚未远程运行。

```text
网页点击下载 → 扩展暂停并等待确认 → 本地任务进程 → rclone → CloudDrive2 → 云盘
```

## 从零开始

无需提前配置 rclone，也无需先安装插件。下载并解压项目，在项目根目录运行：

```sh
# macOS
bash scripts/setup-macos.sh

# Linux
bash scripts/setup-linux.sh
```

Windows 请在 PowerShell 中运行：

```powershell
.\scripts\setup-windows.ps1
```

若策略不允许脚本，可直接用 Python 入口，不需要全局修改执行策略：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -X utf8 -m cloud_download setup
```

[Windows 安装说明](docs/windows.md) · [Linux 安装说明](docs/linux.md)

向导按下面的顺序引导：

1. **Python**：需要 3.10+。缺少或版本较旧时，可选择打开官方安装页面，安装后重新运行脚本。
2. **rclone**：已有安装直接复用。未找到时可打开官方说明；若已有 Homebrew，可确认后由向导执行 `brew install rclone`，也可手动指定安装路径。
3. **CloudDrive2**：引导官方下载、打开已安装的应用，或使用另一台设备上已有的 WebDAV 服务。用户在 CloudDrive2 中完成云盘登录、授权、开启 WebDAV。
4. **WebDAV 连接**：选择已有连接，或进入 rclone 配置界面新建。名称由用户自定，填写实际服务地址、用户名和密码。向导只将 `webdav` 类型连接列为目标，不会把 Google Drive 来源误当成目标。
5. **保存目录**：浏览目录并选择文件存放位置，不需要猜路径。
6. **选择使用路线**：
   - **Google Drive → 云盘**：创建或选择 `drive` 类型来源连接，在浏览器完成授权。不需要插件 ID，也不注册 Chrome 本地连接。
   - **Chrome 网页下载插件**：此时才引导安装 Chrome 扩展、填写 ID、注册本地程序。
   - **两个都配置**：完成两条路线，共用已配置的 WebDAV 目标。

详细步骤：[新用户安装教程](docs/first-run.md)。用户名、密码和 Google 授权由对应软件处理，不会写入本项目源码。CloudDrive2 和账号登录不是静默自动安装/配置，需要用户操作。

插件路线需要 Chrome 116+。在 `chrome://extensions` 中启用开发者模式，加载 **extension** 文件夹。安装后检查连接、开启接管并保存设置，再去网页点击下载。

macOS/Linux 的命令安装到 `~/.local/bin/cloud-download`；Windows 安装到 `%LOCALAPPDATA%\RcloneCloudBridge\bin\cloud-download.cmd`，也可使用项目中的 `./scripts/cloud-download`。运行时不需要 Node.js。保存目录是配置的范围边界；需要换位置可运行 configure。向导的只读检查不能证明写权限，需要用自己的文件测试。

## 命令

```sh
./scripts/cloud-download setup          # 首次配置或更新安装副本
./scripts/cloud-download configure      # 修改连接、目录、插件 ID
./scripts/cloud-download doctor         # 只读环境诊断，不上传文件
./scripts/cloud-download tasks          # 查看后台任务
./scripts/cloud-download cancel UUID    # 请求取消后台传输
./scripts/cloud-download google-drive   # 配置 Google Drive 路线，保留已配置的插件功能
./scripts/cloud-download uninstall      # 注销入口，保留配置与历史
```

**两条路线独立。** Google Drive 路线保存来源连接和目标目录，并检查读取权限；配置完成不会自动迁移文件。实际迁移暂时通过 rclone 命令完成，参见 [Google Drive 使用说明](docs/google-drive.md)。插件本身不接管 Google Drive 网页下载。

## 迁出到实验室工作站（开发预览）

新增方案 1：云盘 → 电脑上的 rclone → SFTP/SSH → 工作站。运行主脚本可从菜单选择“迁出”，也可直接进入交互向导：

```sh
./scripts/cloud-download
# 或
./scripts/cloud-download outbound
```

向导支持粘贴简单的 SSH 直连命令、逐项填连接信息、在线浏览云盘文件和工作站目录，确认后执行并生成本地交付报告。不再要求先编辑 JSON。当前文件格式保持原样，不自动解压或转换。

现在没有工作站也可以生成模板和离线预览：

```sh
./scripts/cloud-download outbound template --output lab.outbound.local.json
./scripts/cloud-download outbound plan --profile lab.outbound.local.json
```

有 SSH 环境后再进行只读连接检查、在线 dry-run 和真实传输。当前没有实际工作站验收，不会自动部署到服务器或修改已有云盘配置。详见 [迁出说明](docs/outbound.md)。

## 支持范围

- 支持已适配的 GitHub 公开 Release 附件、归档及 raw 文件；不是通用网站下载器。优先使用来源响应的 `Content-Length`；缺少该响应头时，可使用 Chrome 提供的正整数文件大小，并核对实际读取量。两端都没有可用大小时仍拒绝，大小不匹配时不完成最终文件命名。
- 不采集 Cookie、Authorization 或 POST 正文；不支持私有仓库、登录下载、一次性链接保证或 `blob:` 文件。
- Chrome 下载开始后才尝试暂停。很小的文件可能提前完成，不能保证浏览器零字节落盘。
- 源文件通过有限缓冲传给 rclone，不保存完整本地副本。**CloudDrive2 的缓存仍可能占用磁盘，本项目没有限制整条链路的磁盘占用。**
- “传输完成”表示 WebDAV 接收成功、文件大小核对通过并完成命名；最终云盘同步由 CloudDrive2 管理。没有做远端内容哈希校验。
- 关闭插件窗口，后台传输继续。重新打开窗口后会查询状态并取消已完成任务对应的暂停下载。
- “取消传输”停止后台任务，保留原浏览器下载。网络等待时可能需要约 30 秒或更久才能响应。取消/失败可能留下 `.uploading` 文件，不自动删除；没有断点恢复或自动重试。
- 输出文件名附加任务 UUID，避免覆盖。任务记录不会自动清理。

## 更新、卸载与隐私

更新源码后重新运行 `setup`，再刷新 Chrome 扩展。正在进行的任务会阻止更新、重新配置和卸载。更换扩展文件夹会改变开发者模式下的 ID，需要重新绑定；参见 [迁移说明](docs/migration.md)。

macOS 数据在 `~/Library/Application Support/RcloneCloudBridge/`，Windows 在 `%LOCALAPPDATA%\RcloneCloudBridge`，Linux 默认在 `~/.local/share/cloud-download/`。安装器复用已有 `rclone.conf`，不复制凭据进仓库。CloudDrive2、rclone 和第三方云盘是独立产品，不包含在本项目发布包里。

卸载只注销 Chrome host 和本项目命令入口，不删 rclone、CloudDrive2、云盘文件、配置和任务历史。程序副本保留便于恢复。详见 [配置与数据](docs/configuration.md) 和 [故障排查](docs/troubleshooting.md)。

## 开发与验证

```sh
PYTHONPATH=src python3 -m unittest discover -s tests/python -v
npm test                       # 需 Node.js 20+；无 npm 依赖
python3 scripts/build_release.py
```

也可以自行创建 `.venv` 做开发，但非安装前提。运行环境路径会写入启动器，安装时所用 Python 必须长期可用；删除该虚拟环境后应重新运行安装向导。

测试覆盖安装/升级/卸载、协议、任务状态、取消、路径边界及错误分支；不替代真实 Chrome 和云盘验收。[验收清单](docs/acceptance.md) · [架构与协议](docs/architecture.md) · [发布说明](docs/releasing.md)
