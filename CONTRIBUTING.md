# Contributing

使用 Python 3.10+ 和 Node.js 20+。Python 运行时没有第三方依赖；不需要 npm install。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests/python -v
npm test
python3 scripts/build_release.py
```

请给任务状态、重试、取消、配置迁移等行为增加测试。不要把模拟结果写成真实云端验收结果。新网站支持需要说明鉴权、重定向、文件长度和失败恢复行为。

开发隔离环境可自行创建 `.venv`。本地安装与浏览器操作会影响当前用户环境；仅想检查代码时请运行测试，不运行 setup。测试数据写入 TemporaryDirectory，临时 HOME 测试必须同时隔离 CLOUD_DOWNLOAD_HOME。
