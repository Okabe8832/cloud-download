# Changelog

## 0.9.1 — missing-length compatibility fix

- 来源响应缺少 Content-Length 时，使用 Chrome 提供的有效文件大小继续流式传输。
- 实际读取量必须匹配，过大/过小均不完成最终文件命名；响应头优先于浏览器估计。
- 修正“来源不支持”的笼统提示，明确文件大小未知与文件格式的区别。
- 不缓存完整文件作为兜底，目标云盘授权失效仍需单独重新登录。
- 已通过自动化回归测试；尚无受影响下载来源的修复后真实验收记录。

## 0.9.0 — interactive outbound handoff, unreleased

- 主脚本无参数时显示菜单，可直接选择迁出。
- 增加 SSH 参数填写/简单命令解析、在线目录浏览及离线方案保存。
- 支持本次输入密码，凭据不写配置和交付报告。
- 确认传输方式与原格式保留，区分模拟与正式执行。
- 成功、取消、失败生成本地交付报告，用户仍需到服务器确认。

## 0.8.0 — workstation export prototype, unreleased

- 增加 outbound template / plan / check / run。
- 通过已有 rclone 来源直接复制到 SFTP 工作站，配置不保存密码。
- 强制 known_hosts 校验，使用临时环境配置目标，不修改 rclone.conf。
- 增加单文件/目录语义、只读预检、在线 dry-run、进度、取消和大小校验。
- 尚无真实 SSH 工作站验收；本版先在本地开发，不自动发布 GitHub。

## 0.7.0 — Windows / Linux preview, unreleased

- 增加 PowerShell 和 Linux 安装入口，共用双路线配置向导。
- Windows 使用 LOCALAPPDATA、用户级注册表、批处理启动器、二进制协议和 Windows 文件锁。
- Linux 支持 XDG 目录和 Google Chrome 用户级 host 注册。
- 区分后台进程启动和存活检测，避免 Windows 的 os.kill(pid, 0) 风险。
- CI 增加 Windows / Ubuntu 矩阵；尚未运行远程 CI 和真实系统验收。

## 0.6.1 — installation rollback, unreleased

- 安装前先核对已有文件归属，拒绝跟随安装目标中的符号链接。
- 配置、命令入口和 Chrome 注册文件使用原子替换。
- 普通写入异常、卸载失败或 Ctrl-C 时尝试恢复原状态。
- 增加升级失败、卸载失败、路线切换中断和符号链接测试。

## 0.6.0 — first-run onboarding, unreleased

- 从缺少依赖的 Mac 开始引导 Python、rclone 与 CloudDrive2 准备。
- 增加用户确认后使用已有 Homebrew 安装 rclone 的选项。
- 引导新建自定义命名的 WebDAV 连接，并按连接类型筛选。
- 首次向导可选 Google Drive、Chrome 插件或两者；Google-only 不需要扩展 ID。
- 支持中文、空格等连接名，增加双路线隔离测试和教程。

## 0.5.0 — macOS preview, unreleased

- 将扩展、本地程序和 CLI 整理到统一仓库。
- 增加 setup/configure/doctor/tasks/cancel/uninstall 和可选 Google Drive 配置入口。
- 发现现有 rclone 及配置，交互选择连接和目录，取消固定 remote 名称。
- 安装程序副本和 Chrome 注册；保留配置备份及任务历史。
- 增加后台取消、配置目录边界、安装与任务提交互斥。
- 加入 MIT、隔离测试、CI 配置、发布构建脚本和 macOS 验收文档。
- 保留 0.4.0 UI 和已验证的传输流程；新增通用安装版本尚待真实用户验收。
