# 架构与协议

Chrome Manifest V3 service worker 管理下载任务，Native Messaging 只传命令和数值状态，不传文件内容。host 处理一次请求，worker 为独立进程，从 HTTPS 来源读取有限数据块写入 rclone rcat 标准输入。WebDAV 大小校验和最终命名成功后才返回 completed。

本地 host 名称为 com.rclone.cloud_download，注册在用户级 Chrome NativeMessagingHosts。allowed_origins 仅包含配置的扩展 ID，进程启动时再次校验 origin。协议版本 2：本机字节序 uint32 长度前缀 + UTF-8 JSON，单请求最大 256 KiB。

- ping：检查配置的目录可访问，返回 ready、version、remote、destination。
- submit：task 包含 UUID、url、filename、destination，返回持久任务状态。相同 UUID 幂等。
- status：按 taskId 查询 queued/running/verifying/completed/failed/cancelling/cancelled/unknown。
- cancel：创建取消标记。worker 内部停止自己启动的 rclone，不按外部 PID 杀进程，避免误杀 PID 重用后的其他程序。

worker 状态由原子文件写入。安装/配置和任务提交共享控制锁；安装器在有活动任务时拒绝修改。配置的 destination 是允许上传的根目录，检查以完整路径段为边界。

来源限制为已知 GitHub HTTPS 下载主机，每次重定向再次检查。未知长度拒绝，来源返回 HTML/JSON 拒绝；不复制浏览器授权头。本地读取摘要是来源 SHA-256，不等于远端完整性哈希校验。

取消保留原浏览器下载和远端临时文件；不自动恢复或重试。UI 的浏览器取消按钮不等于后台取消。最终云盘队列尚未接入。
