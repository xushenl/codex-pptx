# Codex PPTX

面向 Windows 的引导式演示文稿制作 Skill。默认原生重构，主模板触发模板精绘，整图直出可单页指定。前两种模式保留可编辑的普通文字和独立图片。

## 安装

PowerShell 7.2+、Python 3.12+、Git，实渲建议安装 WPS 演示或 PowerPoint。

```powershell
python -m pip install -r requirements.txt
python -B scripts/check_env.py
.\install.ps1 -Mode Copy
```

开发时可改用 Link，见 [安装说明](docs/安装.md)。本技能不依赖 codex-ppt。真实生图由 Codex 会话调用 ImageGen，不能仅运行 Python 完成。

## 使用

在单独的工作目录中调用「$codex-pptx 根据附件整理一份 10 分钟的领导汇报，先看大纲」。默认只在 .codex-pptx 写过程文件，确定定稿后才发布到工作目录。

[使用手册](docs/使用手册.md) · [需求](docs/需求规格说明.md) · [总体设计](docs/总体设计.md) · [技术方案](docs/技术实现方案.md) · [验收与测试](docs/验收标准.md)
