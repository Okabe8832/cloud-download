# 从本地原型迁移

已有 0.4.0 插件和独立 bridge.py 的用户，不必卸载 rclone 或重做云盘授权。

1. 等待当前传输结束，处理浏览器里仍暂停的文件。
2. 记录现有插件的 ID，以及自己的保存目录。
3. 如果继续保留原扩展目录，可把新 extension/ 内容更新到该目录再刷新；ID 通常依赖加载路径，以 Chrome 卡片实际显示的 ID 为准。若改用新目录，加载后将新 ID 交给安装向导。
4. 运行 setup，选择已有 rclone 连接和目录，再绑定实际插件 ID。
5. 安装器沿用 Application Support/RcloneCloudBridge 下的历史记录，备份旧 settings.json，新程序保存在 versions/。旧的 bridge.py 不删除，但 Chrome 启动入口改到新版。
6. 刷新插件，检查连接，再用自己的测试文件验收。

当前工作区的 chrome-cloud-download/ 与 rclone-cloud-bridge/ 是旧原型，已从新仓库发布范围排除，仅保留在本机供当前环境使用。新代码不会自动同步到这些旧目录。下载 GitHub 版本的用户不需要这些目录。

卸载后重新运行 setup 可恢复入口。回滚时需在所有任务结束后恢复之前的源码和配置，重新运行对应安装器；不要只改版本号。
