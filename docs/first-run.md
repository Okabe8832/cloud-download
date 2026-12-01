# 从零安装（macOS 流程）

你只需要项目源码和一台 Mac，不要求提前创建任何固定名称的连接。安装时会使用终端、浏览器以及 CloudDrive2 的界面。

## 1. 启动

解压项目，把文件夹放在不会随意移动的位置。在终端进入该目录，运行：

```sh
bash scripts/setup-macos.sh
```

若没有 Python 3.10+，脚本可按你的选择打开 [Python 官方 macOS 安装页](https://www.python.org/downloads/macos/)。安装后重新运行脚本。不是在缺少 Python 时直接退出且不提供下一步。

## 2. 准备 rclone

向导先查找已有安装。如果没有：

- 选择打开 [rclone 官方安装说明](https://rclone.org/install/)，安装后回到终端继续。
- 如果已有 Homebrew，可以选择自动执行 `brew install rclone`。执行前会让你输入 yes 确认，不会顺带安装 Homebrew。
- 已安装但没识别到时，可手动填写可执行文件路径。

## 3. 准备 CloudDrive2

没有应用时，选择打开 [CloudDrive2 官方下载页](https://www.clouddrive2.com/download.html)，根据芯片类型下载并自行安装。已有应用可选择打开；如果服务运行在 NAS 或其他设备上，也可以直接使用其 WebDAV。

在 CloudDrive2 中完成：

1. 登录 CloudDrive2。
2. 添加你要存文件的目标云盘，完成它要求的登录、扫码或授权。
3. 开启 WebDAV 服务，设置具有写入权限的访问方式。
4. 记录实际 WebDAV 地址、用户名和密码，确认目标目录可访问。

**不要照抄他人的端口或目录。** 地址、根目录映射及访问权限以自己的 CloudDrive2 为准。完成后回到向导选择 WebDAV 已准备好。

## 4. 创建自己的 WebDAV 连接

没有已有连接时，向导默认建议输入 `new`，随后进入 rclone 自带配置界面。

在 rclone 中依次选择：

```text
New remote（通常输入 n）
  → 起一个自己的名字，例如 我的网盘 或 cloud_target
  → 存储类型选 webdav（按类型名称，不照抄菜单序号）
  → url 填自己的 CloudDrive2 WebDAV 地址
  → vendor 选 other
  → user/pass 填自己的 WebDAV 账户
  → 保存并退出配置界面
```

用户名和密码由 rclone 接收；配置完成后，项目向导重新列出 WebDAV 连接。输入自己刚创建的名称，再浏览、选择保存目录。这里不存在必须叫 `duya` 的要求。

## 5. 选择入口

```text
1. Google Drive → 目标云盘
2. Chrome 网页下载插件
3. 两个都配置
```

选择 1：进入 Google Drive 连接与授权流程，见 [Google Drive 教程](google-drive.md)。不用安装浏览器插件，不用填写插件 ID。

选择 2：在 Chrome 打开 `chrome://extensions`，启用开发者模式，加载本项目的 extension 文件夹；把扩展卡片上的 ID 粘贴到终端。回插件点检查连接，保存位置会同步过去。

选择 3：两项都做，目标云盘和目录只需配置一次。

配置结束不会自动开始下载或上传。先运行 doctor 检查，再用自己的测试文件验证。

Windows 请先看 [Windows 入口](windows.md)，Linux 请先看 [Linux 入口](linux.md)。依赖准备后的 WebDAV 配置与路线选择相同。
