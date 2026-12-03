# 迁出：云盘 → 实验室工作站（方案 1）

本模块运行在你的电脑上，通过现有 rclone 来源连接读取云盘文件，经局域网 SFTP 写入工作站。工作站需要 SSH/SFTP 服务、可用账号和可写目录，不要求安装本项目。

当前为未对接真实工作站的开发预览。已验证离线逻辑和模拟服务；局域网连接、实际权限、速度、缓存和文件落地留待交付验收。

## 推荐：菜单式迁出

运行 `./scripts/cloud-download`，在主菜单选择“迁出到工作站”，或直接运行 `./scripts/cloud-download outbound`。

1. 选择在线浏览迁出，或没有 SSH 时先离线准备方案。
2. 粘贴 `ssh -p 端口 -i 密钥路径 用户@主机` 形式的直连命令，也可逐项输入主机、端口和账号。脚本只解析这些参数，不执行粘贴的任意命令。跳板机、SSH 别名和复杂选项尚未接入。
3. 选择 agent、密钥文件或本次输入密码。密码用隐藏输入，只通过进程 stdin 和本次 SFTP 子进程环境传递，不写配置或交付报告。rclone 的 obscure 不是安全加密；处理结果也不会落盘。密码加二步验证等复杂 SSH 流程尚未支持。
4. 在线时选择已有云盘连接，浏览并选择一个文件或一个文件夹，再浏览工作站接收目录。离线时逐项填写来源和目录。目录迁出保留内部相对结构，不额外套一层来源目录名。
5. 确认方式为 SFTP、文件保持原格式、源数据保留。当前不提供自动解压、格式转换或打包。
6. 查看来源与目标摘要，选择在线模拟、正式迁出或仅保存方案。未明确选择正式迁出，不复制文件。
7. 完成后查看终端给出的服务器保存位置和 `delivery.json` 本地报告，再由用户自行在服务器确认文件可用。

已有 SSH 终端会话不能直接复用，脚本建立独立 SFTP 连接。在线浏览也需要可用的 known_hosts 和认证。

报告包含任务 ID、来源、目标主机与目录、传输方式、格式、状态、大小检查结果；`userConfirmedOnServer` 保持 false，表示脚本没有替用户确认。失败或模拟运行不会标为真实交付通过。报告不含密码，但含私人目录信息，不要未经检查公开。

## 没有工作站时也能做的步骤

在项目根目录生成本机配置模板：

```sh
./scripts/cloud-download outbound template --output lab.outbound.local.json
./scripts/cloud-download outbound plan --profile lab.outbound.local.json
```

Windows 使用 `scripts/cloud-download.ps1` 运行相同参数。`plan` 不连接网络，不要求 rclone、私钥或 known_hosts 文件存在，可以使用模板占位值。它只验证结构并显示计划。

本机配置文件不要提交 GitHub。项目已忽略 `*.outbound.local.json`；文档里的 outbound.example.json 仅含占位值。

## 交付时填写配置

| 字段 | 内容 |
| --- | --- |
| name | 此迁出配置的名称 |
| source | 你自己的 rclone 来源，如 `my_cloud:/datasets/` |
| sourceKind | `directory` 或 `file` |
| target.host / port | 工作站可访问的 IP/主机名、SSH 端口 |
| target.user | 有权使用 SFTP 的工作站账号 |
| target.directory | SFTP 可见的绝对目录，需事先存在，不能填 `/` |
| target.knownHostsFile | 已向管理员核对指纹的 SSH known_hosts 文件路径 |
| target.auth | `agent`、`key` 或 `password` |
| target.keyFile | 直接密钥认证时填写私钥文件路径；agent 可留 null |

连接名由你决定。source 必须是 rclone remote 路径，不能是本机文件或网页 URL。目标 SFTP 连接仅通过子进程环境变量配置，不修改你的 rclone.conf；`cd_export_target` 是内部保留名称。

推荐 Mac 使用已经加载密钥的 ssh-agent。OpenSSH 加密私钥应经 agent 使用；密码模式在运行时询问密码且不保存；不保存私钥内容或密钥口令。Windows agent 支持取决于 rclone，不能假定与 Mac 完全相同。不要把 knownHostsFile 设置为 none，也不要未经核对就接受未知工作站指纹。

## 连接后执行

```sh
# 只读检查两端路径和 SSH 主机校验；不证明写入权限或剩余空间
./scripts/cloud-download outbound check --profile lab.outbound.local.json

# 在线模拟：会连接云盘和工作站，但不复制文件
./scripts/cloud-download outbound run --profile lab.outbound.local.json --dry-run

# 正式迁出：这条命令会复制数据到工作站
./scripts/cloud-download outbound run --profile lab.outbound.local.json
```

默认复用本项目 settings.json 中的 rclone 可执行文件和配置路径。也可给 check/run 加上 `--rclone /绝对路径/rclone` 和 `--rclone-config /绝对路径/rclone.conf`；不必重新做 Google 授权。

目录使用 copy，复制目录内的内容到目标目录，不额外套一层来源目录名称。单文件使用 copyto，保留文件名。例如 source 为 `my_cloud:/datasets/`，target.directory 为 `/data/import/batch1`，则 datasets 内的 a.zip 写入 `/data/import/batch1/a.zip`。

正式执行前建议为本次迁出准备一个空目录。迁出保留云盘源文件、不删除目标额外文件；`--immutable` 拒绝被 rclone 判断为不同的同名文件。已有文件是否相同取决于 rclone 的大小/修改时间等比较，不是逐字节证明。

## 进度、取消和结果

- 当前版本为终端前台任务，电脑必须保持开机、联网且命令运行；尚未增加迁出 GUI 或独立常驻调度。
- 显示 rclone 数值进度；任务记录在项目数据目录 tasks/UUID/status.json，可用 `tasks` 查看。
- 按 Ctrl-C，或另开终端运行 `cloud-download cancel UUID`，可请求停止。连接检查阶段可能要等待当前网络操作超时。
- 取消或失败可能在工作站留下部分文件，需核对后再处理；不自动删除源文件、不自动重试、不保证单个大文件断点续传。
- 文件复制完成后核对大小；目录使用 `rclone check --one-way --size-only`。此处是大小校验，不是内容哈希校验。
- 出错记录不保存原始 rclone 日志，避免暴露来源授权链接；诊断记录仍含文件和目录名称，请勿未经检查公开。

## 本机资源与网络

rclone 直接在两个 remote 间搬运数据，不先保存完整源文件。默认单文件并发、8 MiB 读取缓冲、关闭多线程分段传输。8 MiB 不是整个进程的内存上限，更不能限制 CloudDrive2 自身的磁盘缓存。整条链路的磁盘与 RAM 占用需要实测。

Wi-Fi 或有线均可，只要电脑能访问工作站 SSH 端口。局域网隔离、防火墙和 SSH 访问策略仍可能阻断连接。无需为了本模式把 Mac 的 WebDAV 暴露到局域网。

交付验收：先测小文件，再测目录与大文件；检查工作站权限和空间、已知主机校验、断网/取消、同名冲突、文件大小及 Mac 缓存占用。

参考：[rclone SFTP](https://rclone.org/sftp/)、[copy 目录语义](https://rclone.org/commands/rclone_copy/)、[check](https://rclone.org/commands/rclone_check/)。
