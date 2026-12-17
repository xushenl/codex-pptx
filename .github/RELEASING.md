# GitHub 发行

推送带版本号的标签会运行测试和发行流程。也可以选择已有标签，手动运行 Release 工作流。稳定版需要三套已审核示例以及示例授权，预览版本可以省略示例。

完整示例可放在 `examples/release`，也可由同仓库工作流上传为名为 `release-examples` 的 Actions artifact。使用 artifact 时，手动运行 Release，选择目标标签并在 `examples-run` 填写该工作流的运行 ID。示例根目录需要 `LICENSE`，三个模式目录各需一份 PPTX。

本地打包使用 Python 3.12 或更新版本。

```powershell
python tools/build_release.py --version v1.0.0 --examples examples/release --output dist
python -m unittest discover -s tests -p test_packaging.py -v
```

发行包按目录及文件类型收集内容。确保选定目录中只有可公开的材料。工作流校验 SHA-256，并使用解压后的包测试安装和卸载。

仓库设置可在创建公开仓库后配置。默认分支使用 `main`，开启 Issues、Discussions 和 Actions，关闭 Wiki。可用时开启私密漏洞报告。GitHub Pages 在首次发行后启用。[标签清单](labels.yml)可用于初始化问题标签。依赖更新由 [Dependabot](dependabot.yml) 管理。
