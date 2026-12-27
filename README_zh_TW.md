[English](README.md) | [简体中文](README_zh.md) | **繁體中文**

# MarkItDown GUI 轉換工具

將資料夾拖入 MarkItDown GUI，搜尋轉換後的 Markdown，只複製需要的文件。你也能在應用程式中修正表格、預覽排版並儲存選取的結果。

本應用程式使用 [MarkItDown](https://github.com/microsoft/markitdown)、PySide6 和 Qt Quick Controls 建置。

![勾選四份文件，並預覽調查報告](image.png)

| 新增輸入 | 編輯 Markdown | 設定 | 說明與更新 |
| --- | --- | --- | --- |
| ![拖入檔案或新增網址](docs/screenshots/start.png) | ![Markdown 草稿與即時預覽](docs/screenshots/editor.png) | ![輸出與外觀設定](docs/screenshots/settings.png) | ![說明與快速鍵](docs/screenshots/help.png) |

## 功能

- 拖入檔案或整個資料夾，包含子資料夾。之後可繼續新增檔案，只轉換新增的內容。
- 貼上一或多個網頁網址。開始轉換時，應用程式會將網址傳送至託管的 Defuddle API。
- 暫停、繼續或在目前檔案處理完畢後停止。重試失敗項目時會保留已成功轉換的結果和編輯內容。
- 搜尋檔名和 Markdown 內文，切換渲染檢視與原始 Markdown，編輯時即時預覽。
- 合併複製或儲存勾選的文件，也能為每個輸入分別儲存一個檔案。
- 支援 Apple Vision、Granite Docling、Tesseract、Azure、GLM-OCR 和 HTTP OCR。
- 可選的快速本機轉換，適用於清晰的數位 PDF；掃描、混合、信心不足或存在編碼問題的 PDF 會繼續使用既有轉換與 OCR 流程。
- 設定項包含輸出資料夾、儲存模式、儲存到來源資料夾、批次大小、OCR、更新、語言和主題模式（淺色/深色/跟隨系統）。
- 說明頁包含專案連結、OCR 參考、轉換參考、診斷資訊和鍵盤快速鍵。

## 安裝

你可以從 [Releases](https://github.com/imadreamerboy/markitdown-gui/releases) 下載預先編譯版本，或從原始碼執行。

### Release 制品

- Windows：一般使用者使用 `MarkItDown-Windows-Setup-<version>.exe` 安裝器；需要可攜版時使用 `MarkItDown-Windows-<version>.zip`。
- Linux：一般使用者使用 `MarkItDown-Linux-<version>.AppImage` 單檔應用；需要可攜資料夾時使用 `MarkItDown-Linux-<version>.zip`。
- 在執行 macOS 14.4 或更新版本的 Apple 晶片 Mac 上，打開 `MarkItDown-macOS-<version>.dmg`，並把應用拖入 Applications。

### 更新

- 打包版桌面應用程式從 GitHub Releases 更新。應用內更新檢查會讀取最新 release，顯示簡短說明，並優先選擇目前作業系統對應的制品。
- Windows 和 Linux 打包版在首選制品為 `.zip` 時可啟動應用內安裝：下載、驗證 SHA256（如 release metadata 可用）、準備外部 helper、關閉應用、替換應用資料夾、重新啟動，並在替換失敗時回滾。下一次啟動後，說明頁診斷會顯示上次更新結果和回滾備份資料夾。
- macOS 打包版會下載、驗證並開啟 `.dmg`，使用者再手動拖入 Applications。
- Windows 安裝器和 Linux AppImage 是額外的首次安裝下載選項；應用內自動更新會繼續優先使用可攜 `.zip` 制品。
- Release 會發布 `markitdown-release-manifest.json`，包含平台、大小和 SHA256 metadata。
- 原始碼 checkout 可以在說明頁執行 `Run source update`，也可以在終端機執行：

```sh
python -m markitdowngui.utils.source_updater
```

原始碼更新器會先確認沒有已追蹤的本機修改，接著執行 `git pull --ff-only`，並優先用 `uv`、否則用 `pip` 重新安裝 editable 環境。完成後說明頁會顯示重新啟動操作。

首次從完整 PySide6 升級原始碼版時，請先關閉應用，執行 `git pull --ff-only`，然後在應用的 Python 環境中從更新後的目錄執行上面的命令。舊版已經啟動的更新程式無法執行這項新遷移。新更新程式會移除版本與鎖定的 Essentials 不一致的原先 `PySide6` 和 `PySide6-Addons`，並重新安裝 `PySide6-Essentials` 以恢復共用檔案；其他已安裝的套件會保留。如果移除 Qt 後安裝失敗，請在啟動應用前重新執行更新後的更新程式。專用專案環境也可以在拉取程式碼後執行 `uv sync --locked`。

### 支援包

說明頁會顯示 OCR、打包更新、原始碼更新、更新檢查和日誌的簡短就緒狀態。複製診斷會包含該狀態，並會隱藏使用者家目錄和明顯 secret。支援包會匯出診斷報告、已清理的設定和截斷後的最近日誌；原始最近檔案路徑、輸出路徑和明顯 secret 會被排除或脫敏。

### 設定設定檔

設定頁可以匯入或匯出可攜 JSON 設定檔，覆蓋 OCR、更新、轉換、主題、語言和儲存模式偏好。設定檔會包含提供者端點和環境變數名稱，但不會包含最近檔案、最近輸出、視窗狀態或預設輸出資料夾。

### 前置需求

- 原始碼安裝需要 Python `3.11.5`–`3.14`。封裝版已包含 Python。若先前使用 Python 3.10，請先關閉應用程式，拉取新版原始碼，再於專案目錄執行 `uv sync --locked --python 3.12`，然後重新啟動。
- macOS 需要 14.4 或更新版本（Qt 6.12 的要求）。
- Linux 原始碼安裝的 Qt wheel 要求：x86_64 需要 glibc 2.34 或更新版本，aarch64 需要 glibc 2.39 或更新版本。
- 建議使用 `uv`

安裝相依套件：

```sh
uv sync
```

也可以：

```sh
pip install -e .[dev]
```

### OCR 說明

- 將本機檔案拖入空白工作區，或按 ⌘V / Ctrl+V 貼上螢幕截圖。按「轉換前確認」可先檢視佇列。資料夾、批次、連結與伺服器辨識要手動開始轉換。
- 單檔、批次、資料夾與重試都使用同一個辨識選項。新設定在 macOS 26 以上預設使用 **Apple Vision**，保留數位 PDF 的文字，只辨識掃描頁和圖片。可在設定中選擇辨識每一頁，或選「僅擷取原文」關閉辨識。
- **Granite Docling V2 500M** 適合表格和分欄，會辨識每一頁。需搭載 Apple 晶片與 macOS 15 以上，請先安裝 [uv](https://docs.astral.sh/uv/)，選擇「安裝 Docling」，並預留 3 GB。首次安裝會下載及驗證模型，之後可離線辨識。
- **Tesseract** 在本機辨識掃描頁和圖片。請[安裝 Tesseract](https://github.com/tesseract-ocr/tesseract)，在設定中指定執行檔與語言，也可選擇安裝並啟用英文與德文資料。三種本機辨識方式都不會自動切換到其他服務。
- 按「核對頁面」對照原稿。用方向鍵換頁，或按 ⌘G / Ctrl+G 輸入頁碼並按 Enter。可重讀、編輯、套用及復原單頁。再次辨識時會提示部分正負號差異。按「查看數值」可跳至唯一符合的數值。請自行核對數字、單位和順序，並在編輯整份文件前完成核對。
- 若某頁未辨識出文字，結果清單會提示頁碼。按「核對頁面」可直接跳至該頁。若整份掃描文件都未辨識出文字，轉換會標示為失敗，該檔案不會匯出。
- 若 Vision 辨識的表格有多列出現空白儲存格，請對照原稿核對。部分儲存格可能本來就是空白。
- 若 Vision 辨識到左右分欄的內文且段落交錯，可按「預覽分欄順序」，先讀完左欄。確認套用後才會更改原文。
- 在設定的 OCR 區展開「伺服器選項」可使用 Azure、GLM-OCR 或 HTTP。Finder 使用者可將應用程式移到「應用程式」後，在設定中加入 Finder 動作來複製 Markdown。
- **快速 PDF 轉換** 預設關閉。它會逐頁擷取數位 PDF。掃描頁仍使用所選辨識方式。保留 PDF 圖片時會優先保留圖片，使用全頁辨識或 Tesseract 前請先關閉此選項。
- Excel 的單位、百分比和前導零可能只出現在顯示格式中。選擇「轉換前確認」，加入活頁簿並啟用「在此次轉換中使用 anydoc」，再對照原始檔案核對四捨五入結果和工作表名稱。佇列只顯示適用於已加入檔案的選項。
- MarkItDown 原生擷取支援最大 256 MiB 的本機 PDF。請先分割較大的檔案。原生擷取達到資源限制時，應用程式會停止處理該檔案，不再嘗試 OCR。
- `Azure + Tesseract` 在設定後會優先使用 Azure Document Intelligence，然後使用 Tesseract 作為本機回退。
- `GLM-OCR` 是獨立 OCR 提供者，適用於 PDF 和圖片。可在設定中選擇另一個已設定提供者作為回退。
- `HTTP OCR` 使用 multipart `POST` 傳送 `file`、選填的 `model` 欄位，以及從指定環境變數讀取的選用 Bearer 權杖。伺服器可傳回純文字、Markdown 或含 `markdown`、`text`、`result`、`content`、`output` 欄位或有序 `pages` 陣列的 JSON。應用程式會拒絕登入頁面等 HTML 回應。
- 保留 PDF 圖片時會繼續使用既有圖片保留管線。使用系統語言包時，`Azure + Tesseract` 在該元件內執行 OCR。應用程式語言包、`GLM-OCR` 或 `HTTP OCR` 會先保留圖片，再追加所選提供者的 OCR 文字。
- **驗證 OCR** 會檢查主要和備援提供者的設定。旁邊的按鈕可檢查主要提供者，無需上傳文件。Azure 檢查 API 金鑰能否存取服務，Ollama 檢查已安裝的模型，GLM-OCR 官方 API 模式僅檢查本機是否已設定金鑰。HTTP OCR 和 SDK 伺服器會收到不含所設 Bearer 權杖的 `OPTIONS` 要求。可連線到服務不代表可以上傳文件。
- GLM-OCR 在設定頁中提供三種模式：
  - `Official API`：最簡單的零設定方式，從環境變數讀取 `ZHIPU_API_KEY` 或 `GLMOCR_API_KEY`。
  - `Ollama`：最簡單的本機路徑。GUI 直接呼叫 Ollama 原生 `/api/generate` 端點，預設 `127.0.0.1:11434` 和 `glm-ocr:latest`。
  - `SDK Server (vLLM / SGLang)`：更強的自架路徑。把應用指向現有 `/glmocr/parse` 端點即可。預設值為 `http://127.0.0.1:5002/glmocr/parse`。
- 打包版桌面應用不會內建 GLM-OCR 自架執行環境；`torch`、`transformers`、`vLLM`、`SGLang` 和相關 server/runtime 元件仍需在應用外部部署。
- 專案依賴 `glmocr==0.1.5`，用於客戶端 Official API 和 SDK Server 連線。Ollama 透過 HTTP 直接呼叫。
- 請在設定中填寫 Azure Document Intelligence 端點。處理 PDF 和圖片時，Azure OCR 會繼續要求公式擷取、高解析度 OCR 和字型樣式擷取。[Azure 可能會為這些功能額外收費](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/add-on-capabilities?view=doc-intel-4.0.0)。
- Azure Document Intelligence 價格頁面在本文撰寫時包含 [每月 500 頁免費額度](https://azure.microsoft.com/en-us/products/ai-foundry/tools/document-intelligence#Pricing)。
- API key 認證請設定 `AZURE_OCR_API_KEY`。
- 如果未設定 `AZURE_OCR_API_KEY`，Azure OCR 會回退到 `DefaultAzureCredential` 支援的 Azure 身分憑證。
- GLM-OCR 專案參考：[zai-org/GLM-OCR](https://github.com/zai-org/GLM-OCR)

### 建議的本機託管方式

一般本機使用建議選擇 Ollama。更強的自架部署可使用 GLM-OCR SDK Server，並搭配 vLLM 或 SGLang。

### Ollama

1. 安裝 Ollama。
2. 拉取模型：

```sh
ollama pull glm-ocr:latest
```

3. 如果服務沒有自動啟動，執行：

```sh
ollama serve
```

4. 在本應用中選擇 `GLM-OCR` -> `Ollama`。
5. 除非你改過本機設定，否則保留預設值：
   - host: `127.0.0.1`
   - port: `11434`
   - model: `glm-ocr:latest`

### SDK Server

1. 為 GLM-OCR 建立單獨的 Python 環境。
2. 在該環境中安裝 `glmocr[selfhosted,server]`。
3. 為 `zai-org/GLM-OCR` 啟動本機 `vLLM` 或 `SGLang` 後端。
4. 啟動 SDK server：

```sh
python -m glmocr.server --config config.yaml
```

5. 在本應用中選擇 `GLM-OCR` -> `SDK Server (vLLM / SGLang)`，並使用 `http://127.0.0.1:5002/glmocr/parse`。

最小 server 端 `config.yaml`：

```yaml
pipeline:
  maas:
    enabled: false
  ocr_api:
    api_host: 127.0.0.1
    api_port: 8080
```

官方 GLM-OCR 文件包含完整的 Ollama、`vLLM` 和 `SGLang` 設定命令：

- [官方 Ollama 部署指南](https://github.com/zai-org/GLM-OCR/blob/main/examples/ollama-deploy/README.md)
- [Self-hosted SDK Server + Client 指南](https://github.com/zai-org/GLM-OCR/blob/main/examples/self-host/README.md)
- [GLM-OCR README](https://github.com/zai-org/GLM-OCR)

### 網站 URL 說明

- 網站轉換使用託管的 [Defuddle](https://defuddle.md/) API。
- 應用會把貼上的 `http://` 或 `https://` URL 傳送到 `https://defuddle.md/<url>`，並把返回的 Markdown 存到結果頁。
- Defuddle 回應通常會在可用時包含 YAML frontmatter metadata。
- 根據 [Defuddle Terms](https://defuddle.md/terms)，未認證請求截至 2026 年 3 月 14 日限制為每個 IP 每月 `1,000` 次。
- 請求直接從桌面應用發出，因此該免費額度限制適用於使用者自己的網路 IP。
- 網站轉換需要網路連線，並依賴外部 Defuddle 服務可用。

## 執行應用

```sh
uv run python -m markitdowngui.main
```

## 支援的輸入

- Word: `.docx`、`.doc`、`.docm`、`.odt`、`.rtf`
- PowerPoint: `.pptx`、`.ppt`、`.pptm`、`.ppsx`、`.ppsm`、`.pps`、`.pot`
- Excel: `.xlsx`、`.xls`、`.xlsm`、`.xlsb`、`.ods`、`.csv`
- 其他文件: `.pdf`、`.epub`、`.html`、`.htm`、`.ipynb`
- 文字: `.txt`、`.text`、`.md`、`.markdown`、`.json`、`.jsonl`、`.xml`
- 圖片: `.png`、`.jpg`、`.jpeg`、`.bmp`、`.gif`、`.tiff`、`.tif`、`.webp`
- 壓縮檔: `.zip`
- 網站 URL

MarkItDown 原生轉換器支援 `.docx`、`.pptx`、`.xlsx`、`.xls`、`.pdf`、`.epub`、`.html`、`.csv`、`.json`、`.xml`、`.txt`、`.md`、`.ipynb`、`.png`、`.jpg`、`.jpeg` 與 `.zip`。除此之外的圖片（`bmp`、`gif`、`tiff`、`tif`、`webp`）走 OCR 流程。其餘文書處理、簡報、試算表與 OpenDocument 格式由內建的 `anydoc` 引擎處理，請保持開啟 **Use anydoc for this conversion**（或在設定中開啟 **Use anydoc by default**）。以上引擎皆不支援的檔案會回報明確的轉換錯誤，而不會被靜默略過。

## 檢查與儲存結果

1. **尋找文件。** 搜尋會比對檔名和 Markdown 內文，不區分大小寫。搜尋只會篩選清單，成功轉換的結果預設全部勾選。按一下**僅選取相符項目**，即可只匯出目前相符的結果。
2. **檢查文字。** 開啟結果並按一下**編輯**。**套用變更**只會更新本次工作階段中的結果。**還原原文**會將最初的轉換結果放回編輯器。請儲存至磁碟以保留變更，來源檔案不會被修改。
3. **複製或儲存。** **複製**會複製目前開啟的文件。**複製所選**和儲存按鈕適用於所有勾選的文件，包括搜尋時隱藏的文件。儲存部分結果後，按一下**選取未儲存項目**即可勾選剩餘的結果。

只匯出一份文件時會保留原始格式，不會額外加入標題。合併多份文件時會以檔名作為各節標題。**將所選結果儲存至資料夾**會在指定的資料夾中為每份勾選的文件儲存一個檔案。全選時，按鈕顯示為**全部儲存到資料夾**。同名檔案會自動加上尾碼，例如 `report_1.md`。主要儲存按鈕會依照設定中的儲存模式運作。

轉換過程中也能儲存已完成的結果。應用程式會依照開啟儲存對話方塊時勾選的內容匯出。在同一工作階段覆寫匯出檔案後，失去唯一儲存副本的文件會重新標示為未儲存。

針對擷取出的圖片，**複製並包含圖片**會嵌入圖片資料，供相容的編輯器使用。**複製聊天文字**會保留圖片預留位置，方便你另外附上圖片。預覽會顯示擷取出的圖片和支援的內嵌圖片，不會載入連往其他位置的圖片。

在**輸入**中可繼續新增檔案。**重設結果**會保留輸入以便重新轉換，**重新開始**會同時清空輸入與結果。捨棄尚未儲存的結果前，應用程式會請你確認。

## 資料夾輸入

使用**新增資料夾**（`Ctrl+Shift+O`）可加入整個目錄，行為類似 `folder/*`：

- 所選資料夾下的所有受支援文件都會加入佇列，包括子資料夾。
- 隱藏項目以及 `.git`、`.svn`、`node_modules`、`__pycache__` 等專案目錄會被略過。
- 副檔名不受支援的檔案會被略過；若資料夾中沒有可轉換的內容，應用程式會提示。
- 當子資料夾中存在同名檔案時，輸出名稱仍保持唯一：`a/report.pdf` 儲存為 `report.md`，而 `a/b/report.pdf` 儲存為 `report-b.md`。
- 將資料夾拖入視窗時遵循相同規則。

## 鍵盤快速鍵

在 macOS 上，請用 `⌘` 取代 `Ctrl`。

| 操作 | 快速鍵 |
| --- | --- |
| 新增檔案或資料夾 | `Ctrl+O` 或 `Ctrl+Shift+O` |
| 轉換待處理的輸入 | `Ctrl+B` |
| 暫停或繼續 | `Ctrl+P` |
| 目前檔案處理完畢後停止 | `Esc` |
| 重試失敗項目 | `Ctrl+R` |
| 搜尋結果，然後移至清單 | `Ctrl+F`，然後按 `Enter` |
| 在清單中移動或切換勾選狀態 | `↑` / `↓` 或 `Space` |
| 開啟編輯器或套用變更 | `Ctrl+E` 或 `Ctrl+Enter` |
| 複製目前文件或所有勾選的文件 | `Ctrl+C` 或 `Ctrl+Shift+C` |
| 儲存勾選的結果 | `Ctrl+S` |
| 清空佇列 | `Ctrl+L` |
| 開啟說明 | `Ctrl+K` |

## 建置獨立執行檔

```sh
uv pip install -e .[dev]
pyinstaller MarkItDown.spec --clean --noconfirm
```

預設 spec 會在 `dist/MarkItDown/` 產生 `onedir` 應用。macOS 也會產生 `dist/MarkItDown.app`。
Release workflow 會把 Windows 和 Linux build 打包成平台專屬 `.zip`，額外產生 Windows Inno Setup `.exe` 安裝器和 Linux `.AppImage`，並把 macOS `.app` bundle 打包成拖入 Applications 的 `.dmg`。如果設定了 `MACOS_CODESIGN_IDENTITY`，macOS bundle 會使用該身份簽名，否則使用 ad-hoc signing。每個 release 也會包含 `markitdown-release-manifest.json`，用於更新 metadata 和 checksum。
該 build 會刻意排除 GLM-OCR 自架執行環境；本機託管仍在 GUI 外部完成。

## 授權

MarkItDown GUI 採用 **MIT License**。該授權允許商業使用、私人使用、修改、
再散布、再授權和銷售，但需要保留版權和授權聲明。

第三方元件仍適用各自的授權。應用程式使用 `PySide6`/Qt，需遵守 Qt 的
LGPL/商業授權模式；原始碼和打包版本適用的執行環境與相依套件聲明請見
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

## 貢獻

1. Fork 此儲存庫並建立分支。
2. 安裝開發相依套件：

```sh
uv pip install -e .[dev]
```

3. 提交程式碼修改。
4. 執行測試：

```sh
uv run pytest -q
```

5. 開 PR 並清楚說明變更內容。

## 致謝

- MarkItDown ([MIT License](https://opensource.org/licenses/MIT))
- PySide6 ([LGPLv3 License](https://www.gnu.org/licenses/lgpl-3.0.html))
- Qt Quick Controls ([Qt documentation](https://doc.qt.io/qt-6/qtquickcontrols-index.html))
- Lucide icons ([ISC License](https://lucide.dev/license))
