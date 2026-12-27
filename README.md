[English](README.md) | [简体中文](README_zh.md) | [繁體中文](README_zh_TW.md)


<p align="center">
  <img src="markitdowngui/resources/markitdown-gui.png" alt="MarkItDown GUI icon" width="128">
</p>

# MarkItDown GUI Wrapper

Drop a file or paste a screenshot with **⌘V** on Mac or **Ctrl+V** on Windows and Linux. Edit the Markdown, then copy or save it. For a folder or a batch, choose the files to include and convert them together.

Built with [MarkItDown](https://github.com/microsoft/markitdown), PySide6 and Qt Quick Controls.

![Four documents selected for export alongside a preview of a survey report](image.png)

| Add inputs | Edit Markdown | Settings | Help and updates |
| --- | --- | --- | --- |
| ![Drop files or add URLs](docs/screenshots/start.png) | ![Markdown draft and live preview](docs/screenshots/editor.png) | ![Output and appearance settings](docs/screenshots/settings.png) | ![Help and shortcuts](docs/screenshots/help.png) |

## Features

- Drop files and folders, including nested folders. Add more files later and convert only the new inputs.
- Paste one or more webpage URLs. Starting conversion sends those URLs to the hosted Defuddle API.
- Pause, resume or stop after the current file. Retry failed inputs without losing successful results or edits.
- Search filenames and Markdown, compare rendered and raw views, and edit beside a live preview.
- Copy or save checked documents together or save a separate file for each input.
- Choose a local reader for scans and compare individual pages with the original. Apple Vision, Granite Docling and Tesseract work on supported systems. Server settings are separate.
- Opt-in fast local conversion for clear digital PDFs using `pdf-inspector`; scanned, mixed, uncertain, and encoding-problem PDFs continue through the existing conversion and OCR path.
- Settings for output folder, save mode, source-folder saves, OCR, and theme mode (light/dark/system).
- Help view with project links, OCR references, conversion references, and keyboard shortcuts.

## Installation

Download prebuilt binaries from [Releases](https://github.com/imadreamerboy/markitdown-gui/releases), or run from source.

### Release assets

- Windows: use `MarkItDown-Windows-Setup-<version>.exe` for the normal installer, or `MarkItDown-Windows-<version>.zip` for a portable folder.
- Linux: use `MarkItDown-Linux-<version>.AppImage` for a single-file app, or `MarkItDown-Linux-<version>.zip` for a portable folder.
- macOS 14 or newer: use `MarkItDown-macOS-<version>.dmg` and drag the app into Applications.

### Arch Linux (AUR)

On Arch Linux and Arch-based distributions, a community-maintained AUR package is available for `x86_64`. It is not maintained by the MarkItDown GUI project:

[`markitdown-gui-appimage`](https://aur.archlinux.org/packages/markitdown-gui-appimage)

```bash
yay -S markitdown-gui-appimage
# or
paru -S markitdown-gui-appimage
```

### Updating

- Packaged desktop builds are updated from [Releases](https://github.com/imadreamerboy/markitdown-gui/releases). The in-app update check reads the latest GitHub release, shows a short release-note summary, and prefers the asset for the current operating system. Help shows the selected asset, size, checksum availability, action, and restart behaviour before install.
- Windows and Linux packaged builds can start an in-app install when the preferred asset is a `.zip`: the app shows install progress, downloads the archive, verifies GitHub's SHA256 digest, prepares an external helper, closes, replaces the app folder, and restarts. A missing or malformed digest prevents an in-app download or install. The helper restores the previous version if replacement fails or the new process exits during a two-second startup check. It removes the backup only after that check succeeds; crashes after the check are outside this rollback guarantee. Help -> Diagnostics shows the last update result and any remaining backup path on the next launch. macOS packaged builds download, verify, and open the `.dmg` for manual drag-to-Applications installation.
- The Windows installer and Linux AppImage are additional first-install download options; the in-app self-update path intentionally keeps using the portable `.zip` asset.
- Update checks read asset digests directly from GitHub's release response. Release builds continue publishing `markitdown-release-manifest.json` for older installed clients.
- Source checkouts can update in place from the Help view with `Run source update`, or from a terminal:

```sh
python -m markitdowngui.utils.source_updater
```

The source updater first checks that the checkout has no tracked local changes and includes `requirements.txt`, then runs `git pull --ff-only`. It installs the exact exported runtime dependencies from `requirements.txt` and the editable app into the current Python environment, using `uv` when available or `pip` otherwise. Unrelated packages in that environment are retained. The Help view shows a restart action after it finishes.

For the first source upgrade from full PySide6, close the app, run `git pull --ff-only`, then run the command above from that updated checkout in the app's Python environment. An updater already running from an older release cannot perform the new migration. The freshly loaded updater removes former `PySide6` and `PySide6-Addons` packages whose versions differ from the pinned Essentials runtime, and reinstalls `PySide6-Essentials` to replace shared files; other installed packages are retained. If installation fails after Qt removal, rerun the updated updater before starting the app. A dedicated project environment can instead use `uv sync --locked` after pulling.

### Support bundles

The Help view shows a compact readiness summary for OCR, packaged updates, source updates, update checks, and logs. Copy diagnostics includes that readiness summary with home paths and obvious secret values redacted. The view can also export a support bundle for issue reports with a diagnostics report, sanitised settings, and capped recent log tails; raw recent file paths, output paths, and obvious secret values are excluded or redacted.

### Settings profiles

The Settings view can export or import a portable JSON profile for OCR, update, conversion, theme, language, and save-mode preferences. Profiles include provider endpoints and environment variable names, but exclude recent files, recent outputs, window state, and default output folders.

### Prerequisites

- Python `3.11.5`–`3.14` for source installs. Packaged apps include Python. If your checkout uses Python 3.10, close the app, pull the release and run `uv sync --locked --python 3.12` in the project folder before launching it again.
- macOS 14 or newer (required by Qt 6.12); older macOS releases need an older app release.
- For source installs on Linux, the Qt wheels require glibc 2.34 or newer on x86_64, or glibc 2.39 or newer on aarch64.
- `uv` (recommended)

Install dependencies:

```sh
uv sync
```

Alternative:

```sh
pip install -e .[dev]
```

### OCR Notes

#### Scans and screenshots

Drop a file or paste a screenshot with **⌘V** or **Ctrl+V**. A single local file converts immediately in an empty workspace by default. Choose **Review before converting** for the queue. Folders, batches, links, additional files and server-capable readers wait for **Convert**.

The reader you choose applies to single files, folders, batches and retries. The picker shows the local choices supported by your system.

| Reader | When to use it | Setup |
| --- | --- | --- |
| **Apple Vision** | Everyday scans, screenshots and mixed PDFs. Keeps selectable text on digital pages. | Included on macOS 26+. Selected on new profiles where available. Source builds require Swift and the macOS 26 SDK. |
| **Granite Docling** | Try a second reading of a table or columns. This reader processes every page you give it. | Optional on Apple silicon with macOS 15+. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), choose Granite Docling and select **Install Docling**. |
| **Tesseract** | Scans and images in specific languages. Keeps digital PDF pages. | [Install Tesseract](https://github.com/tesseract-ocr/tesseract). In **Settings → OCR**, browse to the executable if needed, enter codes such as `eng+deu` and choose **Test Tesseract**. |

- Choose **Embedded text only** to disable recognition. If a scan needs a reader, select one and retry. A large image without a central text layer can trigger recognition even when a heading is selectable. Check photos and complex page layouts against the source.
- In **Settings → OCR**, turn on **Read every PDF page with Vision** to replace selectable text too. Turn off **Preserve PDF images** before using a full-page reader or Tesseract on a PDF. With automatic Vision, preserving PDF images takes priority for PDFs. Screenshots in the same queue still use Vision.
- Docling downloads a separate Python 3.12 environment, MLX and the [Granite Docling V2 500M model](https://huggingface.co/ibm-granite/granite-docling-v2-500m-mlx). Allow 3 GB of space. The installation contacts package and model hosts, verifies the weights and checks that the model loads offline. Recognition runs on the Mac. To remove the installation, quit the app and remove just `~/Library/Application Support/MarkItDown/Readers/granite-v2-500m-1`.
- For Tesseract, **Install English + German** downloads language data for this app. Select **Use English + German** to activate it or **Use system languages** to restore your previous choice.
- **Review pages** shows the scan beside its Markdown when page boundaries are available. Use the arrows or type a page number and press Return. **⌘G** or **Ctrl+G** focuses the page field. Try a reader, edit the draft and choose **Use for page** or **⌘Return** on Mac. **Undo change** restores that page while review is open. Editing the full document removes page links.
- If a reader returns no text for one page, the result tells you which page to check. **Review pages** opens there. If the entire scan is unreadable, the file is marked as failed and excluded from export.
- **Check empty table cells** opens the first Vision page with repeated gaps in a table. Some cells may be blank in the original. Check the scan before editing or trying another reader.
- **Preview column order** appears when Vision finds two clearly separated columns of left-to-right prose and its transcript alternates between them. Check the draft against the scan. The app rearranges the existing paragraphs and keeps the original until you apply the change.
- A second reading can flag explicit sign changes such as −1.8 to +1.8. **Show value** selects a unique match. Always check figures, units and reading order against the original. This comparison cannot catch every omitted sign, swapped value or mistake shared by both readers.
- **Finder** users can move the app to Applications and choose **Settings → Add Finder action**. Confirm the workflow in macOS. Select one or more files in Finder and choose **Copy as Markdown** in Quick Actions or Services. This action uses local conversion and Vision for scans on supported Macs. It does not use cloud settings. If you move the app, add the action again.

![Page review highlights a sign change in a Granite Docling draft before it replaces the Apple Vision result](docs/screenshots/page-review.png)

### Other conversion options

- In the queue, open **Advanced options** for PDF speed, anydoc and image preservation. **Fast PDF conversion** is off by default. It checks digital PDFs and extracts each page separately so you can review it. Layout and line breaks may differ from MarkItDown. Scans still use the selected reader.
- **Anydoc conversion** runs locally and can read additional Office formats. When both options are enabled, anydoc is tried first on supported digital files. Image preservation takes priority.
- **Excel workbooks** may contain units, percentages or leading zeroes only in the displayed formatting. Choose **Review before converting**, add the workbook and enable **Use anydoc for this conversion** to try the displayed values. Compare rounded figures and sheet names against the original. The queue only shows options for the formats you added.
- Expand **Settings → OCR → Server options** for existing Azure, GLM-OCR and HTTP configurations. Check the endpoint and any secondary reader before starting. Choosing a local reader never sends the file to these services.
- Native MarkItDown extraction accepts local PDFs up to 256 MiB. Split larger PDFs into smaller files. If native extraction hits a resource limit, the app stops processing that file before trying OCR.
- `Azure + Tesseract` uses Azure Document Intelligence first when configured, then Tesseract as its local fallback.
- With `Azure + Tesseract` OCR enabled, digital-only PDFs retain native MarkItDown formatting. Mixed PDFs also process detected image and scan content, including scanned bodies beneath a native page heading. Local OCR uses the existing image-aware PDF pipeline to keep text in page order; OCR errors fail the conversion instead of returning partial text.
- `GLM-OCR` is available as a separate OCR provider for PDFs and images. It can fall back to another configured provider if selected in Settings.
- `HTTP OCR` sends a multipart `POST` with a `file` part, an optional `model` field and an optional bearer token from the configured environment variable. The server can return plain text, Markdown or JSON with `markdown`, `text`, `result`, `content`, `output` or an ordered `pages` array. The app rejects HTML responses such as sign-in pages.
- Preserved PDF images keep using the existing image-preservation pipeline. With `Azure + Tesseract` and system language data, OCR runs inside that helper. With app language packs, `GLM-OCR` or `HTTP OCR`, the app preserves images first and appends OCR text from the selected provider.
- Preserved DOCX images use MarkItDown's native DOCX conversion pipeline, retaining supported formatting such as underlining while exporting embedded images alongside the Markdown file.
- Local Tesseract and GLM-OCR Ollama process every page of multi-page TIFF files in order. A page failure fails the conversion instead of returning incomplete text.
- For server configurations, **Validate OCR** checks the settings for the primary provider and any selected fallback. The adjacent button tests the primary provider without uploading a document. Azure checks API-key access. Ollama checks the installed model list. The GLM-OCR Official API check looks for a local key. HTTP OCR and the SDK server receive an `OPTIONS` request without the configured bearer token. A reachable server can still reject an upload.
- GLM-OCR offers three modes in Settings:
  - `Official API`: easiest zero-setup path, reads `ZHIPU_API_KEY` or `GLMOCR_API_KEY` from the environment.
  - `Ollama`: easiest local path. The GUI calls Ollama's native `/api/generate` endpoint directly, with defaults `127.0.0.1:11434` and `glm-ocr:latest`.
  - `SDK Server (vLLM / SGLang)`: stronger self-hosted path. Point the app at an existing `/glmocr/parse` endpoint. Default: `http://127.0.0.1:5002/glmocr/parse`.
- The packaged desktop app does not bundle the GLM-OCR self-hosted runtime stack (`torch`, `transformers`, `vLLM`, `SGLang`, and related server/runtime pieces stay external).
- The project depends on `glmocr==0.1.5` for client-side Official API and SDK Server connectivity. Ollama is called directly over HTTP.
- The GLM-OCR client also requires PyMuPDF (AGPL version 3 or an Artifex commercial licence) and tqdm (MPL-2.0 and MIT). See [third-party notices](THIRD_PARTY_NOTICES.md) for distribution details. Image regions returned by the SDK are embedded in the Markdown so copied or saved output retains them.
- Azure OCR requires a Document Intelligence endpoint in Settings. For PDFs and images the app continues to request formula extraction, high-resolution OCR and font styles. [Azure may charge extra for these features](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/add-on-capabilities?view=doc-intel-4.0.0).
- Azure Document Intelligence pricing includes [500 free pages per month](https://azure.microsoft.com/en-us/products/ai-foundry/tools/document-intelligence#Pricing) at the time of writing.
- For API-key auth, set `AZURE_OCR_API_KEY`.
- If `AZURE_OCR_API_KEY` is not set, Azure OCR falls back to Azure identity credentials supported by `DefaultAzureCredential`.
- GLM-OCR project reference: [zai-org/GLM-OCR](https://github.com/zai-org/GLM-OCR)

### Recommended Local Hosting

For normal local use, the easiest path is Ollama. For stronger self-hosted deployments, use the GLM-OCR SDK Server with vLLM or SGLang.

### Ollama

1. Install Ollama.
2. Pull the model:

```sh
ollama pull glm-ocr:latest
```

3. Start the service if it is not already running:

```sh
ollama serve
```

4. In **Settings → OCR → Server options**, choose **GLM-OCR** and then **Ollama**.
5. Keep the defaults unless you changed them:
   - host: `127.0.0.1`
   - port: `11434`
   - model: `glm-ocr:latest`

### SDK Server

1. Create a separate Python environment for GLM-OCR.
2. Install `glmocr[selfhosted,server]` in that environment.
3. Start a local `vLLM` or `SGLang` backend for `zai-org/GLM-OCR`.
4. Start the SDK server:

```sh
python -m glmocr.server --config config.yaml
```

5. In this app, choose `GLM-OCR` -> `SDK Server (vLLM / SGLang)` and keep `http://127.0.0.1:5002/glmocr/parse`.

Minimal server-side `config.yaml`:

```yaml
pipeline:
  maas:
    enabled: false
  ocr_api:
    api_host: 127.0.0.1
    api_port: 8080
```

The official GLM-OCR docs show the full Ollama, `vLLM`, and `SGLang` setup commands:

- [Official Ollama deployment guide](https://github.com/zai-org/GLM-OCR/blob/main/examples/ollama-deploy/README.md)
- [Self-hosted SDK Server + Client Guide](https://github.com/zai-org/GLM-OCR/blob/main/examples/self-host/README.md)
- [GLM-OCR README](https://github.com/zai-org/GLM-OCR)

### Website URL Notes

- Website conversion uses the hosted [Defuddle](https://defuddle.md/) API.
- The app sends the pasted `http://` or `https://` URL to `https://defuddle.md/<url>` and stores the returned Markdown in the normal results view.
- Defuddle responses typically include YAML frontmatter metadata at the top when available.
- According to the [Defuddle Terms](https://defuddle.md/terms), unauthenticated requests are limited to `1,000` requests per month per IP address as of March 14, 2026.
- Because requests are sent directly from the desktop app, that free-tier limit applies to the user's own network IP.
- Website conversion requires an internet connection and depends on the external Defuddle service being available.

## Run the App

```sh
uv run python -m markitdowngui.main
```

## Supported Inputs

- Word: `.docx`, `.doc`, `.docm`, `.odt`, `.rtf`
- PowerPoint: `.pptx`, `.ppt`, `.pptm`, `.ppsx`, `.ppsm`, `.pps`, `.pot`
- Excel: `.xlsx`, `.xls`, `.xlsm`, `.xlsb`, `.ods`, `.csv`
- Other documents: `.pdf`, `.epub`, `.html`, `.htm`, `.ipynb`
- Text: `.txt`, `.text`, `.md`, `.markdown`, `.json`, `.jsonl`, `.xml`
- Images: `.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif`, `.tiff`, `.tif`, `.webp`
- Archives: `.zip`
- Website URLs

MarkItDown's native converters cover `.docx`, `.pptx`, `.xlsx`, `.xls`, `.pdf`, `.epub`, `.html`, `.csv`, `.json`, `.xml`, `.txt`, `.md`, `.ipynb`, `.png`, `.jpg`, `.jpeg`, and `.zip`. Images beyond those (`bmp`, `gif`, `tiff`, `tif`, `webp`) go through the OCR path. The remaining word-processing, presentation, spreadsheet, and OpenDocument formats use the bundled `anydoc` engine, so keep **Use anydoc for this conversion** enabled (or enable **Use anydoc by default**) to convert them. Any file that none of these engines supports fails with a clear conversion error instead of being skipped.

## Reviewing and saving results

1. **Find documents.** Search matches filenames and Markdown, ignoring case. Searching changes the list you see. All successful results stay checked until you change the selection. Choose **Select only matches** to export just the current matches.
2. **Check the text.** Open a result and choose **Edit**. **Apply edits** updates the result for this session. **Restore original** puts the conversion back in the editor. Save to keep your changes on disk. The source file stays untouched.
3. **Copy or save.** **Copy** takes the open document. **Copy selected** and the save buttons use the checked documents, including any hidden by a search. After a partial save, **Select unsaved** checks the results still waiting to be saved.

A single document keeps its Markdown without an added heading. A combined file separates multiple documents with filename headings. **Save selected to folder** writes one file per checked result to a folder you choose. With every result checked, the button reads **Save all to folder**. Repeated names get a suffix such as `report_1.md`. The main save button follows the save mode in Settings.

You can save finished results while conversion continues. The file picker uses the selection you opened it with. If you replace an export in the same session, documents that lost their only saved copy are marked unsaved again.

For extracted images, **Copy with images** embeds image data for compatible editors. **Copy text for chats** leaves placeholders so you can attach images separately. The preview displays extracted and supported inline images without fetching images linked from other locations.

Use **Inputs** to add files or **Reset results** to convert the same inputs again. **Start Over** clears both inputs and results. The app asks before discarding unsaved results.

## Folder Inputs

Use **Add Folder** (`Ctrl+Shift+O`) to queue a whole directory. The picker behaves like `folder/*`:

- Every supported document below the picked folder is queued, including nested subfolders.
- Hidden entries and project directories such as `.git`, `.svn`, `node_modules`, and `__pycache__` are skipped.
- Files with unsupported extensions are skipped, and the app explains when a folder contains nothing convertible.
- Output names stay unique when nested folders contain the same filename: `a/report.pdf` saves as `report.md`, while `a/b/report.pdf` saves as `report-b.md`.
- Dragging a folder onto the window follows the same rules.

## Keyboard Shortcuts

On macOS, use `⌘` in place of `Ctrl`.

| Action | Shortcut |
| --- | --- |
| Add files or a folder | `Ctrl+O` or `Ctrl+Shift+O` |
| Convert pending inputs | `Ctrl+B` |
| Pause or resume | `Ctrl+P` |
| Stop after the current file | `Esc` |
| Retry failed inputs | `Ctrl+R` |
| Search results, then focus the list | `Ctrl+F`, then `Enter` |
| Move through the list or toggle a checkbox | `↑` / `↓` or `Space` |
| Open the editor or apply edits | `Ctrl+E` or `Ctrl+Enter` |
| Copy the open result or all checked results | `Ctrl+C` or `Ctrl+Shift+C` |
| Save checked results | `Ctrl+S` |
| Clear the queue | `Ctrl+L` |
| Open Help | `Ctrl+K` |

## Build a Standalone Executable

```sh
uv sync --extra dev --locked
pyinstaller MarkItDown.spec --clean --noconfirm
```

The default spec builds an `onedir` app in `dist/MarkItDown/`. On macOS it also emits `dist/MarkItDown.app`.
Release workflows package Windows and Linux builds into platform-specific `.zip` artifacts, add a Windows Inno Setup `.exe` installer, add a Linux `.AppImage`, and package macOS builds into a drag-to-Applications `.dmg` from the `.app` bundle. The macOS bundle is signed with `MACOS_CODESIGN_IDENTITY` when configured, otherwise it uses ad-hoc signing. Each release also includes `markitdown-release-manifest.json` for update metadata and checksums.
That build intentionally excludes the GLM-OCR self-hosted runtime stack; local hosting stays external to the GUI.
The GUI installs `PySide6-Essentials` for Qt Quick and its controls; unused Qt WebEngine and Qt PDF packages are not required. macOS builds require macOS 14 or newer, matching the Qt 6.12 wheels.

## License

MarkItDown GUI is licensed under the **MIT License**. Commercial use, private
use, modification, redistribution, sublicensing, and sale are permitted under
that licence, subject to preserving the copyright and licence notice.

Third-party components keep their own licences. The app uses `PySide6`/Qt under
Qt's LGPL/commercial licensing model; see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for the runtime and
dependency notices that apply to source and packaged builds.

## Contributing

1. Fork the repository and create a branch.
2. Install dev dependencies:

```sh
uv pip install -e .[dev]
```

3. Make your changes.
4. Run tests:

```sh
uv sync --extra test --locked
uv run pytest -q
```

5. Open a pull request with a clear summary.

## Credits

- MarkItDown ([MIT License](https://opensource.org/licenses/MIT))
- PySide6 ([LGPLv3 License](https://www.gnu.org/licenses/lgpl-3.0.html))
- Qt Quick Controls ([Qt documentation](https://doc.qt.io/qt-6/qtquickcontrols-index.html))
- Lucide icons ([ISC License](https://lucide.dev/license))

