<img src="docs/assets/logo.png" width="112" alt="Codex PPTX logo">

# Codex PPTX

From ideas to editable presentations, step by step.

[简体中文](README.md) · English

Codex PPTX is a Codex skill for building presentations from source materials, outlines, and templates. Use it to generate slide concepts, recreate them with separately editable text and images, or package them as full-slide images.

| Mode | Use it when | What you can edit |
| --- | --- | --- |
| Native rebuild | You need a new visual direction | Standard text and individual placed images |
| Template refinement | You have an existing template | Standard text and individual placed images, with retained template elements |
| Image direct | The slide is designed as one image | Image placement and size |

## Install

Use Python 3.12 or newer. On Windows, use PowerShell 7.2 or newer.

```powershell
.\install.ps1 -Mode Copy -Yes
```

```sh
sh install.sh --mode copy --yes
```

The installer creates an isolated Python environment. For an installation linked to your local clone, use `--mode link` with `install.py` or `install.sh`, or `-Mode Link` on Windows. Run `python install.py --doctor` for diagnostics.

## Make a presentation

Open Codex in a dedicated workspace and include any source documents or template you want it to use.

```text
$codex-pptx Build a 12-slide project briefing using my template.
Organize the source material and show me the outline first.
```

Drafts and previews live under `.codex-pptx`. Confirm the final preview to publish the versioned PPTX. If ImageGen is unavailable, export the prompts and import artwork produced separately. The installed skill can guide you in English. The existing workspace directory names are in Chinese.

WPS rendering has been tested on Windows. See the test and release records for other environments.

[Installation reference (Chinese)](docs/安装.md) · [Contributing](CONTRIBUTING.md) · [Privacy](PRIVACY.md) · [MIT License](LICENSE) · [Asset licenses](ASSET-LICENSES.md)
