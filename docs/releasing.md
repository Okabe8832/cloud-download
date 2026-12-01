# 准备 GitHub 发布

仓库根目录即统一源码。MIT 许可证仅覆盖本项目代码；rclone、CloudDrive2 和云盘服务遵循各自许可及服务条款，不捆绑其安装包。

发布前：

1. 运行 Python 与 JavaScript 测试，执行必要的 对应平台的手动验收。
2. 核对 `git status --short`，不要把本机数据、旧原型目录、下载文件或凭据加入提交。
3. 检查 README 的支持范围和已知限制；版本统一为包、插件及 package.json 中的版本。
4. 运行 `python3 scripts/build_release.py`，得到 dist 中的完整源码包、插件包和 SHA256SUMS。
5. 检查发布包内容。确定 GitHub 仓库后再添加 remote、提交并推送；本项目不会自动创建仓库或公开本机文件。
6. 第一个公开版本标记为预览版。GitHub Actions 配置提供自动测试和构建检查，不自动上传 Release。

目录 allowlist 打包，仅包含维护的源码、测试和文档；不依赖把整个工作区直接 zip。`.gitignore` 不能替代发布前检查。
