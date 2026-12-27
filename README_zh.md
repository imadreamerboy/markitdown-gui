[English](README.md) | **简体中文** | [繁體中文](README_zh_TW.md)

# MarkItDown GUI 封装

将文件夹拖入 MarkItDown GUI，搜索转换后的 Markdown，只复制需要的文档。你还可以在应用中修正表格、查看渲染效果并保存所选结果。

本应用使用 [MarkItDown](https://github.com/microsoft/markitdown)、PySide6 和 Qt Quick Controls 构建。

![勾选四份文档，并预览调查报告](image.png)

| 添加输入 | 编辑 Markdown | 设置 | 帮助与更新 |
| --- | --- | --- | --- |
| ![拖入文件或添加网址](docs/screenshots/start.png) | ![Markdown 草稿与实时预览](docs/screenshots/editor.png) | ![输出与外观设置](docs/screenshots/settings.png) | ![帮助和快捷键](docs/screenshots/help.png) |

## 功能

- 拖入文件或整个文件夹，包括子文件夹。之后可以继续添加文件，只转换新增的内容。
- 粘贴一个或多个网页网址。开始转换时，应用会将网址发送至托管的 Defuddle API。
- 暂停、继续或在当前文件处理完毕后停止。重试失败项时保留已成功转换的结果和编辑内容。
- 搜索文件名和 Markdown 正文，切换渲染视图与原始 Markdown，编辑时实时预览。
- 合并复制或保存勾选的文档，也可以为每个输入单独保存一个文件。
- 支持 Apple Vision、Granite Docling、Tesseract、Azure、GLM-OCR 和 HTTP OCR。
- 可选的快速本地转换，适用于清晰的数字 PDF；扫描、混合、置信度不足或存在编码问题的 PDF 会继续使用现有转换和 OCR 流程。
- 设置项包括输出目录、保存模式、保存到源文件夹、批处理大小、OCR、更新、语言和主题模式（浅色/深色/跟随系统）。
- 帮助页包含项目链接、OCR 参考、转换参考、诊断信息和键盘快捷键。

## 安装

你可以从 [Releases](https://github.com/imadreamerboy/markitdown-gui/releases) 下载预编译版本，或从源码运行。

### Release 制品

- Windows：普通用户使用 `MarkItDown-Windows-Setup-<version>.exe` 安装器；需要便携版时使用 `MarkItDown-Windows-<version>.zip`。
- Linux：普通用户使用 `MarkItDown-Linux-<version>.AppImage` 单文件应用；需要便携目录时使用 `MarkItDown-Linux-<version>.zip`。
- 在运行 macOS 14.4 或更新版本的 Apple 芯片 Mac 上，打开 `MarkItDown-macOS-<version>.dmg`，并把应用拖入 Applications。

### 更新

- 打包版桌面应用从 GitHub Releases 更新。应用内更新检查会读取最新 release，显示简短说明，并优先选择当前系统对应的制品。
- Windows 和 Linux 打包版在首选制品为 `.zip` 时可启动应用内安装：下载、校验 SHA256（如 release 元数据可用）、准备外部 helper、关闭应用、替换应用目录、重启，并在替换失败时回滚。下一次启动后，帮助页诊断会显示上次更新结果和回滚备份目录。
- macOS 打包版会下载、校验并打开 `.dmg`，用户再手动拖入 Applications。
- Windows 安装器和 Linux AppImage 是额外的首次安装下载选项；应用内自更新会继续优先使用便携 `.zip` 制品。
- Release 会发布 `markitdown-release-manifest.json`，包含平台、大小和 SHA256 元数据。
- 源码 checkout 可以在帮助页运行 `Run source update`，也可以在终端运行：

```sh
python -m markitdowngui.utils.source_updater
```

源码更新器会先确认没有已跟踪的本地修改，然后执行 `git pull --ff-only`，并优先用 `uv`、否则用 `pip` 重新安装 editable 环境。完成后帮助页会显示重启操作。

首次从完整 PySide6 升级源码版时，请先关闭应用，执行 `git pull --ff-only`，然后在应用的 Python 环境中从更新后的目录运行上面的命令。旧版已经启动的更新程序无法执行这项新迁移。新更新程序会移除版本与锁定的 Essentials 不一致的原先 `PySide6` 和 `PySide6-Addons`，并重新安装 `PySide6-Essentials` 以恢复共享文件；其他已安装的软件包会保留。如果移除 Qt 后安装失败，请在启动应用前重新运行更新后的更新程序。专用项目环境也可以在拉取代码后运行 `uv sync --locked`。

### 支持包

帮助页会显示 OCR、打包更新、源码更新、更新检查和日志的简短就绪状态。复制诊断会包含该状态，并会隐藏用户主目录和明显 secret。支持包会导出诊断报告、已清理的设置和截断后的最近日志；原始最近文件路径、输出路径和明显 secret 会被排除或脱敏。

### 设置配置文件

设置页可以导入或导出便携 JSON 配置文件，覆盖 OCR、更新、转换、主题、语言和保存模式偏好。配置文件会包含提供方端点和环境变量名，但不会包含最近文件、最近输出、窗口状态或默认输出目录。

### 前置要求

- 源码安装需要 Python `3.11.5`–`3.14`。打包版已包含 Python。如果之前使用 Python 3.10，请先关闭应用，拉取新版本的源码，再在项目目录运行 `uv sync --locked --python 3.12`，然后重新启动。
- macOS 需要 14.4 或更新版本（Qt 6.12 的要求）。
- Linux 源码安装的 Qt wheel 要求：x86_64 需要 glibc 2.34 或更新版本，aarch64 需要 glibc 2.39 或更新版本。
- 推荐使用 `uv`

安装依赖：

```sh
uv sync
```

也可以：

```sh
pip install -e .[dev]
```

### OCR 说明

- 将本地文件拖入空白工作区，或按 ⌘V / Ctrl+V 粘贴截图。选择“转换前确认”可以先查看队列。文件夹、批量任务、链接和服务器识别需要手动启动。
- 单个文件、批量任务、文件夹和重试都使用同一个识别选项。新设置在 macOS 26 及以上版本默认使用 **Apple Vision**，保留数字 PDF 的文字，只识别扫描页和图片。可在设置中选择识别每一页，或选择“仅提取原文”关闭识别。
- **Granite Docling V2 500M** 适合表格和分栏，会识别每一页。需搭载 Apple 芯片及 macOS 15 或更高版本。请先安装 [uv](https://docs.astral.sh/uv/)，选择“安装 Docling”，并预留 3 GB 空间。首次安装会下载并验证模型，之后可离线识别。
- **Tesseract** 在本地识别扫描页和图片。请[安装 Tesseract](https://github.com/tesseract-ocr/tesseract)，在设置中指定可执行文件和语言，也可以选择安装并启用英语和德语数据。三种本地识别方式都不会自动切换到其他服务。
- 选择“核对页面”对照原稿。用方向键翻页，或按 ⌘G / Ctrl+G 输入页码并按 Enter。可以重读、编辑、应用和撤销单页更改。再次识别时会提示部分正负号差异。选择“查看数值”可跳到唯一匹配的数值。请自行核对数字、单位和顺序，并在编辑整篇文档前完成核对。
- 如果某页未识别出文字，结果列表会提示页码。点击“核对页面”可直接跳转到该页。如果整份扫描件都未识别出文字，转换会标为失败，该文件不会导出。
- 如果 Vision 识别的表格中多行出现空单元格，请对照原稿检查。部分单元格可能本来就是空的。
- 如果 Vision 识别到左右分栏的正文并交错排列了段落，可选“预览分栏顺序”，先读完左栏。确认应用后才会更改原文。
- 在设置的 OCR 区域展开“服务器选项”可以使用 Azure、GLM-OCR 或 HTTP。Finder 用户可以将应用移入“应用程序”后，在设置中添加 Finder 操作来复制 Markdown。
- **快速 PDF 转换** 默认关闭。它会逐页提取数字 PDF。扫描页仍使用所选识别方式。保留 PDF 图片时会优先保留图片，使用整页识别或 Tesseract 前请先关闭此选项。
- Excel 中的单位、百分比和前导零可能只体现在显示格式中。选择“转换前确认”，添加工作簿并启用“在此次转换中使用 anydoc”，然后对照原文件检查舍入结果和工作表名。队列仅显示适用于已添加文件的选项。
- MarkItDown 原生提取支持最大 256 MiB 的本地 PDF。请先拆分更大的文件。原生提取达到资源限制时，应用会停止处理该文件，不再尝试 OCR。
- `Azure + Tesseract` 在配置后优先使用 Azure Document Intelligence，然后使用 Tesseract 作为本地回退。
- `GLM-OCR` 是独立 OCR 提供方，适用于 PDF 和图片。可在设置中选择另一个已配置提供方作为回退。
- `HTTP OCR` 使用 multipart `POST` 发送 `file`、可选的 `model` 字段，以及从指定环境变量读取的可选 Bearer 令牌。服务器可返回纯文本、Markdown 或含 `markdown`、`text`、`result`、`content`、`output` 字段或有序 `pages` 数组的 JSON。应用会拒绝登录页等 HTML 响应。
- 保留 PDF 图片时会继续使用现有图片保留管线。使用系统语言包时，`Azure + Tesseract` 在该组件内运行 OCR。应用内语言包、`GLM-OCR` 或 `HTTP OCR` 会先保留图片，再追加所选提供方的 OCR 文本。
- **验证 OCR** 检查主要和备用提供方的设置。旁边的按钮检查主要提供方，无需上传文档。Azure 检查 API 密钥能否访问服务，Ollama 检查已安装的模型，GLM-OCR 官方 API 模式仅检查本机是否已设置密钥。HTTP OCR 和 SDK 服务端会收到不含所配置 Bearer 令牌的 `OPTIONS` 请求。能连接到服务不代表可以上传文档。
- GLM-OCR 在设置页中提供三种模式：
  - `Official API`：最省事的零配置方式，从环境变量读取 `ZHIPU_API_KEY` 或 `GLMOCR_API_KEY`。
  - `Ollama`：最简单的本地路径。GUI 直接调用 Ollama 原生 `/api/generate` 端点，默认 `127.0.0.1:11434` 和 `glm-ocr:latest`。
  - `SDK Server (vLLM / SGLang)`：更强的自托管路径。把应用指向现有 `/glmocr/parse` 端点即可。默认值为 `http://127.0.0.1:5002/glmocr/parse`。
- 打包版桌面应用不会内置 GLM-OCR 自托管运行时栈；`torch`、`transformers`、`vLLM`、`SGLang` 和相关 server/runtime 组件仍然在应用外部部署。
- 项目依赖 `glmocr==0.1.5`，用于客户端侧 Official API 和 SDK Server 连接。Ollama 通过 HTTP 直接调用。
- 请在设置中填写 Azure Document Intelligence 终结点。处理 PDF 和图片时，Azure OCR 会继续请求公式提取、高分辨率 OCR 和字体样式提取。[Azure 可能会为这些功能额外收费](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/add-on-capabilities?view=doc-intel-4.0.0)。
- Azure Document Intelligence 价格页面在本文写作时包含 [每月 500 页免费额度](https://azure.microsoft.com/en-us/products/ai-foundry/tools/document-intelligence#Pricing)。
- API key 认证请设置 `AZURE_OCR_API_KEY`。
- 如果未设置 `AZURE_OCR_API_KEY`，Azure OCR 会回退到 `DefaultAzureCredential` 支持的 Azure 身份凭据。
- GLM-OCR 项目参考：[zai-org/GLM-OCR](https://github.com/zai-org/GLM-OCR)

### 推荐的本地托管方式

普通本地使用建议选择 Ollama。更强的自托管部署可使用 GLM-OCR SDK Server，并搭配 vLLM 或 SGLang。

### Ollama

1. 安装 Ollama。
2. 拉取模型：

```sh
ollama pull glm-ocr:latest
```

3. 如果服务没有自动启动，运行：

```sh
ollama serve
```

4. 在本应用中选择 `GLM-OCR` -> `Ollama`。
5. 除非你改过本地配置，否则保留默认值：
   - host: `127.0.0.1`
   - port: `11434`
   - model: `glm-ocr:latest`

### SDK Server

1. 为 GLM-OCR 创建单独的 Python 环境。
2. 在该环境中安装 `glmocr[selfhosted,server]`。
3. 为 `zai-org/GLM-OCR` 启动本地 `vLLM` 或 `SGLang` 后端。
4. 启动 SDK server：

```sh
python -m glmocr.server --config config.yaml
```

5. 在本应用中选择 `GLM-OCR` -> `SDK Server (vLLM / SGLang)`，并使用 `http://127.0.0.1:5002/glmocr/parse`。

最小 server 侧 `config.yaml`：

```yaml
pipeline:
  maas:
    enabled: false
  ocr_api:
    api_host: 127.0.0.1
    api_port: 8080
```

官方 GLM-OCR 文档包含完整的 Ollama、`vLLM` 和 `SGLang` 设置命令：

- [官方 Ollama 部署指南](https://github.com/zai-org/GLM-OCR/blob/main/examples/ollama-deploy/README.md)
- [Self-hosted SDK Server + Client 指南](https://github.com/zai-org/GLM-OCR/blob/main/examples/self-host/README.md)
- [GLM-OCR README](https://github.com/zai-org/GLM-OCR)

### 网站 URL 说明

- 网站转换使用托管的 [Defuddle](https://defuddle.md/) API。
- 应用会把粘贴的 `http://` 或 `https://` URL 发送到 `https://defuddle.md/<url>`，并把返回的 Markdown 存到结果页。
- Defuddle 响应通常会在可用时包含 YAML frontmatter 元数据。
- 根据 [Defuddle Terms](https://defuddle.md/terms)，未认证请求截至 2026 年 3 月 14 日限制为每个 IP 每月 `1,000` 次。
- 请求直接从桌面应用发出，因此该免费额度限制适用于用户自己的网络 IP。
- 网站转换需要网络连接，并依赖外部 Defuddle 服务可用。

## 运行应用

```sh
uv run python -m markitdowngui.main
```

## 支持的输入

- Word: `.docx`、`.doc`、`.docm`、`.odt`、`.rtf`
- PowerPoint: `.pptx`、`.ppt`、`.pptm`、`.ppsx`、`.ppsm`、`.pps`、`.pot`
- Excel: `.xlsx`、`.xls`、`.xlsm`、`.xlsb`、`.ods`、`.csv`
- 其他文档: `.pdf`、`.epub`、`.html`、`.htm`、`.ipynb`
- 文本: `.txt`、`.text`、`.md`、`.markdown`、`.json`、`.jsonl`、`.xml`
- 图片: `.png`、`.jpg`、`.jpeg`、`.bmp`、`.gif`、`.tiff`、`.tif`、`.webp`
- 压缩包: `.zip`
- 网站 URL

MarkItDown 原生转换器支持 `.docx`、`.pptx`、`.xlsx`、`.xls`、`.pdf`、`.epub`、`.html`、`.csv`、`.json`、`.xml`、`.txt`、`.md`、`.ipynb`、`.png`、`.jpg`、`.jpeg` 和 `.zip`。除此之外的图片（`bmp`、`gif`、`tiff`、`tif`、`webp`）走 OCR 流程。其余文字处理、演示文稿、电子表格和 OpenDocument 格式由内置的 `anydoc` 引擎处理，请保持开启 **Use anydoc for this conversion**（或在设置中开启 **Use anydoc by default**）。以上引擎都不支持的文件会返回明确的转换错误，而不是被静默跳过。

## 检查和保存结果

1. **查找文档。** 搜索会匹配文件名和 Markdown 正文，不区分大小写。搜索只会筛选列表，已成功转换的结果默认全部勾选。点击**仅选中匹配项**，即可只导出当前匹配的结果。
2. **检查文本。** 打开结果，点击**编辑**。**应用更改**只会更新本次会话中的结果。**恢复原文**会将最初的转换结果放回编辑器。请保存到磁盘以保留更改，源文件不会被修改。
3. **复制或保存。** **复制**针对当前打开的文档。**复制所选**和保存按钮针对所有勾选的文档，包括搜索时隐藏的文档。保存部分结果后，点击**选择未保存项**可勾选其余结果。

只导出一份文档时会保留原始格式，不额外添加标题。合并多份文档时会以文件名作为分节标题。**将所选结果保存到文件夹**会在指定文件夹中为每份勾选的文档保存一个文件。全选时，按钮显示为**全部保存到文件夹**。同名文件会自动添加后缀，例如 `report_1.md`。主保存按钮遵循设置中的保存模式。

转换过程中也能保存已完成的结果。应用会按照打开保存对话框时勾选的内容导出。在同一次会话中覆盖导出文件后，失去唯一保存副本的文档会重新标记为未保存。

对于提取的图片，**复制并包含图片**会嵌入图片数据，供兼容的编辑器使用。**复制聊天文本**会保留图片占位符，方便你单独附上图片。预览会显示提取的图片和支持的内嵌图片，不会加载其他位置的图片链接。

在**输入**中可继续添加文件。**重置结果**会保留输入以便重新转换，**重新开始**会同时清空输入和结果。丢弃未保存的结果前，应用会请你确认。

## 文件夹输入

使用**添加文件夹**（`Ctrl+Shift+O`）可以加入整个目录，行为类似于 `folder/*`：

- 所选文件夹下的所有受支持文档都会被加入队列，包括子文件夹。
- 隐藏条目以及 `.git`、`.svn`、`node_modules`、`__pycache__` 等项目目录会被跳过。
- 扩展名不受支持的文件会被跳过；如果文件夹中没有可转换的内容，应用会给出提示。
- 当子文件夹中存在同名文件时，输出名称仍保持唯一：`a/report.pdf` 保存为 `report.md`，而 `a/b/report.pdf` 保存为 `report-b.md`。
- 将文件夹拖入窗口时遵循相同规则。

## 键盘快捷键

在 macOS 上，请用 `⌘` 代替 `Ctrl`。

| 操作 | 快捷键 |
| --- | --- |
| 添加文件或文件夹 | `Ctrl+O` 或 `Ctrl+Shift+O` |
| 转换待处理的输入 | `Ctrl+B` |
| 暂停或继续 | `Ctrl+P` |
| 当前文件处理完毕后停止 | `Esc` |
| 重试失败项 | `Ctrl+R` |
| 搜索结果，然后进入列表 | `Ctrl+F`，然后按 `Enter` |
| 在列表中移动或切换勾选状态 | `↑` / `↓` 或 `Space` |
| 打开编辑器或应用更改 | `Ctrl+E` 或 `Ctrl+Enter` |
| 复制当前文档或所有勾选的文档 | `Ctrl+C` 或 `Ctrl+Shift+C` |
| 保存勾选的结果 | `Ctrl+S` |
| 清空队列 | `Ctrl+L` |
| 打开帮助 | `Ctrl+K` |

## 构建独立可执行文件

```sh
uv pip install -e .[dev]
pyinstaller MarkItDown.spec --clean --noconfirm
```

默认 spec 会在 `dist/MarkItDown/` 生成 `onedir` 应用。macOS 还会生成 `dist/MarkItDown.app`。
Release workflow 会把 Windows 和 Linux build 打包为平台专属 `.zip`，额外生成 Windows Inno Setup `.exe` 安装器和 Linux `.AppImage`，并把 macOS `.app` bundle 打包为拖入 Applications 的 `.dmg`。如果配置了 `MACOS_CODESIGN_IDENTITY`，macOS bundle 会使用该身份签名，否则使用 ad-hoc signing。每个 release 还会包含 `markitdown-release-manifest.json`，用于更新元数据和校验和。
该构建会刻意排除 GLM-OCR 自托管运行时栈；本地托管仍在 GUI 外部完成。

## 许可证

MarkItDown GUI 采用 **MIT License**。该许可证允许商业使用、私有使用、修改、
再分发、再授权和销售，但需要保留版权和许可证声明。

第三方组件仍适用各自的许可证。应用使用 `PySide6`/Qt，需遵守 Qt 的
LGPL/商业许可模式；源码和打包版本适用的运行时与依赖声明见
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

## 贡献

1. Fork 仓库并创建分支。
2. 安装开发依赖：

```sh
uv pip install -e .[dev]
```

3. 提交代码修改。
4. 运行测试：

```sh
uv run pytest -q
```

5. 提交 PR，并清楚说明变更内容。

## 鸣谢

- MarkItDown ([MIT License](https://opensource.org/licenses/MIT))
- PySide6 ([LGPLv3 License](https://www.gnu.org/licenses/lgpl-3.0.html))
- Qt Quick Controls ([Qt documentation](https://doc.qt.io/qt-6/qtquickcontrols-index.html))
- Lucide icons ([ISC License](https://lucide.dev/license))
