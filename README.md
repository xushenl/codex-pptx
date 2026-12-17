<img src="docs/assets/logo.png" width="112" alt="Codex PPTX logo">

# Codex PPTX

从想法到可编辑的 PPT，一步步完成。

简体中文 · [English](README.en.md) · [使用手册](docs/使用手册.md) · [安装与诊断](docs/安装.md)

Codex PPTX 是面向 Codex 的演示文稿制作 Skill。它可以整理原始资料和大纲，复用模板，通过 ImageGen 设计页面并拆解素材，再组装为带原生文字的 PPTX。

| 模式 | 适用场景 | 交付结构 |
| --- | --- | --- |
| 原生重构 | 有内容，需新建视觉风格 | 自建模板、独立图片、原生文字 |
| 模板精绘 | 已有组织模板 | 复用模板版式与固定元素、独立图片、原生文字 |
| 整图直出 | 适合整页海报式设计 | 一张效果图铺满页面 |

```mermaid
flowchart LR
  A[原始资料] --> B[大纲与样页]
  B --> C[逐页效果图]
  C --> D[透明素材与文字]
  D --> E[组装并渲染]
  C -->|整图直出| E
  E --> F[确认后定稿]
```

## 快速开始

需 Python 3.12+，Windows 建议使用 PowerShell 7.2+。默认创建独立虚拟环境。按需要配置 WPS、PowerPoint 或 LibreOffice 进行实渲。

```powershell
.\install.ps1 -Mode Copy -Yes
```

```sh
sh install.sh --mode copy --yes
```

在新的工作目录中打开 Codex，放入要处理的资料，使用如下请求。

```text
$codex-pptx 根据附件制作 12 页项目汇报，沿用现有模板。
先整理资料和拟定大纲，最终需要简要备注及独立逐字讲稿。
```

每个工作目录对应一份演示文稿。过程文件及预览存入 `.codex-pptx`。最终版本经明确确认后交付。宿主缺少 ImageGen 时，可导出提示词和素材清单，生成后回填。

Windows 已验证 WPS 实渲。macOS、Linux 及 LibreOffice 的验证状态见测试与发布记录。

## 文档与许可

- [使用与续作](docs/使用手册.md)
- [拷贝、链接、诊断与更新](docs/安装.md)
- [用户设置及素材回填](references/19-用户设置与图片回填.md)
- [贡献](CONTRIBUTING.md) · [隐私](PRIVACY.md) · [MIT](LICENSE) · [示例及品牌授权](ASSET-LICENSES.md)
