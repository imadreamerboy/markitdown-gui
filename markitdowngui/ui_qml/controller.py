from __future__ import annotations

import os
from dataclasses import replace
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QDir, QObject, Property, QProcess, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPalette

from markitdowngui.core import readers
from markitdowngui.ui_qml.conversion_worker import ConversionWorker
from markitdowngui.ui_qml.page_review import PageReview
from markitdowngui.core.conversion import (
    ANYDOC_EXTENSIONS,
    AZURE_OCR_API_KEY_ENV_VAR,
    BACKEND_NATIVE,
    DEFAULT_HTTP_OCR_API_KEY_ENV,
    DEFAULT_HTTP_OCR_TIMEOUT_SECONDS,
    DEFAULT_GLMOCR_OLLAMA_HOST,
    DEFAULT_GLMOCR_OLLAMA_MODEL,
    DEFAULT_GLMOCR_OLLAMA_PORT,
    DEFAULT_GLMOCR_SDK_SERVER_URL,
    DOCX_EXTENSION,
    FOLDER_INPUT_EXTENSIONS,
    GLMOCR_API_KEY_ENV_VAR,
    GLMOCR_MODE_OLLAMA,
    GLMOCR_MODE_SDK_SERVER,
    IMAGE_EXTENSIONS,
    LOCAL_PROVIDERS,
    OCR_PROVIDER_AZURE_TESSERACT,
    OCR_PROVIDER_GLMOCR,
    OCR_PROVIDER_HTTP,
    OCR_PROVIDER_NONE,
    PDF_EXTENSION,
    ZHIPU_API_KEY_ENV_VAR,
    ConversionOutcome,
    ConversionOptions,
    test_ocr_provider_connection,
    validate_ocr_setup,
)
from markitdowngui.core.file_utils import FileManager
from markitdowngui.core.ocr_providers import OCR_PROVIDER_LABELS
from markitdowngui.core.input_sources import (
    BATCH_URL_LIMIT,
    BatchUrlParseResult,
    OutputNameRules,
    collect_folder_files,
    decode_batch_url_file,
    is_web_url,
    parse_batch_urls,
    relocated_output_stem,
    source_output_dir,
    source_output_stem,
    source_relative_label,
)
from markitdowngui.core.markdown_assets import (
    MarkdownSaveInput,
    PreparedMarkdownAssets,
    cleanup_temp_asset_root,
    create_temp_asset_root,
    markdown_has_local_image_assets,
    prepare_combined_markdown_for_save_transaction,
    prepare_markdown_for_clipboard,
    prepare_markdown_for_separate_save_transaction,
    prepare_markdown_text_for_clipboard,
)
from markitdowngui.core.settings import SettingsManager
from markitdowngui.ui_qml.models import QueueModel, ResultFilter, ResultItem, ResultModel
from markitdowngui.ui_qml.preview import render_preview
from markitdowngui.utils.logger import AppLogger, build_diagnostic_report
from markitdowngui.utils.packaged_updater import (
    PackagedUpdateError,
    build_packaged_update_plan,
    cleanup_prepared_update,
    clear_packaged_update_result,
    install_packaged_update,
    is_packaged_app,
    launch_replace_helper,
    read_packaged_update_result,
)
from markitdowngui.utils.source_updater import (
    SOURCE_UPDATE_DIRTY,
    SOURCE_UPDATE_NOT_CHECKOUT,
    build_source_update_command,
    run_source_update,
)
from markitdowngui.utils.settings_profile import (
    export_settings_profile,
    import_settings_profile,
)
from markitdowngui.utils.support_bundle import (
    create_support_bundle,
    redact_diagnostic_text,
)
from markitdowngui.utils.translations import (
    DEFAULT_LANG,
    get_available_languages,
    get_translation,
)
from markitdowngui.utils.update_checker import (
    ReleaseAsset,
    UpdateChecker,
    select_release_asset,
)


_PREVIEW_HEADING_RE = re.compile(r'<h([1-3]) style="([^"]*)"><span style="([^"]*)">')
_PREVIEW_HEADING_MARGINS = {
    "1": "10px",
    "2": "8px",
    "3": "6px",
}
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MARKDOWN_DECORATION_RE = re.compile(r"[*_`>#]")
_SOURCE_UPDATE_COMPLETE_MESSAGE = "Source update complete. Restart the app."
_DEFAULT_HTTP_OCR_ENDPOINT = "http://127.0.0.1:8000/ocr"

class PackagedUpdateInstaller(QThread):
    progressChanged = Signal(str, int)
    installReady = Signal(str)
    manualInstallOpened = Signal(str)
    installError = Signal(str)

    def __init__(self, asset: dict[str, object], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.asset = dict(asset)

    def run(self) -> None:
        try:
            plan = build_packaged_update_plan(self.asset)
            opened_path = install_packaged_update(
                self.asset,
                progress_callback=self.progressChanged.emit,
                launch_helper=False,
            )
        except PackagedUpdateError as exc:
            self.installError.emit(str(exc))
            return
        except Exception as exc:
            self.installError.emit(f"Update install failed: {exc}")
            return
        if plan.mode == "dmg":
            self.manualInstallOpened.emit(str(opened_path))
            return
        self.installReady.emit(str(opened_path))


class SourceUpdateInstaller(QThread):
    progressChanged = Signal(str, int)
    updateFinished = Signal()
    updateError = Signal(str)

    def run(self) -> None:
        try:
            result = run_source_update(progress_callback=self.progressChanged.emit)
        except Exception as exc:
            self.updateError.emit(f"Source update failed: {exc}")
            return
        if result == 0:
            self.updateFinished.emit()
            return
        if result == SOURCE_UPDATE_NOT_CHECKOUT:
            self.updateError.emit("No Git source checkout found for this installation.")
            return
        if result == SOURCE_UPDATE_DIRTY:
            self.updateError.emit(
                "Source checkout has local changes. Commit, stash, or discard them before updating."
            )
            return
        self.updateError.emit(f"Source update failed with exit code {result}.")


class OcrConnectionTester(QThread):
    connectionSucceeded = Signal(str)
    connectionFailed = Signal(str)

    def __init__(
        self,
        options: ConversionOptions,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.options = options

    def run(self) -> None:
        try:
            message = test_ocr_provider_connection(self.options)
        except Exception as exc:
            self.connectionFailed.emit(str(exc))
            return
        self.connectionSucceeded.emit(message)


class AppController(QObject):
    statusChanged = Signal()
    progressChanged = Signal()
    conversionActivityChanged = Signal()
    convertingChanged = Signal()
    pausedChanged = Signal()
    queueChanged = Signal()
    resultsChanged = Signal()
    inputsAdded = Signal(int)
    exportChanged = Signal()
    filterChanged = Signal()
    visibleSelectionChanged = Signal()
    selectedResultChanged = Signal()
    previewModeChanged = Signal()
    settingsChanged = Signal()
    themeChanged = Signal()
    saveDefaultsChanged = Signal()
    updateNotificationChanged = Signal()
    updateInstallChanged = Signal()
    sourceUpdateChanged = Signal()
    ocrConnectionTestChanged = Signal()
    ocrCheckFinished = Signal(str, str)
    diagnosticsChanged = Signal()
    discardResultsRequested = Signal(str)
    discardInputRequested = Signal(str)
    closeApproved = Signal()
    urlQueued = Signal(str)
    batchUrlsQueued = Signal()
    batchUrlTextLoaded = Signal(str)
    toastRequested = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.settings = SettingsManager()
        self._reader = PageReview(self)
        self._clipboard_dir = None
        self.file_manager = FileManager()
        self.result_model = ResultModel()
        self.queue_model = QueueModel(self.result_model)
        self.result_filter = ResultFilter(self.result_model)
        # All three models belong to the GUI thread. Tear down the proxy and
        # its sources with their controller, independently of Python GC timing.
        for model in (self.result_filter, self.queue_model, self.result_model):
            model.setParent(self)
        self.result_model.selectionChanged.connect(self.exportChanged)
        self.saveDefaultsChanged.connect(self.exportChanged)
        self.queueChanged.connect(self.conversionActivityChanged)
        self.selectedResultChanged.connect(self.visibleSelectionChanged)
        self.filterChanged.connect(self.visibleSelectionChanged)
        self.resultsChanged.connect(self.visibleSelectionChanged)
        self._reported_sources: set[str] = set()
        self.worker: ConversionWorker | None = None
        self._status = "Ready to convert"
        self._progress = 0
        self._completed_count = 0
        self._total_count = 0
        self._active_source = ""
        self._converting = False
        self._paused = False
        self._selected_result_index = -1
        self._preview_mode = "rendered"
        self._preview_cache: tuple[tuple[str, bool, str], str] | None = None
        self._anydoc_override: bool | None = None
        # Folder inputs remember their picked root so queue labels and output
        # names can stay unique when nested files share a filename.
        self._folder_inputs: dict[str, str] = {}
        self._temp_asset_root: str | None = None
        # Failed-only retries retain successful outputs, so their asset roots must
        # outlive the next conversion worker until the result set is cleared.
        self._temp_asset_roots: set[str] = set()
        self._cancel_requested = False
        self._pending_result_discard: Callable[[], None] | None = None
        self._pending_update_helper: Path | None = None
        self._update_checker: UpdateChecker | None = None
        self._update_installer: PackagedUpdateInstaller | None = None
        self._update_check_manual = False
        self._available_update_version = ""
        self._available_release_url = ""
        self._available_release_notes = ""
        self._available_release_assets: list[dict[str, object]] = []
        self._preferred_release_asset: dict[str, object] = {}
        self._update_install_running = False
        self._update_install_progress = 0
        self._update_install_status = ""
        self._last_packaged_update_result = ""
        self._source_update_runner: SourceUpdateInstaller | None = None
        self._source_update_running = False
        self._source_update_progress = 0
        self._source_update_status = ""
        self._ocr_connection_tester: OcrConnectionTester | None = None
        self._ocr_connection_test_running = False

    @Property(QObject, constant=True)
    def reader(self):
        return self._reader

    @Property(bool, notify=selectedResultChanged)
    def canReviewPages(self):
        item = self.result_model.item_at(self._selected_result_index)
        return bool(item and item.outcome.pages and not item.failed)

    @Property(bool, notify=settingsChanged)
    def instant(self):
        return self.settings.get_instant()

    @Slot(bool)
    def setInstant(self, value):
        self.settings.set_instant(value)
        self.settingsChanged.emit()

    @Property(bool, notify=settingsChanged)
    def quickVision(self) -> bool:
        return (self.reader.visionAvailable and not self.ocrEnabled
                and self.settings.get_quick_vision())

    @Slot(bool)
    def setQuickVision(self, value: bool) -> None:
        self.settings.set_quick_vision(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Property(str, notify=settingsChanged)
    def readerChoice(self) -> str:
        """One effective selection for the workspace and settings, including old profiles."""
        if self.quickVision:
            return readers.VISION
        if not self.ocrEnabled:
            return OCR_PROVIDER_NONE
        return self.ocrProvider

    @Property(bool, notify=settingsChanged)
    def readerMaySendFiles(self) -> bool:
        """Only explicit conversion can start a server-capable configuration."""
        return self.ocrEnabled and self.ocrProvider not in LOCAL_PROVIDERS and (
            self.ocrProvider != OCR_PROVIDER_AZURE_TESSERACT or bool(self.docintelEndpoint)
            or self.ocrFallbackProvider == OCR_PROVIDER_HTTP
        )

    @Slot(str)
    def setReaderChoice(self, choice: str) -> None:
        if self._converting or self.reader.busy:
            return
        if choice == OCR_PROVIDER_NONE:
            self.settings.set_quick_vision(False)
            self.settings.set_ocr_enabled(False)
        elif choice == readers.VISION and self.reader.visionAvailable:
            self.settings.set_ocr_enabled(False)
            self.settings.set_quick_vision(True)
        elif choice == "vision_all" or choice in OCR_PROVIDER_LABELS:
            self.settings.set_quick_vision(False)
            self.settings.set_ocr_enabled(True)
            self.setOcrProvider(readers.VISION if choice == "vision_all" else choice)
            return
        else:
            return
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot("QVariant", result=bool)
    def openInputs(self, values):
        paths = self._paths_from_variant(values)
        single = (not self.hasQueue and len(paths) == 1 and not is_web_url(paths[0])
                  and Path(paths[0]).is_file())
        if not self.addDroppedInputs(values):
            return False
        if single and self.instant:
            self._quick_convert(paths[0])
        return True

    def _quick_convert(self, path: str) -> None:
        # Keep network-capable configurations and mixed batches in the queue.
        if self.reader.busy or self.pendingCount != 1:
            return
        if not self.ocrEnabled and not self.quickVision and Path(path).suffix.lower() in IMAGE_EXTENSIONS:
            self.toastRequested.emit("error", self.translate("reader_choose"))
            return
        if self.readerMaySendFiles:
            return
        self.convert()

    @Property(bool, constant=True)
    def finderSupported(self):
        return sys.platform == "darwin" and bool(getattr(sys, "frozen", False))

    @Slot()
    def installFinderAction(self):
        from markitdowngui.core.finder import write_quick_action

        if not self.finderSupported:
            return
        try:
            workflow = write_quick_action(readers.reader_home().parent, sys.executable)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(workflow))):
                raise OSError(f"Could not open {workflow}")
        except OSError as exc:
            self.toastRequested.emit("error", str(exc))

    @Slot(result=bool)
    def pasteImage(self):
        if self._queue_change_locked():
            return False
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            self.toastRequested.emit("error", self.translate("reader_no_clipboard"))
            return False
        if self._clipboard_dir is None:
            self._clipboard_dir = tempfile.TemporaryDirectory(prefix="markitdown-paste-")
        directory = Path(self._clipboard_dir.name).resolve()
        source = directory / f"Screenshot {len(list(directory.iterdir())) + 1}.png"
        if not image.save(str(source), "PNG"):
            self.toastRequested.emit("error", self.translate("reader_paste_failed"))
            return False
        return self.openInputs([str(source)])

    def _cleanup_clipboard(self):
        if self._clipboard_dir:
            self._clipboard_dir.cleanup()
            self._clipboard_dir = None

    @Property(QObject, constant=True)
    def queueModel(self) -> QueueModel:
        return self.queue_model

    @Property(QObject, constant=True)
    def resultModel(self) -> ResultModel:
        return self.result_model

    @Property(str, notify=statusChanged)
    def statusText(self) -> str:
        return self._status

    @Property(int, notify=progressChanged)
    def progress(self) -> int:
        return self._progress

    @Property(int, notify=conversionActivityChanged)
    def completedCount(self) -> int:
        return self._completed_count

    @Property(int, notify=conversionActivityChanged)
    def totalCount(self) -> int:
        return self._total_count

    @Property(bool, notify=conversionActivityChanged)
    def progressIndeterminate(self) -> bool:
        return self._converting and not self._paused

    @Property(bool, notify=convertingChanged)
    def converting(self) -> bool:
        return self._converting

    @Property(bool, notify=pausedChanged)
    def paused(self) -> bool:
        return self._paused

    @Property(bool, notify=queueChanged)
    def hasQueue(self) -> bool:
        return self.queueCount > 0

    @Property(int, notify=queueChanged)
    def queueCount(self) -> int:
        return self.queue_model.rowCount()

    @Property("QVariantMap", notify=queueChanged)
    def queueOptions(self) -> dict[str, bool]:
        """Only offer options that apply to local files in this queue."""
        extensions = {
            os.path.splitext(source)[1].lower()
            for source in self.queue_model.sources()
            if "://" not in source or not is_web_url(source)
        }
        return {
            "reader": PDF_EXTENSION in extensions or not extensions.isdisjoint(IMAGE_EXTENSIONS),
            "pdf": PDF_EXTENSION in extensions,
            "docx": DOCX_EXTENSION in extensions,
            "anydoc": not extensions.isdisjoint(ANYDOC_EXTENSIONS),
            "workbook": ".xlsx" in extensions,
        }

    @Property(int, notify=conversionActivityChanged)
    def pendingCount(self) -> int:
        # In a workspace, every completed input has exactly one result, including errors.
        return max(0, self.queueCount - self.resultCount)

    @Property(str, notify=conversionActivityChanged)
    def activeSource(self) -> str:
        return self._active_source

    @Property(bool, notify=resultsChanged)
    def hasResults(self) -> bool:
        return self.resultCount > 0

    @Property(int, notify=resultsChanged)
    def resultCount(self) -> int:
        return self.result_model.rowCount()

    @Property(int, notify=resultsChanged)
    def successfulResultCount(self) -> int:
        return self.resultCount - self.failedResultCount

    @Property(bool, notify=resultsChanged)
    def hasSuccessfulResults(self) -> bool:
        return self.successfulResultCount > 0

    @Property(bool, notify=resultsChanged)
    def hasUnsavedSuccessfulResults(self) -> bool:
        return bool(self.result_model.unsaved_sources)

    @Property(int, notify=resultsChanged)
    def unsavedCount(self) -> int:
        return len(self.result_model.unsaved_sources)

    @Property(bool, notify=resultsChanged)
    def hasFailedResults(self) -> bool:
        return self.failedResultCount > 0

    @Property(int, notify=resultsChanged)
    def failedResultCount(self) -> int:
        return self.result_model.failed_count

    @Property(QObject, constant=True)
    def filteredResults(self) -> ResultFilter:
        return self.result_filter

    @Property(str, notify=filterChanged)
    def resultQuery(self) -> str:
        return self.result_filter.query

    @Property(bool, notify=filterChanged)
    def failedOnly(self) -> bool:
        return self.result_filter.failed_only

    @Property(int, notify=visibleSelectionChanged)
    def visibleResultIndex(self) -> int:
        return self.result_filter.visible_row(self._selected_result_index)

    @Property(bool, notify=visibleSelectionChanged)
    def hasSuccessfulMatches(self) -> bool:
        if self.failedOnly:
            return False
        if self.result_filter.rowCount() > self.failedResultCount:
            return True
        return any(
            not self.result_filter.index(row, 0).data(ResultModel.FailedRole)
            for row in range(self.result_filter.rowCount())
        )

    @Property(int, notify=exportChanged)
    def exportCount(self) -> int:
        return self.result_model.included_count

    @Property(int, notify=exportChanged)
    def exportWordCount(self) -> int:
        return self.result_model.included_words

    @Property(str, notify=selectedResultChanged)
    def selectedDetail(self) -> str:
        item = self.result_model.item_at(self._selected_result_index)
        if not item:
            return ""
        key, page = item.review_hint
        if key:
            return self.translate(key).format(page=page)
        if self.resultCount != 1 or item.failed:
            return item.source
        if item.outcome.backend == BACKEND_NATIVE and item.source.lower().endswith(".xlsx") and not item.edited:
            return self.translate("workspace_sheet_raw")
        return item.backend_label + " · " + self.translate("qml_word_count").replace(
            "{count}", str(item.word_count)
        )

    @Property(str, notify=selectedResultChanged)
    def selectedName(self) -> str:
        item = self.result_model.item_at(self._selected_result_index)
        return item.name if item else ""

    @Property(str, notify=selectedResultChanged)
    def selectedSource(self) -> str:
        item = self.result_model.item_at(self._selected_result_index)
        return item.source if item else ""

    @Property(bool, notify=selectedResultChanged)
    def selectedEdited(self) -> bool:
        item = self.result_model.item_at(self._selected_result_index)
        return bool(item and item.edited)

    @Property(str, notify=selectedResultChanged)
    def originalMarkdown(self) -> str:
        item = self.result_model.item_at(self._selected_result_index)
        if item and item.original_markdown is not None:
            return item.original_markdown
        return self.selectedMarkdown

    @Property(int, notify=selectedResultChanged)
    def selectedResultIndex(self) -> int:
        return self._selected_result_index

    @Property(str, notify=selectedResultChanged)
    def selectedMarkdown(self) -> str:
        item = self.result_model.item_at(self._selected_result_index)
        return item.outcome.markdown if item else ""

    @Property(bool, notify=selectedResultChanged)
    def selectedResultHasLocalImageAssets(self) -> bool:
        item = self.result_model.item_at(self._selected_result_index)
        return bool(
            item
            and markdown_has_local_image_assets(
                item.outcome.markdown,
                item.outcome.assets,
            )
        )

    @Property(bool, notify=selectedResultChanged)
    def selectedResultFailed(self) -> bool:
        item = self.result_model.item_at(self._selected_result_index)
        return bool(item and item.failed)

    @Property(str, notify=selectedResultChanged)
    def selectedPreviewHtml(self) -> str:
        item = self.result_model.item_at(self.selectedResultIndex)
        if not item or item.failed:
            return ""
        if item.outcome.assets:
            # Files can disappear between reads. Recheck the local allow-list.
            return self.previewMarkdown(item.outcome.markdown)
        key = (item.outcome.markdown, self.darkMode, self.currentLanguage)
        if self._preview_cache and self._preview_cache[0] == key:
            return self._preview_cache[1]
        html = self.previewMarkdown(item.outcome.markdown)
        # Keep a single bounded result for switching between Markdown and preview.
        self._preview_cache = (key, html) if len(html) <= 4_000_000 else None
        return html

    @Slot(str, result=str)
    @Slot(str, str, result=str)
    def previewMarkdown(self, text: str, source: str | None = None) -> str:
        row = self.selectedResultIndex if source is None else self.result_model.row_for(source)
        item = self.result_model.item_at(row)
        if not item or item.failed:
            return ""
        html = self._compact_preview_html(
            render_preview(text, item.outcome.assets, self.translate("workspace_linked_image"))
        )
        link_color = "#88c0d0" if self.darkMode else "#687700"
        html = html.replace('style=" color:#0000ff;"', f'style=" color:{link_color};"')
        return f"<style>{self._preview_css()}</style>{html}"

    @Property(str, notify=previewModeChanged)
    def previewMode(self) -> str:
        return self._preview_mode

    @Property(str, notify=settingsChanged)
    def themeMode(self) -> str:
        return self.settings.get_theme_mode()

    @Property(str, notify=settingsChanged)
    def currentLanguage(self) -> str:
        return self.settings.get_current_language() or DEFAULT_LANG

    @Property(bool, notify=settingsChanged)
    def reduceMotion(self) -> bool:
        return self.settings.get_reduce_motion()

    @Property("QVariant", constant=True)
    def availableLanguageCodes(self) -> list[str]:
        return list(get_available_languages())

    @Property("QVariant", constant=True)
    def availableLanguageLabels(self) -> list[str]:
        return [
            label.replace(" (&S)", "")
            .replace(" (&T)", "")
            .replace("(&S)", "")
            .replace("(&T)", "")
            .replace("&", "")
            for label in get_available_languages().values()
        ]

    @Property(bool, notify=themeChanged)
    def darkMode(self) -> bool:
        mode = self.settings.get_theme_mode()
        if mode == "dark":
            return True
        if mode == "light":
            return False
        app = QGuiApplication.instance()
        if app is None:
            return False
        window_color = app.palette().color(QPalette.ColorRole.Window)
        return window_color.lightness() < 128

    @Property(str, notify=settingsChanged)
    def outputFolder(self) -> str:
        return self.settings.get_default_output_folder()

    @Property(str, notify=saveDefaultsChanged)
    def outputFolderUrl(self) -> str:
        return self._folder_url(self.settings.get_default_output_folder())

    @Property(str, notify=exportChanged)
    def suggestedCombinedOutputUrl(self) -> str:
        output_dir = self.settings.get_default_output_folder()
        if not output_dir:
            return ""

        items = self.result_model.included_items()
        if not items:
            return ""
        stem = source_output_stem(items[0].source) if len(items) == 1 else "converted"
        name = f"{stem}{self.settings.get_default_output_format()}"
        # A suggested name should be portable and must not write a probe file.
        rules = OutputNameRules(fold_case=True, normalize_unicode=True)
        output_path = self._unique_output_path(
            output_dir, name, input_paths=self._input_paths(rules), rules=rules,
        )
        return QUrl.fromLocalFile(output_path).toString()

    @Property(str, notify=exportChanged)
    def suggestedSeparateOutputFolderUrl(self) -> str:
        return self._folder_url(self._dialog_output_dir())

    @Property(bool, notify=exportChanged)
    def canSaveSeparateWithoutDialog(self) -> bool:
        return self._can_save_separate_without_dialog()

    @Property(bool, notify=settingsChanged)
    def saveCombined(self) -> bool:
        return self.settings.get_save_mode()

    @Property(bool, notify=settingsChanged)
    def saveToSourceFolder(self) -> bool:
        return self.settings.get_save_to_source_folder()

    @Property(bool, notify=settingsChanged)
    def updateNotificationsEnabled(self) -> bool:
        return self.settings.get_update_notifications_enabled()

    @Property(int, notify=settingsChanged)
    def batchSize(self) -> int:
        return self.settings.get_batch_size()

    @Property(bool, notify=settingsChanged)
    def ocrEnabled(self) -> bool:
        return self.settings.get_ocr_enabled()

    @Property(bool, notify=settingsChanged)
    def fastPdfConversion(self) -> bool:
        return self.settings.get_fast_pdf_conversion()

    @Property(bool, notify=settingsChanged)
    def anydocDefaultEnabled(self) -> bool:
        return self.settings.get_anydoc_enabled()

    @Property(bool, notify=conversionActivityChanged)
    def anydocForConversion(self) -> bool:
        if self._anydoc_override is not None:
            return self._anydoc_override
        return self.settings.get_anydoc_enabled()

    @Property(bool, notify=settingsChanged)
    def preservePdfImages(self) -> bool:
        return self.settings.get_preserve_pdf_images()

    @Property(bool, notify=settingsChanged)
    def preserveDocxImages(self) -> bool:
        return self.settings.get_preserve_docx_images()

    @Property(str, notify=settingsChanged)
    def ocrProvider(self) -> str:
        return self.settings.get_ocr_provider()

    @Property(bool, notify=settingsChanged)
    def ocrFallbackEnabled(self) -> bool:
        return self.settings.get_ocr_fallback_enabled()

    @Property(str, notify=settingsChanged)
    def ocrFallbackProvider(self) -> str:
        return self.settings.get_ocr_fallback_provider()

    @Property(str, notify=settingsChanged)
    def glmocrMode(self) -> str:
        return self.settings.get_glmocr_mode()

    @Property(str, notify=settingsChanged)
    def glmocrOllamaHost(self) -> str:
        return self.settings.get_glmocr_ollama_host()

    @Property(int, notify=settingsChanged)
    def glmocrOllamaPort(self) -> int:
        return self.settings.get_glmocr_ollama_port()

    @Property(str, notify=settingsChanged)
    def glmocrOllamaModel(self) -> str:
        return self.settings.get_glmocr_ollama_model()

    @Property(str, notify=settingsChanged)
    def glmocrSdkServerUrl(self) -> str:
        return self.settings.get_glmocr_sdk_server_url()

    @Property(str, notify=settingsChanged)
    def httpOcrEndpoint(self) -> str:
        return self.settings.get_http_ocr_endpoint()

    @Property(str, notify=settingsChanged)
    def httpOcrModel(self) -> str:
        return self.settings.get_http_ocr_model()

    @Property(str, notify=settingsChanged)
    def httpOcrApiKeyEnv(self) -> str:
        return self.settings.get_http_ocr_api_key_env()

    @Property(int, notify=settingsChanged)
    def httpOcrTimeoutSeconds(self) -> int:
        return self.settings.get_http_ocr_timeout_seconds()

    @Property(bool, notify=ocrConnectionTestChanged)
    def ocrConnectionTestRunning(self) -> bool:
        return self._ocr_connection_test_running

    @Property("QVariant", constant=True)
    def ocrProviderOptions(self) -> list[dict[str, object]]:
        return [
            {
                "id": provider,
                "label": label,
                "local": provider in LOCAL_PROVIDERS,
            }
            for provider, label in OCR_PROVIDER_LABELS.items()
        ]

    @Property("QVariant", constant=True)
    def ocrPresetActions(self) -> list[dict[str, str]]:
        return [
            {
                "id": "glmocr_ollama",
                "label": "GLM-OCR Ollama",
                "detail": "Use local Ollama at 127.0.0.1:11434 with glm-ocr:latest.",
            },
            {
                "id": "glmocr_sdk_server",
                "label": "GLM-OCR SDK server",
                "detail": "Use the local /glmocr/parse SDK server endpoint.",
            },
            {
                "id": "http_local",
                "label": "HTTP OCR local",
                "detail": "Use a local multipart OCR endpoint at 127.0.0.1:8000.",
            },
        ]

    @Property("QVariant", notify=settingsChanged)
    def ocrSetupActions(self) -> list[dict[str, str]]:
        return self._build_ocr_setup_actions()

    @Property(str, notify=settingsChanged)
    def docintelEndpoint(self) -> str:
        return self.settings.get_docintel_endpoint()

    @Property(str, notify=settingsChanged)
    def ocrLanguages(self) -> str:
        return "eng+deu" if self.useAppTessdata else self.settings.get_ocr_languages()

    @Property(bool, notify=settingsChanged)
    def useAppTessdata(self) -> bool:
        return self.settings.get_use_app_tessdata()

    @Slot(bool)
    def setUseAppTessdata(self, value: bool) -> None:
        self.settings.set_use_app_tessdata(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Property(str, notify=settingsChanged)
    def tesseractPath(self) -> str:
        return self.settings.get_tesseract_path()

    @Property(bool, notify=updateNotificationChanged)
    def hasUpdateNotification(self) -> bool:
        return bool(self._available_update_version)

    @Property(str, notify=updateNotificationChanged)
    def availableUpdateVersion(self) -> str:
        return self._available_update_version

    @Property(str, notify=updateNotificationChanged)
    def availableReleaseUrl(self) -> str:
        return self._available_release_url

    @Property(str, notify=updateNotificationChanged)
    def availableReleaseNotes(self) -> str:
        return self._available_release_notes

    @Property("QVariant", notify=updateNotificationChanged)
    def availableReleaseAssets(self) -> list[dict[str, object]]:
        return self._available_release_assets

    @Property("QVariant", notify=updateNotificationChanged)
    def preferredReleaseAsset(self) -> dict[str, object]:
        return self._preferred_release_asset

    @Property("QVariant", notify=updateNotificationChanged)
    def preferredReleaseAssetPreflightItems(self) -> list[dict[str, str]]:
        return self._build_preferred_release_asset_preflight_items()

    @Property(bool, notify=updateNotificationChanged)
    def canInstallPreferredUpdate(self) -> bool:
        return bool(
            self._preferred_release_asset.get("installSupported")
            and not self._update_install_running
        )

    @Property(bool, notify=updateInstallChanged)
    def updateInstallRunning(self) -> bool:
        return self._update_install_running

    @Property(int, notify=updateInstallChanged)
    def updateInstallProgress(self) -> int:
        return self._update_install_progress

    @Property(str, notify=updateInstallChanged)
    def updateInstallStatus(self) -> str:
        return self._update_install_status

    @Property(bool, notify=updateInstallChanged)
    def hasLastPackagedUpdateResult(self) -> bool:
        return bool(self._last_packaged_update_result)

    @Property(str, notify=updateInstallChanged)
    def lastPackagedUpdateResult(self) -> str:
        return self._last_packaged_update_result

    @Property(bool, notify=updateInstallChanged)
    def hasLastPackagedUpdateBackupPath(self) -> bool:
        return bool(self.lastPackagedUpdateBackupPath)

    @Property(str, notify=updateInstallChanged)
    def lastPackagedUpdateBackupPath(self) -> str:
        return self._packaged_update_result_field("Backup")

    @Property("QVariant", notify=diagnosticsChanged)
    def diagnosticReadinessItems(self) -> list[dict[str, str]]:
        return self._build_diagnostic_readiness_items()

    @Property(str, constant=True)
    def sourceUpdateCommand(self) -> str:
        return build_source_update_command()

    @Property(bool, notify=sourceUpdateChanged)
    def canRunSourceUpdate(self) -> bool:
        return bool(
            self.sourceUpdateCommand
            and not self._source_update_running
            and not self._source_update_needs_restart()
            and not self._update_install_running
        )

    @Property(bool, notify=sourceUpdateChanged)
    def sourceUpdateNeedsRestart(self) -> bool:
        return self._source_update_needs_restart()

    @Property(bool, notify=sourceUpdateChanged)
    def sourceUpdateRunning(self) -> bool:
        return self._source_update_running

    @Property(int, notify=sourceUpdateChanged)
    def sourceUpdateProgress(self) -> int:
        return self._source_update_progress

    @Property(str, notify=sourceUpdateChanged)
    def sourceUpdateStatus(self) -> str:
        return self._source_update_status

    @Slot("QVariant", result=bool)
    def addFiles(self, values: Any) -> bool:
        if self._queue_change_locked():
            return False
        sources = [path for path in self._paths_from_variant(values) if path]
        existing_urls = self._queued_urls()
        new_urls = {
            source
            for source in sources
            if is_web_url(source) and source not in existing_urls
        }
        if len(existing_urls) + len(new_urls) > BATCH_URL_LIMIT:
            self._show_batch_url_overflow(
                len(existing_urls) + len(new_urls) - BATCH_URL_LIMIT,
                BATCH_URL_LIMIT,
            )
            return False
        return self._add_files_to_queue(sources)

    @Slot("QVariant", result=bool)
    def addFolders(self, values: Any) -> bool:
        """Queue every supported input below the selected folders.

        A folder behaves like ``folder/*``: nested subfolders are included and
        hidden or well-known project directories are ignored.
        """
        if self._queue_change_locked():
            return False
        sources: list[str] = []
        folder_roots: dict[str, str] = {}
        skipped = 0
        for folder in self._paths_from_variant(values):
            if not folder:
                continue
            if is_web_url(folder) or not Path(folder).is_dir():
                skipped += 1
                continue
            folder_files, folder_skipped = collect_folder_files(
                folder,
                supported_extensions=FOLDER_INPUT_EXTENSIONS,
            )
            sources.extend(folder_files)
            skipped += folder_skipped
            for source in folder_files:
                folder_roots.setdefault(source, folder)
        return self._queue_expanded_sources(sources, folder_roots, skipped)

    @Slot("QVariant", result=bool)
    def addDroppedInputs(self, values: Any) -> bool:
        """Queue dropped paths, expanding directories like the folder picker.

        Mixed drops are supported: files and URLs queue directly while
        directories are expanded into their supported files.
        """
        if self._queue_change_locked():
            return False
        sources: list[str] = []
        folder_roots: dict[str, str] = {}
        skipped = 0
        for path in self._paths_from_variant(values):
            if not path:
                continue
            if is_web_url(path):
                sources.append(path)
                continue
            if Path(path).is_dir():
                folder_files, folder_skipped = collect_folder_files(
                    path,
                    supported_extensions=FOLDER_INPUT_EXTENSIONS,
                )
                sources.extend(folder_files)
                skipped += folder_skipped
                for source in folder_files:
                    folder_roots.setdefault(source, path)
                continue
            sources.append(path)
        return self._queue_expanded_sources(sources, folder_roots, skipped)

    def _queue_expanded_sources(
        self,
        sources: list[str],
        folder_roots: dict[str, str],
        skipped: int,
    ) -> bool:
        unique_sources = list(dict.fromkeys(sources))
        if not unique_sources:
            self.toastRequested.emit(
                "error",
                self.translate("qml_folder_input_empty").replace("{count}", str(skipped)),
            )
            return False

        existing_urls = self._queued_urls()
        new_urls = {
            source
            for source in unique_sources
            if is_web_url(source) and source not in existing_urls
        }
        if len(existing_urls) + len(new_urls) > BATCH_URL_LIMIT:
            self._show_batch_url_overflow(
                len(existing_urls) + len(new_urls) - BATCH_URL_LIMIT,
                BATCH_URL_LIMIT,
            )
            return False

        return self._add_files_to_queue(unique_sources, folder_roots=folder_roots)

    def _add_files_to_queue(
        self,
        sources: list[str],
        *,
        folder_roots: dict[str, str] | None = None,
    ) -> bool:
        first_row = self.queueCount
        sources = list(dict.fromkeys(source for source in sources if source))
        if not sources:
            return False
        sources = [source for source in sources if not self.queue_model.contains(source)]
        if not sources:
            self.toastRequested.emit("error", self.translate("workspace_duplicate"))
            return False
        folder_labels: dict[str, str] = {}
        for source, folder_root in (folder_roots or {}).items():
            if self.queue_model.contains(source):
                continue
            self._folder_inputs[source] = folder_root
            folder_labels[source] = self._source_display_label(source)
        added = self.queue_model.add_sources(sources, display_names=folder_labels)
        if not added:
            return False
        self._set_status(f"Added {added} input{'s' if added != 1 else ''}")
        self.queueChanged.emit()
        self.inputsAdded.emit(first_row)
        for source in sources:
            if is_web_url(source):
                self.urlQueued.emit(source)
        return True

    def _source_display_label(self, source: str) -> str:
        """Label a queued input, showing the picked folder for folder inputs."""
        return source_relative_label(source, self._folder_inputs.get(source, ""))

    @Slot(str, result=bool)
    def addUrl(self, value: str) -> bool:
        url = value.strip()
        if not is_web_url(url):
            self.toastRequested.emit("error", "Enter a valid http:// or https:// URL.")
            return False
        parsed = parse_batch_urls(url, self._queued_urls())
        if parsed.overflow_count:
            self._show_batch_url_overflow(parsed.overflow_count, parsed.limit)
            return False
        return self.addFiles([url])

    @Slot(str, result=bool)
    def addBatchUrls(self, text: str) -> bool:
        if self._queue_change_locked():
            return False
        if not any(line.strip() for line in text.splitlines()):
            self.toastRequested.emit("error", self.translate("qml_url_import_empty"))
            return False

        parsed = parse_batch_urls(text, self._queued_urls())
        if not self._report_batch_url_parse_error(parsed):
            return False

        if parsed.urls:
            self._add_files_to_queue(list(parsed.urls))
        message = self.translate("qml_url_import_summary")
        message = message.replace("{added}", str(parsed.added_count))
        message = message.replace("{skipped}", str(parsed.skipped_count))
        self.toastRequested.emit("success", message)
        self.batchUrlsQueued.emit()
        return True

    @Slot("QVariant", result=bool)
    def importBatchUrlText(self, file_url: Any) -> bool:
        path = Path(self._path_from_url(file_url))
        if path.suffix.lower() != ".txt":
            self.toastRequested.emit("error", self.translate("qml_url_import_txt_only"))
            return False
        try:
            text = decode_batch_url_file(path.read_bytes())
        except UnicodeDecodeError:
            self.toastRequested.emit(
                "error",
                self.translate("qml_url_import_decode_error"),
            )
            return False
        except OSError as exc:
            message = self.translate("qml_url_import_read_error").replace(
                "{error}", str(exc)
            )
            self.toastRequested.emit("error", message)
            return False
        self.batchUrlTextLoaded.emit(text)
        return True

    def _report_batch_url_parse_error(self, parsed: BatchUrlParseResult) -> bool:
        if parsed.invalid_line_numbers:
            lines = ", ".join(str(line) for line in parsed.invalid_line_numbers)
            message = self.translate("qml_url_import_invalid_lines").replace(
                "{lines}", lines
            )
            self.toastRequested.emit("error", message)
            return False
        if parsed.overflow_count:
            self._show_batch_url_overflow(parsed.overflow_count, parsed.limit)
            return False
        return True

    def _show_batch_url_overflow(self, overflow_count: int, limit: int) -> None:
        message = self.translate("qml_url_import_overflow")
        message = message.replace("{limit}", str(limit))
        message = message.replace("{overflow}", str(overflow_count))
        self.toastRequested.emit("error", message)

    def _queued_urls(self) -> list[str]:
        return [source for source in self.queue_model.sources() if is_web_url(source)]

    @Slot(int)
    def removeQueued(self, row: int) -> None:
        if self._queue_change_locked():
            return
        if not 0 <= row < self.queue_model.rowCount():
            return
        source = self.queue_model.sources()[row]
        if source in self.result_model.unsaved_sources:
            if self._pending_result_discard is None:
                self._pending_result_discard = lambda: self._remove_queued(source)
                self.discardInputRequested.emit(self._source_display_label(source))
            return
        self._remove_queued(source)

    def _remove_queued(self, source: str) -> None:
        sources = self.queue_model.sources()
        if source not in sources:
            return
        self.queue_model.remove(sources.index(source))
        self._folder_inputs.pop(source, None)
        if self.result_model.row_for(source) >= 0:
            previous = self.selectedSource
            self.result_model.remove_sources({source})
            if not self.hasResults:
                self._clear_results()
            else:
                self._selected_result_index = self.result_model.row_for(previous)
                self._sync_review_selection(refresh=True)
                self.resultsChanged.emit()
        self.queueChanged.emit()

    @Slot()
    def clearQueue(self) -> None:
        if self._queue_change_locked():
            return
        if self._request_result_discard(self.translate("workspace_action_clear"), self._clear_queue):
            return
        self._clear_queue()

    def _clear_queue(self) -> None:
        self.queue_model.clear()
        self._cleanup_clipboard()
        self._folder_inputs.clear()
        self._reset_anydoc_conversion_override()
        self._clear_results()
        self.queueChanged.emit()
        self._set_status("Queue cleared")

    @Slot()
    def clearResults(self) -> None:
        self.backToQueue()

    @Slot()
    def backToQueue(self) -> None:
        if self._queue_change_locked():
            return
        if self._request_result_discard(self.translate("workspace_action_reset"), self._clear_results):
            return
        self._clear_results()

    @Slot()
    def startNew(self) -> None:
        if self._queue_change_locked():
            return
        if self._request_result_discard(self.translate("workspace_action_start"), self._clear_queue):
            return
        self._clear_queue()

    @Slot()
    def discardPendingResults(self) -> None:
        action = self._pending_result_discard
        self._pending_result_discard = None
        if action is not None:
            action()

    @Slot()
    def cancelPendingResultDiscard(self) -> None:
        self._pending_result_discard = None
        self._cleanup_pending_update_helper()

    def _clear_results(self) -> None:
        self._preview_cache = None
        self.result_model.clear()
        self._reported_sources.clear()
        self.result_filter.set_filter("", False)
        self.filterChanged.emit()
        self._selected_result_index = -1
        self._progress = 0
        self._completed_count = 0
        self._total_count = 0
        self._active_source = ""
        self._cleanup_temp_assets()
        self.resultsChanged.emit()
        self.selectedResultChanged.emit()
        self.progressChanged.emit()
        self.conversionActivityChanged.emit()
        self.saveDefaultsChanged.emit()

    @Slot()
    def retryFailedResults(self) -> None:
        if self._queue_change_locked():
            return
        failed_sources = [item.source for item in self._failed_result_items()]
        if not failed_sources:
            self.toastRequested.emit("error", "No failed conversions to retry.")
            return
        if not self._preflight_conversion(failed_sources):
            return
        # Keep failed rows in place until their replacements arrive. Stopping a
        # retry leaves unattempted errors available without touching other inputs.
        count = len(failed_sources)
        self.toastRequested.emit(
            "success",
            self.translate("workspace_retry_one" if count == 1 else "workspace_retry_many")
            .replace("{count}", str(count)),
        )
        self._start_conversion(sources=failed_sources)

    @Slot()
    def convert(self) -> None:
        if self._converting:
            return
        sources = self.queue_model.pending_sources()
        if not sources:
            self.toastRequested.emit("error", self.translate("workspace_nothing_pending"))
            return
        if self._preflight_conversion(sources):
            self._start_conversion(sources=sources)

    def _start_conversion(self, *, sources: list[str]) -> None:
        self._reported_sources.clear()
        self._cancel_requested = False
        self._completed_count = 0
        self._total_count = len(sources)
        self._active_source = ""
        self.worker = ConversionWorker(
            files=sources,
            options=self._build_conversion_options(),
        )
        self.worker.itemStarted.connect(self._handle_item_started)
        self.worker.pageStarted.connect(self._handle_page_started)
        self.worker.progress.connect(self._handle_progress)
        self.worker.itemFinished.connect(self._handle_item_finished)
        self.worker.finished.connect(self._handle_finished)
        self.worker.error.connect(lambda message: self.toastRequested.emit("error", message))
        self.worker.start()
        self._converting = True
        self._paused = False
        self._progress = 0
        self._set_status(self.translate("workspace_starting"))
        self.convertingChanged.emit()
        self.pausedChanged.emit()
        self.progressChanged.emit()
        self.conversionActivityChanged.emit()

    @Slot()
    def togglePause(self) -> None:
        if not self.worker or not self._converting:
            return
        self._paused = not self._paused
        self.worker.is_paused = self._paused
        self._set_status(self.translate("workspace_paused" if self._paused else "qml_converting"))
        self.pausedChanged.emit()
        self.conversionActivityChanged.emit()

    @Property(bool, notify=convertingChanged)
    def canInterruptReader(self) -> bool:
        options = getattr(self.worker, "options", None)
        return bool(options and options.ocr_enabled
                    and options.normalized_ocr_provider in LOCAL_PROVIDERS)

    @Slot()
    def cancel(self) -> None:
        if not self.worker or not self._converting:
            return
        self._cancel_requested = True
        self.worker.is_cancelled = True
        if self.canInterruptReader and isinstance(self.worker, QThread):
            self.worker.requestInterruption()
        self.worker.is_paused = False
        if self._paused:
            self._paused = False
            self.pausedChanged.emit()
        self._set_status(self.translate("workspace_cancelling"))

    @Slot(int)
    def selectResult(self, row: int) -> None:
        if row == self._selected_result_index or self.result_model.item_at(row) is None:
            return
        self._selected_result_index = row
        self.selectedResultChanged.emit()

    @Slot(int)
    def selectVisibleResult(self, row: int) -> None:
        self.selectResult(self.result_filter.source_row(row))

    def _sync_review_selection(self, *, refresh: bool = False) -> None:
        row = self._selected_result_index
        if self.failedOnly and not self.hasFailedResults:
            self.result_filter.set_filter(self.resultQuery, False)
            self.filterChanged.emit()
        if self.result_filter.visible_row(row) < 0:
            row = self.result_filter.source_row(0)
        if row != self._selected_result_index or refresh:
            self._selected_result_index = row
            self.selectedResultChanged.emit()

    @Slot(str)
    def setResultQuery(self, query: str) -> None:
        if query != self.resultQuery:
            self.result_filter.set_filter(query, self.failedOnly)
            self._sync_review_selection()
            self.filterChanged.emit()

    @Slot(bool)
    def setFailedOnly(self, failed_only: bool) -> None:
        if failed_only != self.failedOnly:
            self.result_filter.set_filter(self.resultQuery, failed_only)
            self._sync_review_selection()
            self.filterChanged.emit()

    @Slot(int, bool)
    def setResultIncluded(self, row: int, included: bool) -> None:
        self.result_model.set_included(row, included)

    @Slot(bool)
    def includeAllResults(self, include: bool) -> None:
        self.result_model.include_sources(None if include else set())

    @Slot()
    def includeUnsaved(self) -> None:
        if self.hasUnsavedSuccessfulResults:
            self.result_model.include_sources(self.result_model.unsaved_sources)

    @Slot()
    def includeOnlyMatches(self) -> None:
        if not self.hasSuccessfulMatches:
            return
        visible = self.result_filter
        sources = {
            visible.index(row, 0).data(ResultModel.SourceRole)
            for row in range(visible.rowCount())
        }
        self.result_model.include_sources(sources)

    @Slot(str, str, result=bool)
    @Slot(str, str, str, result=bool)
    def applyMarkdownEdit(self, source: str, markdown: str, expected: str | None = None) -> bool:
        # A search can move the selection while the editor is open. Only apply
        # a draft to the same source and version that the user started with.
        row = self.result_model.row_for(source)
        item = self.result_model.item_at(row)
        if (
            not item or item.failed
            or (expected is None and source != self.selectedSource)
            or (expected is not None and expected != item.outcome.markdown)
        ):
            self.toastRequested.emit("error", self.translate("workspace_edit_changed"))
            return False
        if self.result_model.edit_markdown(row, markdown):
            self._sync_review_selection(refresh=row == self.selectedResultIndex)
            self.resultsChanged.emit()
        return True

    @Slot(str)
    def setPreviewMode(self, mode: str) -> None:
        normalized = mode if mode in {"rendered", "raw"} else "rendered"
        if normalized == self._preview_mode:
            return
        self._preview_mode = normalized
        self.previewModeChanged.emit()

    @Slot()
    def copySelectedMarkdown(self) -> None:
        self._copy_markdown(self.result_model.item_at(self.selectedResultIndex), include_images=True)

    @Slot()
    def copySelectedMarkdownText(self) -> None:
        self._copy_markdown(self.result_model.item_at(self.selectedResultIndex), include_images=False)

    def _copy_markdown(self, item: ResultItem | None, *, include_images: bool) -> None:
        if not item or not item.outcome.markdown.strip():
            self.toastRequested.emit("error", self.translate("workspace_empty_markdown"))
            return
        text = item.outcome.markdown
        # Indentation can be a code block and trailing spaces can be a hard break.
        # Copy the same Markdown as the selection and file exporters.
        if item.failed:
            QGuiApplication.clipboard().setText(text)
            self.toastRequested.emit("success", self.translate("workspace_copied_details"))
            return
        has_local_images = markdown_has_local_image_assets(
            text,
            item.outcome.assets,
        )
        try:
            if include_images:
                copied_text = prepare_markdown_for_clipboard(text, item.outcome.assets)
                message = (
                    self.translate("workspace_copied_images")
                    if has_local_images
                    else self.translate("workspace_copied_one")
                )
            else:
                copied_text = prepare_markdown_text_for_clipboard(
                    text,
                    item.outcome.assets,
                )
                message = self.translate("workspace_copied_text")
        except (OSError, ValueError) as exc:
            self.toastRequested.emit("error", self.translate("workspace_copy_failed").format(error=exc))
            return

        QGuiApplication.clipboard().setText(copied_text)
        self.toastRequested.emit("success", message)

    @Slot(result=bool)
    def selectionHasImages(self) -> bool:
        return any(
            markdown_has_local_image_assets(item.outcome.markdown, item.export_assets)
            for item in self.result_model.included_items()
        )

    @staticmethod
    def _export_documents(items: list[ResultItem]) -> list[MarkdownSaveInput]:
        # Keep headings useful outside the app without including local absolute
        # paths. Number repeated labels in the original document order.
        used: set[str] = set()
        documents = []
        for item in items:
            label = " ".join(item.name.splitlines())
            unique = label
            number = 2
            while unique in used:
                unique = f"{label} ({number})"
                number += 1
            used.add(unique)
            documents.append(MarkdownSaveInput(
                source=unique,
                markdown=item.outcome.markdown,
                assets=item.export_assets,
            ))
        return documents

    @Slot(result="QStringList")
    def exportSources(self) -> list[str]:
        """Snapshot the checked inputs before opening a modal export dialog."""
        return [item.source for item in self.result_model.included_items()]

    @Slot(bool)
    @Slot(bool, "QStringList")
    def copyIncludedMarkdown(self, include_images: bool, sources: list[str] | None = None) -> None:
        items = self._items_for_export(sources)
        if not items:
            return
        if len(items) == 1:
            self._copy_markdown(items[0], include_images=include_images)
            return
        prepare = (
            prepare_markdown_for_clipboard
            if include_images else prepare_markdown_text_for_clipboard
        )
        parts = []
        try:
            for document in self._export_documents(items):
                text = prepare(document.markdown, document.assets)
                parts.append(f"## {document.source}\n\n{text}")
        except (OSError, ValueError) as exc:
            self.toastRequested.emit("error", self.translate("workspace_copy_failed").format(error=exc))
            return
        # Replace the clipboard only after all referenced images have loaded.
        text = "\n\n".join(parts)
        QGuiApplication.clipboard().setText(text)
        self.toastRequested.emit(
            "success",
            self.translate("workspace_copied").replace("{count}", str(len(items))),
        )

    def _items_for_export(self, sources: list[str] | None = None) -> list[ResultItem]:
        if sources is None:
            items = self.result_model.included_items()
        else:
            # Later completions can join the live selection while a picker is open.
            requested = set(sources)
            items = [
                item for item in self.result_model.items()
                if item.source in requested and not item.failed
            ]
        if not self.hasResults:
            self.notifyNoOutputToSave()
        elif not self.hasSuccessfulResults:
            self.notifyNoSuccessfulOutputToSave()
        elif not items:
            self.toastRequested.emit("error", self.translate("workspace_select_first"))
        return items

    @Slot()
    def notifyNoOutputToSave(self) -> None:
        self.toastRequested.emit("error", self.translate("workspace_no_output"))

    @Slot()
    def notifyNoSuccessfulOutputToSave(self) -> None:
        self.toastRequested.emit("error", self.translate("workspace_no_success"))

    @Slot("QVariant")
    @Slot("QVariant", "QStringList")
    def saveCombinedOutput(self, file_url: Any, sources: list[str] | None = None) -> None:
        output_path = self._path_from_url(file_url)
        if not output_path:
            return
        if not output_path.lower().endswith(".md"):
            output_path = f"{output_path}.md"

        items = self._items_for_export(sources)
        if not items:
            return

        try:
            destination = Path(os.path.realpath(output_path))
            destination.parent.mkdir(exist_ok=True, parents=True)
            rules = OutputNameRules.for_folder(destination.parent)
            key = rules.key(destination)
            inputs = self._input_paths(rules)
            if key in inputs or self._aliases_existing_input(destination):
                self.toastRequested.emit("error", self.translate("workspace_protect_input"))
                return
            if len(items) == 1:
                item = items[0]
                prepared_output = prepare_markdown_for_separate_save_transaction(
                    item.outcome.markdown, item.export_assets, output_path,
                )
            else:
                prepared_output = prepare_combined_markdown_for_save_transaction(
                    self._export_documents(items),
                    output_path,
                    source_heading_template="## {source}\n",
                )
            self._save_prepared_markdown(output_path, prepared_output)
            self._record_exports({key: {item.source for item in items}})
            self.settings.set_recent_outputs(
                self.file_manager.update_recent_list(
                    output_path,
                    self.settings.get_recent_outputs(),
                )
            )
            self.toastRequested.emit(
                "success", self.translate("workspace_save_output").format(name=Path(output_path).name)
            )
        except Exception as exc:
            AppLogger.error(f"Failed saving combined output: {exc}")
            self.toastRequested.emit("error", self.translate("workspace_save_failed").format(error=exc))

    @Slot("QVariant")
    @Slot("QVariant", "QStringList")
    def saveSeparateOutputs(self, folder_url: Any, sources: list[str] | None = None) -> None:
        fallback_dir = self._path_from_url(folder_url)
        items = self._items_for_export(sources)
        if not items:
            return

        if not fallback_dir and not self._can_save_separate_without_dialog(items):
            self.toastRequested.emit("error", self.translate("workspace_choose_output"))
            return

        self._write_separate_results(items, fallback_dir, use_source_folder=True)

    @Slot("QVariant")
    @Slot("QVariant", "QStringList")
    def saveAllResultsToFolder(self, folder_url: Any, sources: list[str] | None = None) -> None:
        """Save each checked result as a separate file inside one chosen folder.

        Unlike the source-folder save mode, this keeps a whole folder conversion
        together in a single destination, names each file after its source, and
        resolves repeated filenames within the batch.
        """
        output_dir = self._path_from_url(folder_url)
        items = self._items_for_export(sources)
        if not items:
            return
        if not output_dir:
            self.toastRequested.emit("error", self.translate("workspace_choose_folder"))
            return

        self._write_separate_results(items, output_dir, use_source_folder=False)

    def _write_separate_results(
        self,
        items: list[ResultItem],
        fallback_dir: str,
        *,
        use_source_folder: bool,
    ) -> None:
        first_error = ""
        saved_outputs: dict[str, set[str]] = {}
        # Names are reserved per destination folder so two inputs in the same
        # folder never overwrite each other, while identical names in different
        # source folders keep their plain name.
        reserved_names_by_dir: dict[str, set[str]] = {}
        folder_rules: dict[str, OutputNameRules] = {}
        inputs_by_rules: dict[OutputNameRules, set[str]] = {}

        for item in items:
            output_path = item.source
            try:
                output_dir = (
                    self._separate_output_dir(fallback_dir, item.source)
                    if use_source_folder
                    else fallback_dir
                )
                if not output_dir:
                    raise OSError("No output folder available")
                if output_dir not in folder_rules:
                    folder = Path(output_dir)
                    folder.mkdir(parents=True, exist_ok=True)
                    folder_rules[output_dir] = OutputNameRules.for_folder(folder)
                rules = folder_rules[output_dir]
                if rules not in inputs_by_rules:
                    inputs_by_rules[rules] = self._input_paths(rules)
                reserved_names = reserved_names_by_dir.setdefault(output_dir, set())
                output_path = self._unique_output_path(
                    output_dir,
                    item.source,
                    reserved_names=reserved_names,
                    input_paths=inputs_by_rules[rules],
                    rules=rules,
                )
                reserved_names.add(Path(output_path).name.lower())
                key = rules.key(output_path)
                prepared_output = prepare_markdown_for_separate_save_transaction(
                    item.outcome.markdown,
                    item.export_assets,
                    output_path,
                )
                self._save_prepared_markdown(output_path, prepared_output)
                saved_outputs[key] = {item.source}
            except Exception as exc:
                AppLogger.error(f"Failed saving {output_path}: {exc}")
                if not first_error:
                    first_error = self.translate("workspace_save_item_error").format(
                        name=item.name, error=exc,
                    )

        count = len(saved_outputs)
        if saved_outputs:
            self._record_exports(saved_outputs)
        if first_error:
            if len(items) > 1:
                summary = self.translate("workspace_save_incomplete").format(
                    saved=count, total=len(items)
                )
                first_error = f"{summary}\n{first_error}"
            self.toastRequested.emit("error", first_error)
        else:
            self.toastRequested.emit(
                "success",
                self.translate("workspace_saved_one" if count == 1 else "workspace_saved_many")
                .format(count=count),
            )

    @Slot("QVariant")
    def setOutputFolderFromUrl(self, folder_url: Any) -> None:
        output_dir = self._path_from_url(folder_url)
        if output_dir:
            self.setOutputFolder(output_dir)

    @Slot(str)
    def setOutputFolder(self, folder: str) -> None:
        self.settings.set_default_output_folder(folder)
        self.settingsChanged.emit()
        self.saveDefaultsChanged.emit()

    @Slot(str)
    def setThemeMode(self, mode: str) -> None:
        self.settings.set_theme_mode(mode)
        self.settingsChanged.emit()
        self.themeChanged.emit()
        if self._selected_result_index >= 0:
            self.selectedResultChanged.emit()

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        if language not in get_available_languages():
            return
        if language == self.currentLanguage:
            return
        self.settings.set_current_language(language)
        self.settingsChanged.emit()
        if self.hasResults:
            self.selectedResultChanged.emit()

    @Slot(bool)
    def setSaveCombined(self, enabled: bool) -> None:
        self.settings.set_save_mode(enabled)
        self.settingsChanged.emit()

    @Slot(bool)
    def setSaveToSourceFolder(self, enabled: bool) -> None:
        self.settings.set_save_to_source_folder(enabled)
        self.settingsChanged.emit()
        self.saveDefaultsChanged.emit()

    @Slot(bool)
    def setReduceMotion(self, enabled: bool) -> None:
        self.settings.set_reduce_motion(enabled)
        self.settingsChanged.emit()

    @Slot(int)
    def setBatchSize(self, value: int) -> None:
        self.settings.set_batch_size(value)
        self.settingsChanged.emit()

    @Slot(bool)
    def setOcrEnabled(self, enabled: bool) -> None:
        self.settings.set_ocr_enabled(enabled)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(bool)
    def setFastPdfConversion(self, enabled: bool) -> None:
        self.settings.set_fast_pdf_conversion(enabled)
        self.settingsChanged.emit()

    @Slot(bool)
    def setAnydocDefaultEnabled(self, enabled: bool) -> None:
        self.settings.set_anydoc_enabled(enabled)
        self.settingsChanged.emit()
        if self._anydoc_override is None:
            self.conversionActivityChanged.emit()

    @Slot(bool)
    def setAnydocForConversion(self, enabled: bool) -> None:
        self._anydoc_override = bool(enabled)
        self.settingsChanged.emit()
        self.conversionActivityChanged.emit()

    @Slot(bool)
    def setPreservePdfImages(self, enabled: bool) -> None:
        self.settings.set_preserve_pdf_images(enabled)
        self.settingsChanged.emit()

    @Slot(bool)
    def setPreserveDocxImages(self, enabled: bool) -> None:
        self.settings.set_preserve_docx_images(enabled)
        self.settingsChanged.emit()

    @Slot(str)
    def setOcrProvider(self, provider: str) -> None:
        self.settings.set_ocr_provider(provider)
        ocr_provider = self.settings.get_ocr_provider()
        fallback_provider = self.settings.get_ocr_fallback_provider()
        if (
            ocr_provider in (*LOCAL_PROVIDERS, OCR_PROVIDER_AZURE_TESSERACT)
            or fallback_provider == ocr_provider
        ):
            self.settings.set_ocr_fallback_provider(OCR_PROVIDER_NONE)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(bool)
    def setOcrFallbackEnabled(self, enabled: bool) -> None:
        self.settings.set_ocr_fallback_enabled(enabled)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setOcrFallbackProvider(self, provider: str) -> None:
        self.settings.set_ocr_fallback_provider(provider)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setGlmocrMode(self, mode: str) -> None:
        self.settings.set_glmocr_mode(mode)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setGlmocrOllamaHost(self, value: str) -> None:
        self.settings.set_glmocr_ollama_host(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(int)
    def setGlmocrOllamaPort(self, value: int) -> None:
        self.settings.set_glmocr_ollama_port(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setGlmocrOllamaModel(self, value: str) -> None:
        self.settings.set_glmocr_ollama_model(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setGlmocrSdkServerUrl(self, value: str) -> None:
        self.settings.set_glmocr_sdk_server_url(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setHttpOcrEndpoint(self, value: str) -> None:
        self.settings.set_http_ocr_endpoint(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setHttpOcrModel(self, value: str) -> None:
        self.settings.set_http_ocr_model(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setHttpOcrApiKeyEnv(self, value: str) -> None:
        self.settings.set_http_ocr_api_key_env(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(int)
    def setHttpOcrTimeoutSeconds(self, value: int) -> None:
        self.settings.set_http_ocr_timeout_seconds(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setDocintelEndpoint(self, value: str) -> None:
        self.settings.set_docintel_endpoint(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setOcrLanguages(self, value: str) -> None:
        self.settings.set_ocr_languages(value)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setTesseractPath(self, value: str) -> None:
        self.settings.set_tesseract_path(QDir.toNativeSeparators(self._path_from_url(value)))
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def applyOcrPreset(self, preset_id: str) -> None:
        if preset_id == "glmocr_ollama":
            self.settings.set_ocr_enabled(True)
            self.settings.set_ocr_provider(OCR_PROVIDER_GLMOCR)
            self.settings.set_ocr_fallback_provider(OCR_PROVIDER_NONE)
            self.settings.set_glmocr_mode(GLMOCR_MODE_OLLAMA)
            self.settings.set_glmocr_ollama_host(DEFAULT_GLMOCR_OLLAMA_HOST)
            self.settings.set_glmocr_ollama_port(DEFAULT_GLMOCR_OLLAMA_PORT)
            self.settings.set_glmocr_ollama_model(DEFAULT_GLMOCR_OLLAMA_MODEL)
            message = "GLM-OCR Ollama preset applied. Run Test connection next."
        elif preset_id == "glmocr_sdk_server":
            self.settings.set_ocr_enabled(True)
            self.settings.set_ocr_provider(OCR_PROVIDER_GLMOCR)
            self.settings.set_ocr_fallback_provider(OCR_PROVIDER_NONE)
            self.settings.set_glmocr_mode(GLMOCR_MODE_SDK_SERVER)
            self.settings.set_glmocr_sdk_server_url(DEFAULT_GLMOCR_SDK_SERVER_URL)
            message = "GLM-OCR SDK server preset applied. Run Test connection next."
        elif preset_id == "http_local":
            self.settings.set_ocr_enabled(True)
            self.settings.set_ocr_provider(OCR_PROVIDER_HTTP)
            self.settings.set_ocr_fallback_provider(OCR_PROVIDER_NONE)
            self.settings.set_http_ocr_endpoint(_DEFAULT_HTTP_OCR_ENDPOINT)
            self.settings.set_http_ocr_model("")
            self.settings.set_http_ocr_api_key_env(DEFAULT_HTTP_OCR_API_KEY_ENV)
            self.settings.set_http_ocr_timeout_seconds(DEFAULT_HTTP_OCR_TIMEOUT_SECONDS)
            message = "HTTP OCR local preset applied. Run Test connection next."
        else:
            self.toastRequested.emit("error", "Unknown OCR preset.")
            return

        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit("success", message)

    @Slot()
    def validateOcrSetup(self) -> None:
        result = validate_ocr_setup(self._build_ocr_validation_options())
        self.ocrCheckFinished.emit("success" if result.ok else "error", result.message)

    @Slot()
    def testOcrConnection(self) -> None:
        if self._ocr_connection_test_running:
            self.ocrCheckFinished.emit("success", "OCR connection test already running.")
            return

        tester = self._create_ocr_connection_tester(
            self._build_ocr_validation_options()
        )
        self._ocr_connection_tester = tester
        self._ocr_connection_test_running = True
        self.ocrConnectionTestChanged.emit()
        tester.connectionSucceeded.connect(self._on_ocr_connection_succeeded)
        tester.connectionFailed.connect(self._on_ocr_connection_failed)
        tester.finished.connect(
            lambda tester=tester: self._clear_ocr_connection_tester(tester)
        )
        tester.finished.connect(tester.deleteLater)
        tester.start()

    @Slot(str, str, str)
    def runOcrSetupAction(self, action: str, value: str, label: str) -> None:
        if action == "open":
            self.openExternalUrl(value)
            return
        if action == "copy":
            QGuiApplication.clipboard().setText(value)
            self.toastRequested.emit("success", f"{label} copied.")
            return
        self.toastRequested.emit("error", "Unknown OCR setup action.")

    @Slot()
    def startAutomaticUpdateCheck(self) -> None:
        if self.settings.get_update_notifications_enabled():
            self._start_update_check(manual=False)

    @Slot()
    def checkForUpdates(self) -> None:
        self._start_update_check(manual=True)

    @Slot()
    def checkLastPackagedUpdateResult(self) -> None:
        result = read_packaged_update_result()
        if not result:
            return

        self._last_packaged_update_result = result
        clear_packaged_update_result()
        self.updateInstallChanged.emit()
        self.diagnosticsChanged.emit()

        if "Status: failed" in result:
            self.toastRequested.emit(
                "error",
                "Previous update failed and rollback details are in Diagnostics.",
            )
        else:
            self.toastRequested.emit("success", "Previous update completed.")

    @Slot()
    def clearLastPackagedUpdateResult(self) -> None:
        if not self._last_packaged_update_result:
            return
        self._last_packaged_update_result = ""
        self.updateInstallChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot()
    def openLastPackagedUpdateBackup(self) -> None:
        backup_path = self.lastPackagedUpdateBackupPath
        if not backup_path:
            self.toastRequested.emit("error", "No update backup path was recorded.")
            return
        backup_dir = Path(backup_path).expanduser()
        if not backup_dir.exists():
            self.toastRequested.emit("error", "Backup folder no longer exists.")
            return
        self.openExternalUrl(QUrl.fromLocalFile(str(backup_dir)).toString())

    @Slot()
    def dismissUpdateNotification(self) -> None:
        if not self._available_update_version:
            return
        self._available_update_version = ""
        self._available_release_url = ""
        self._available_release_notes = ""
        self._available_release_assets = []
        self._preferred_release_asset = {}
        self.updateNotificationChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot()
    def disableUpdateNotifications(self) -> None:
        self.setUpdateNotificationsEnabled(False)

    @Slot(bool)
    def setUpdateNotificationsEnabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.settings.set_update_notifications_enabled(enabled)
        self.settingsChanged.emit()
        self.diagnosticsChanged.emit()
        if not enabled:
            self.dismissUpdateNotification()
            self.toastRequested.emit("success", "Update notifications disabled.")
        else:
            self.updateNotificationChanged.emit()

    @Slot()
    def openReleases(self) -> None:
        self.openExternalUrl(
            self._available_release_url
            or "https://github.com/imadreamerboy/markitdown-gui/releases"
        )
        self.dismissUpdateNotification()

    @Slot(str)
    def openReleaseAsset(self, url: str) -> None:
        if not url:
            self.openReleases()
            return
        self.openExternalUrl(url)
        self.dismissUpdateNotification()

    @Slot()
    def installPreferredUpdate(self) -> None:
        if self._update_install_running:
            self.toastRequested.emit("success", "Update install already running.")
            return
        if self._converting:
            self.toastRequested.emit(
                "error",
                "Wait for conversion to finish before installing an update.",
            )
            return
        if not self._preferred_release_asset:
            self.openReleases()
            return
        if not self._preferred_release_asset.get("installSupported"):
            reason = str(self._preferred_release_asset.get("installReason") or "")
            if reason:
                self.toastRequested.emit("error", reason)
            self.openReleaseAsset(str(self._preferred_release_asset.get("url") or ""))
            return
        if (
            self._preferred_release_asset.get("installMode") == "zip"
            and self._request_result_discard(
                self.translate("workspace_action_update"),
                lambda: self._discard_results_and_continue(
                    self._start_preferred_update_install
                ),
            )
        ):
            return
        self._start_preferred_update_install()

    def _start_preferred_update_install(self) -> None:
        self._update_install_running = True
        self._update_install_progress = 0
        self._update_install_status = "Preparing update"
        self.updateInstallChanged.emit()
        self.updateNotificationChanged.emit()
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()

        self._update_installer = self._create_update_installer(
            dict(self._preferred_release_asset)
        )
        self._update_installer.progressChanged.connect(self._on_update_install_progress)
        self._update_installer.installError.connect(self._on_update_install_error)
        self._update_installer.manualInstallOpened.connect(
            self._on_manual_update_install_opened
        )
        self._update_installer.installReady.connect(self._on_update_install_ready)
        self._update_installer.finished.connect(self._clear_update_installer)
        self._update_installer.start()

    @Slot()
    def copySourceUpdateCommand(self) -> None:
        command = self.sourceUpdateCommand
        if not command:
            self.toastRequested.emit(
                "error",
                "No Git source checkout found for this installation.",
            )
            return
        QGuiApplication.clipboard().setText(command)
        self.toastRequested.emit("success", "Source update command copied.")

    @Slot()
    def runSourceUpdate(self) -> None:
        if self._source_update_running:
            self.toastRequested.emit("success", "Source update already running.")
            return
        if self._source_update_needs_restart():
            self.toastRequested.emit("success", "Restart the app to finish updating.")
            return
        if self._update_install_running:
            self.toastRequested.emit(
                "error",
                "Wait for packaged update install to finish before updating source.",
            )
            return
        if self._converting:
            self.toastRequested.emit(
                "error",
                "Wait for conversion to finish before updating the source checkout.",
            )
            return
        if not self.sourceUpdateCommand:
            self.toastRequested.emit(
                "error",
                "No Git source checkout found for this installation.",
            )
            return

        self._source_update_running = True
        self._source_update_progress = 0
        self._source_update_status = "Preparing source update"
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()

        self._source_update_runner = self._create_source_update_runner()
        self._source_update_runner.progressChanged.connect(self._on_source_update_progress)
        self._source_update_runner.updateError.connect(self._on_source_update_error)
        self._source_update_runner.updateFinished.connect(self._on_source_update_finished)
        self._source_update_runner.finished.connect(self._clear_source_update_runner)
        self._source_update_runner.start()

    @Slot()
    def restartApp(self) -> None:
        if self._converting:
            self.toastRequested.emit(
                "error",
                "Wait for conversion to finish before restarting.",
            )
            return
        if self._update_install_running or self._source_update_running:
            self.toastRequested.emit(
                "error",
                "Wait for the current update to finish before restarting.",
            )
            return
        if self._request_result_discard(
            self.translate("workspace_action_restart"),
            lambda: self._discard_results_and_continue(self._restart_app),
        ):
            return
        self._restart_app()

    def _restart_app(self) -> None:
        if not self._start_restart_process():
            self.toastRequested.emit("error", "Could not restart the app.")
            return
        self.toastRequested.emit("success", "Restarting app.")
        QGuiApplication.quit()

    @Slot()
    def openLogFolder(self) -> None:
        log_dir = AppLogger.log_dir()
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        self.openExternalUrl(QUrl.fromLocalFile(log_dir).toString())

    @Slot()
    def copyDiagnostics(self) -> None:
        diagnostic_text = "\n\n".join(
            part
            for part in (
                build_diagnostic_report(),
                self._build_diagnostic_readiness_text(),
            )
            if part.strip()
        )
        QGuiApplication.clipboard().setText(redact_diagnostic_text(diagnostic_text))
        self.toastRequested.emit("success", "Diagnostics copied.")

    @Slot()
    def exportSupportBundle(self) -> None:
        try:
            bundle_path = create_support_bundle(self.settings)
        except Exception as exc:
            AppLogger.error(f"Failed creating support bundle: {exc}")
            self.toastRequested.emit("error", f"Support bundle failed: {exc}")
            return
        self.toastRequested.emit("success", f"Created {bundle_path.name}.")
        self.openExternalUrl(QUrl.fromLocalFile(str(bundle_path.parent)).toString())

    @Slot(str)
    def exportSettingsProfile(self, file_url: str) -> None:
        profile_path = self._path_from_url(file_url)
        if not profile_path:
            return
        if not profile_path.lower().endswith(".json"):
            profile_path = f"{profile_path}.json"
        try:
            exported_path = export_settings_profile(self.settings, profile_path)
        except Exception as exc:
            AppLogger.error(f"Failed exporting settings profile: {exc}")
            self.toastRequested.emit("error", f"Settings export failed: {exc}")
            return
        self.toastRequested.emit("success", f"Exported {exported_path.name}.")

    @Slot(str)
    def importSettingsProfile(self, file_url: str) -> None:
        profile_path = self._path_from_url(file_url)
        if not profile_path:
            return
        try:
            import_settings_profile(self.settings, profile_path)
        except Exception as exc:
            AppLogger.error(f"Failed importing settings profile: {exc}")
            self.toastRequested.emit("error", f"Settings import failed: {exc}")
            return
        self.settingsChanged.emit()
        self.themeChanged.emit()
        self.saveDefaultsChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit("success", "Settings profile imported.")

    @Slot(str)
    def openExternalUrl(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    @Slot(result=bool)
    def shutdown(self) -> bool:
        return self._shutdown(wait_forever=False)

    def shutdownForQuit(self) -> None:
        """Join live threads when Qt is already committed to quitting."""
        self._shutdown(wait_forever=True)

    def _shutdown(self, *, wait_forever: bool) -> bool:
        self.reader.cancel()
        if self.reader.job and not self._wait_for_thread(self.reader.job, 1500, wait_forever):
            self.toastRequested.emit("error", self.translate("reader_busy"))
            return False
        if self.worker and self.worker.isRunning():
            self._cancel_requested = True
            self.worker.is_cancelled = True
            if isinstance(self.worker, QThread):
                self.worker.requestInterruption()
            self.worker.is_paused = False
            if self._paused:
                self._paused = False
                self.pausedChanged.emit()
            self._set_status(self.translate("workspace_cancelling"))
            if not self._wait_for_thread(self.worker, 1500, wait_forever):
                self.toastRequested.emit(
                    "error",
                    "Conversion is still stopping. Close again after it finishes.",
                )
                return False
        if self._ocr_connection_tester and self._ocr_connection_tester.isRunning():
            if not self._wait_for_thread(
                self._ocr_connection_tester,
                2000,
                wait_forever,
            ):
                self.toastRequested.emit(
                    "error",
                    "OCR connection test is still running. Close again after it finishes.",
                )
                return False
        if self._update_checker and self._update_checker.isRunning():
            if not self._wait_for_thread(self._update_checker, 2000, wait_forever):
                self.toastRequested.emit(
                    "error",
                    "Update check is still running. Close again after it finishes.",
                )
                return False
        if self._update_installer and self._update_installer.isRunning():
            if not self._wait_for_thread(self._update_installer, 2000, wait_forever):
                self.toastRequested.emit(
                    "error",
                    "Update install is still preparing. Close after it finishes.",
                )
                return False
        if self._source_update_runner and self._source_update_runner.isRunning():
            if not self._wait_for_thread(
                self._source_update_runner,
                2000,
                wait_forever,
            ):
                self.toastRequested.emit(
                    "error",
                    "Source update is still running. Close after it finishes.",
                )
                return False
        self._cleanup_clipboard()
        self.reader.end()
        self._cleanup_temp_assets()
        return True

    @staticmethod
    def _wait_for_thread(thread: QThread, timeout: int, wait_forever: bool) -> bool:
        if wait_forever:
            thread.wait()
        elif not thread.wait(timeout):
            return False
        return not thread.isRunning()

    def _start_update_check(self, manual: bool) -> None:
        if self._update_checker and self._update_checker.isRunning():
            if manual:
                self.toastRequested.emit("success", "Update check already running.")
            return

        self._update_check_manual = manual
        self._update_checker = self._create_update_checker()
        self._update_checker.update_available.connect(self._on_update_available)
        self._update_checker.update_error.connect(self._on_update_error)
        self._update_checker.no_update_available.connect(self._on_no_update)
        self._update_checker.finished.connect(self._clear_update_checker)
        self._update_checker.start()

    def _create_update_checker(self) -> UpdateChecker:
        return UpdateChecker(self)

    def _create_update_installer(
        self,
        asset: dict[str, object],
    ) -> PackagedUpdateInstaller:
        return PackagedUpdateInstaller(asset, self)

    def _create_source_update_runner(self) -> SourceUpdateInstaller:
        return SourceUpdateInstaller(self)

    def _create_ocr_connection_tester(
        self,
        options: ConversionOptions,
    ) -> OcrConnectionTester:
        return OcrConnectionTester(options, self)

    def _on_ocr_connection_succeeded(self, message: str) -> None:
        self._show_ocr_check_result("success", message)

    def _on_ocr_connection_failed(self, message: str) -> None:
        self._show_ocr_check_result("error", message)

    def _show_ocr_check_result(self, kind: str, message: str) -> None:
        # A check for a previous endpoint must not endorse the current one.
        tester = self._ocr_connection_tester
        if tester and tester.options == self._build_ocr_validation_options():
            self.ocrCheckFinished.emit(kind, message)

    def _clear_ocr_connection_tester(self, tester: OcrConnectionTester) -> None:
        if self._ocr_connection_tester is not tester:
            return
        self._ocr_connection_tester = None
        self._ocr_connection_test_running = False
        self.ocrConnectionTestChanged.emit()

    def _start_restart_process(self) -> bool:
        return QProcess.startDetached(sys.executable, list(sys.argv))

    def _on_update_install_progress(self, status: str, progress: int) -> None:
        self._update_install_status = status
        self._update_install_progress = max(0, min(100, int(progress)))
        self.updateInstallChanged.emit()
        self.diagnosticsChanged.emit()

    def _on_update_install_error(self, message: str) -> None:
        self._update_install_running = False
        self._update_install_status = message
        self._update_install_progress = 0
        self.updateInstallChanged.emit()
        self.updateNotificationChanged.emit()
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit("error", message)

    def _on_update_install_ready(self, helper_path: str) -> None:
        self._pending_update_helper = Path(helper_path)
        self._update_install_running = False
        self._update_install_status = "Update ready to install"
        self._update_install_progress = 98
        self.updateInstallChanged.emit()
        self.updateNotificationChanged.emit()
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        if self._request_result_discard(
            self.translate("workspace_action_install"),
            self._discard_results_and_continue_prepared_update,
        ):
            return
        self._launch_prepared_update()

    def _discard_results_and_continue_prepared_update(self) -> None:
        self._discard_results_and_continue(self._launch_prepared_update)

    def _launch_prepared_update(self) -> None:
        helper_path = self._pending_update_helper
        self._pending_update_helper = None
        if helper_path is None:
            return
        try:
            self._on_update_install_progress("Starting restart helper", 98)
            launch_replace_helper(helper_path)
        except Exception as exc:
            cleanup_prepared_update(helper_path)
            self._on_update_install_error(f"Could not start update helper: {exc}")
            return
        self._finish_update_install()

    def _cleanup_pending_update_helper(self) -> None:
        helper_path = self._pending_update_helper
        self._pending_update_helper = None
        if helper_path is not None:
            cleanup_prepared_update(helper_path)

    def _finish_update_install(self) -> None:
        self._update_install_status = "Restarting app"
        self._update_install_progress = 100
        self.updateInstallChanged.emit()
        self.updateNotificationChanged.emit()
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        self._quit_for_packaged_update()

    def _quit_for_packaged_update(self) -> None:
        self.toastRequested.emit("success", "Update installer started. Closing app.")
        self.dismissUpdateNotification()
        QGuiApplication.quit()

    def _on_manual_update_install_opened(self, path: str) -> None:
        self._update_install_running = False
        self._update_install_status = (
            "DMG downloaded and opened. Drag MarkItDown to Applications."
        )
        self._update_install_progress = 100
        self.updateInstallChanged.emit()
        self.updateNotificationChanged.emit()
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit(
            "success",
            f"DMG opened from {path}. Drag MarkItDown to Applications.",
        )

    def _clear_update_installer(self) -> None:
        if self._update_install_running:
            self._update_install_running = False
            self.updateInstallChanged.emit()
            self.updateNotificationChanged.emit()
            self.sourceUpdateChanged.emit()
            self.diagnosticsChanged.emit()
        self._update_installer = None

    def _build_diagnostic_readiness_items(self) -> list[dict[str, str]]:
        ocr_result = validate_ocr_setup(self._build_ocr_validation_options())
        if self.readerChoice == OCR_PROVIDER_NONE:
            ocr_status = "Off"
            ocr_severity = "muted"
        elif ocr_result.ok:
            ocr_status = "Ready"
            ocr_severity = "ok"
        else:
            ocr_status = "Needs setup"
            ocr_severity = "warn"

        if self._update_install_running:
            packaged_status = "Installing"
            packaged_detail = self._update_install_status or "Preparing update."
            packaged_severity = "warn"
        elif self._last_packaged_update_result:
            packaged_status = "Last result"
            packaged_detail = self._last_packaged_update_result.splitlines()[0]
            packaged_severity = (
                "warn"
                if "Status: failed" in self._last_packaged_update_result
                else "ok"
            )
        elif is_packaged_app():
            packaged_status = "Ready"
            packaged_detail = "Packaged install helper is available for supported release assets."
            packaged_severity = "ok"
        else:
            packaged_status = "Source build"
            packaged_detail = "Packaged install helper runs only in frozen builds."
            packaged_severity = "muted"

        if self._source_update_running:
            source_status = "Running"
            source_detail = self._source_update_status or "Source update is running."
            source_severity = "warn"
        elif self.sourceUpdateCommand:
            source_status = "Available"
            source_detail = "Git checkout can pull and reinstall from Help."
            source_severity = "ok"
        else:
            source_status = "Unavailable"
            source_detail = "No Git checkout detected for source updates."
            source_severity = "muted"

        if self.hasUpdateNotification:
            update_status = "Update available"
            update_detail = f"Latest detected release: {self._available_update_version}."
            update_severity = "warn"
        elif self.settings.get_update_notifications_enabled():
            update_status = "Auto-check on"
            update_detail = "The app checks GitHub releases after startup."
            update_severity = "ok"
        else:
            update_status = "Auto-check off"
            update_detail = "Update notifications are disabled."
            update_severity = "muted"

        return [
            {
                "label": "OCR",
                "status": ocr_status,
                "detail": ocr_result.message,
                "severity": ocr_severity,
            },
            {
                "label": "Packaged updates",
                "status": packaged_status,
                "detail": packaged_detail,
                "severity": packaged_severity,
            },
            {
                "label": "Source updates",
                "status": source_status,
                "detail": source_detail,
                "severity": source_severity,
            },
            {
                "label": "Update checks",
                "status": update_status,
                "detail": update_detail,
                "severity": update_severity,
            },
            {
                "label": "Logs",
                "status": "Ready",
                "detail": f"Log directory: {AppLogger.log_dir()}",
                "severity": "ok",
            },
        ]

    def _build_diagnostic_readiness_text(self) -> str:
        lines = ["Readiness"]
        for item in self._build_diagnostic_readiness_items():
            lines.append(f"- {item['label']}: {item['status']} - {item['detail']}")
        if self._last_packaged_update_result:
            lines.extend(["", "Last packaged update", self._last_packaged_update_result])
        return "\n".join(lines)

    def _packaged_update_result_field(self, name: str) -> str:
        prefix = f"{name}:"
        for line in self._last_packaged_update_result.splitlines():
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        return ""

    def _build_ocr_setup_actions(self) -> list[dict[str, str]]:
        provider = self.settings.get_ocr_provider()
        if provider in LOCAL_PROVIDERS:
            return []
        if provider == OCR_PROVIDER_GLMOCR:
            return [
                {
                    "label": "Open GLM-OCR docs",
                    "detail": "Model options, API mode, Ollama, and SDK server setup.",
                    "action": "open",
                    "value": "https://github.com/zai-org/GLM-OCR",
                },
                {
                    "label": "Copy API key hint",
                    "detail": "Use this for Official API mode.",
                    "action": "copy",
                    "value": f"{ZHIPU_API_KEY_ENV_VAR}=<key> or {GLMOCR_API_KEY_ENV_VAR}=<key>",
                },
                {
                    "label": "Copy SDK server URL",
                    "detail": "Use this when running the GLM-OCR SDK server locally.",
                    "action": "copy",
                    "value": self.settings.get_glmocr_sdk_server_url(),
                },
            ]
        if provider == OCR_PROVIDER_HTTP:
            return [
                {
                    "label": "Copy endpoint contract",
                    "detail": "The server receives multipart `file` plus optional `model`.",
                    "action": "copy",
                    "value": "POST multipart/form-data: file=<document>, model=<optional>",
                },
                {
                    "label": "Copy curl template",
                    "detail": "Smoke-test the configured endpoint outside the app.",
                    "action": "copy",
                    "value": self._http_ocr_curl_template(),
                },
                {
                    "label": "Copy API key env",
                    "detail": "Only needed when the endpoint expects bearer auth.",
                    "action": "copy",
                    "value": self.settings.get_http_ocr_api_key_env()
                    or DEFAULT_HTTP_OCR_API_KEY_ENV,
                },
            ]
        return [
            {
                "label": "Open Azure OCR docs",
                "detail": "Document Intelligence resource and endpoint setup.",
                "action": "open",
                "value": "https://learn.microsoft.com/azure/ai-services/document-intelligence/",
            },
            {
                "label": "Open Tesseract docs",
                "detail": "Install the local fallback executable and language packs.",
                "action": "open",
                "value": "https://github.com/tesseract-ocr/tesseract",
            },
            {
                "label": "Copy API key env",
                "detail": "Set this before using Azure OCR.",
                "action": "copy",
                "value": f"{AZURE_OCR_API_KEY_ENV_VAR}=<key>",
            },
        ]

    def _http_ocr_curl_template(self) -> str:
        endpoint = self.settings.get_http_ocr_endpoint() or _DEFAULT_HTTP_OCR_ENDPOINT
        parts = ["curl", "-X", "POST", "-F", '"file=@sample.pdf"']
        model = self.settings.get_http_ocr_model()
        if model:
            parts.extend(["-F", f'"model={model}"'])
        api_key_env = self.settings.get_http_ocr_api_key_env() or DEFAULT_HTTP_OCR_API_KEY_ENV
        parts.extend(["-H", f'"Authorization: Bearer ${api_key_env}"', f'"{endpoint}"'])
        return " ".join(parts)

    def _build_preferred_release_asset_preflight_items(self) -> list[dict[str, str]]:
        asset = self._preferred_release_asset
        if not asset:
            return []

        size = self._format_release_asset_size(asset.get("size"))
        checksum = "SHA256 available" if asset.get("sha256") else "No SHA256 metadata"
        mode = str(asset.get("installMode") or "").strip()
        supported = bool(asset.get("installSupported"))
        reason = str(asset.get("installReason") or "").strip()
        if supported and mode == "dmg":
            action = "Download and open DMG"
            restart = "Install from the mounted DMG, then reopen the app."
        elif supported:
            action = "In-app install"
            restart = "Closes, replaces the app folder, then restarts."
        elif mode == "dmg":
            action = "Open DMG"
            restart = "Install from the mounted DMG, then reopen the app."
        else:
            action = str(asset.get("installLabel") or "Download")
            restart = reason or "Open the release asset manually."

        items = [
            {
                "label": "Selected asset",
                "value": str(asset.get("name") or "Unknown asset"),
            },
            {
                "label": "Platform",
                "value": str(asset.get("platform") or "Not specified"),
            },
            {"label": "Size", "value": size},
            {"label": "Checksum", "value": checksum},
            {"label": "Action", "value": action},
            {"label": "Restart", "value": restart},
        ]
        if reason and supported:
            items.append({"label": "Note", "value": reason})
        return items

    @staticmethod
    def _format_release_asset_size(value: object) -> str:
        try:
            size = int(value or 0)
        except (TypeError, ValueError):
            size = 0
        if size <= 0:
            return "Unknown"
        units = ("B", "KB", "MB", "GB")
        amount = float(size)
        unit_index = 0
        while amount >= 1024 and unit_index < len(units) - 1:
            amount /= 1024
            unit_index += 1
        if unit_index == 0:
            return f"{int(amount)} {units[unit_index]}"
        return f"{amount:.1f} {units[unit_index]}"

    def _build_ocr_validation_options(self) -> ConversionOptions:
        return self._build_conversion_options(create_asset_root=False)

    def _on_source_update_progress(self, status: str, progress: int) -> None:
        self._source_update_status = status
        self._source_update_progress = max(0, min(100, int(progress)))
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()

    def _on_source_update_error(self, message: str) -> None:
        self._source_update_running = False
        self._source_update_status = message
        self._source_update_progress = 0
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit("error", message)

    def _on_source_update_finished(self) -> None:
        self._source_update_running = False
        self._source_update_status = _SOURCE_UPDATE_COMPLETE_MESSAGE
        self._source_update_progress = 100
        self.sourceUpdateChanged.emit()
        self.diagnosticsChanged.emit()
        self.toastRequested.emit("success", _SOURCE_UPDATE_COMPLETE_MESSAGE)

    def _clear_source_update_runner(self) -> None:
        if self._source_update_running:
            self._source_update_running = False
            self.sourceUpdateChanged.emit()
            self.diagnosticsChanged.emit()
        self._source_update_runner = None

    def _source_update_needs_restart(self) -> bool:
        return (
            not self._source_update_running
            and self._source_update_progress == 100
            and self._source_update_status == _SOURCE_UPDATE_COMPLETE_MESSAGE
        )

    @staticmethod
    def _release_asset_to_dict(asset: ReleaseAsset) -> dict[str, object]:
        value = {
            "name": asset.name,
            "url": asset.browser_download_url,
            "size": asset.size,
            "platform": asset.platform,
            "sha256": asset.sha256,
        }
        plan = build_packaged_update_plan(value)
        value.update(
            {
                "installSupported": plan.supported,
                "installMode": plan.mode,
                "installLabel": plan.label,
                "installReason": plan.reason,
            }
        )
        return value

    def _on_update_available(self, version: str) -> None:
        self._available_update_version = version
        release = getattr(self._update_checker, "latest_release", None)
        preferred_asset = select_release_asset(release)
        self._available_release_url = getattr(release, "html_url", "") if release else ""
        self._available_release_notes = self._release_notes_excerpt(
            getattr(release, "body", "") if release else ""
        )
        self._available_release_assets = [
            self._release_asset_to_dict(asset)
            for asset in (getattr(release, "assets", ()) if release else ())
        ]
        self._preferred_release_asset = (
            self._release_asset_to_dict(preferred_asset)
            if preferred_asset
            else {}
        )
        self.updateNotificationChanged.emit()
        self.diagnosticsChanged.emit()
        if self._update_check_manual:
            self.toastRequested.emit("success", f"Update {version} is available.")

    @staticmethod
    def _release_notes_excerpt(body: str, *, max_chars: int = 360) -> str:
        lines: list[str] = []
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            line = line.lstrip("-*0123456789. ")
            line = _MARKDOWN_LINK_RE.sub(r"\1", line)
            line = _MARKDOWN_DECORATION_RE.sub("", line).strip()
            if line:
                lines.append(line)
            if len(lines) >= 4:
                break

        excerpt = " ".join(lines)
        if len(excerpt) <= max_chars:
            return excerpt
        return excerpt[: max(0, max_chars - 3)].rstrip() + "..."

    def _on_update_error(self, message: str) -> None:
        if self._update_check_manual:
            self.toastRequested.emit("error", message)
        else:
            AppLogger.error(f"Update check failed: {message}")

    def _on_no_update(self) -> None:
        if self._update_check_manual:
            self.toastRequested.emit("success", "You are using the latest version.")
        else:
            AppLogger.info("No updates available")
        self.diagnosticsChanged.emit()

    def _clear_update_checker(self) -> None:
        self._update_checker = None

    def _build_conversion_options(
        self,
        *,
        create_asset_root: bool = True,
    ) -> ConversionOptions:
        artifacts_dir = ""
        preserve_pdf_images = self.settings.get_preserve_pdf_images()
        preserve_docx_images = self.settings.get_preserve_docx_images()
        if create_asset_root and (preserve_pdf_images or preserve_docx_images):
            self._temp_asset_root = str(create_temp_asset_root())
            self._temp_asset_roots.add(self._temp_asset_root)
            artifacts_dir = self._temp_asset_root

        automatic = self.quickVision
        return ConversionOptions(
            ocr_enabled=automatic or self.ocrEnabled,
            scans_only=automatic,
            fast_pdf_conversion=self.fastPdfConversion,
            anydoc_conversion=self.anydocForConversion,
            preserve_pdf_images=preserve_pdf_images,
            preserve_docx_images=preserve_docx_images,
            ocr_provider=readers.VISION if automatic else self.ocrProvider,
            ocr_fallback_enabled=self.settings.get_ocr_fallback_enabled(),
            ocr_fallback_provider=self.settings.get_ocr_fallback_provider(),
            docintel_endpoint=self.settings.get_docintel_endpoint(),
            ocr_languages=self.ocrLanguages,
            use_app_tessdata=self.useAppTessdata,
            tesseract_path=self.settings.get_tesseract_path(),
            pdf_artifacts_dir=artifacts_dir,
            docx_artifacts_dir=artifacts_dir,
            glmocr_mode=self.settings.get_glmocr_mode(),
            glmocr_ollama_host=self.settings.get_glmocr_ollama_host(),
            glmocr_ollama_port=self.settings.get_glmocr_ollama_port(),
            glmocr_ollama_model=self.settings.get_glmocr_ollama_model(),
            glmocr_sdk_server_url=self.settings.get_glmocr_sdk_server_url(),
            http_ocr_endpoint=self.settings.get_http_ocr_endpoint(),
            http_ocr_model=self.settings.get_http_ocr_model(),
            http_ocr_api_key_env=self.settings.get_http_ocr_api_key_env(),
            http_ocr_timeout_seconds=self.settings.get_http_ocr_timeout_seconds(),
        )

    def _reset_anydoc_conversion_override(self) -> None:
        if self._anydoc_override is None:
            return
        self._anydoc_override = None
        self.settingsChanged.emit()
        self.conversionActivityChanged.emit()

    def _handle_item_started(self, current_source: str) -> None:
        self._active_source = current_source
        self._set_status(f"{self.translate('qml_converting')} {Path(current_source).name or current_source}")
        self.conversionActivityChanged.emit()

    @Slot(int, int)
    def _handle_page_started(self, page: int, count: int) -> None:
        if self._cancel_requested or self._paused or not self._active_source:
            return
        label = self.translate("reader_page").replace("{n}", str(page)).replace("{count}", str(count))
        self._set_status(f"{Path(self._active_source).name} · {label}")

    def _handle_progress(self, progress: int, _source: str) -> None:
        # The worker emits progress after itemFinished, including when paused
        # between files. Only itemStarted can identify a new active input.
        self._progress = progress
        self.progressChanged.emit()
        self.conversionActivityChanged.emit()

    def _record_outcome(
        self, source: str, outcome: ConversionOutcome, failed: bool,
    ) -> None:
        self.result_model.add_result(
            source,
            outcome,
            failed=failed,
            display_name=self._source_display_label(source),
        )

    def _handle_item_finished(
        self,
        source: str,
        outcome: ConversionOutcome,
        failed: bool,
    ) -> None:
        self._reported_sources.add(source)
        self._record_outcome(source, outcome, failed)
        self._completed_count += 1
        if self._total_count:
            self._completed_count = min(self._total_count, self._completed_count)
        self._active_source = ""
        self._sync_review_selection(refresh=source == self.selectedSource)
        self.resultsChanged.emit()
        self.conversionActivityChanged.emit()

    def _handle_finished(self, results: dict) -> None:
        worker = self.worker
        was_cancelled = self._cancel_requested or bool(worker and worker.is_cancelled)
        failed = set(worker.failed_files) if worker else set()
        # The final snapshot repeats streamed rows. Replaying them would discard
        # edits, re-dirty saved outputs and re-render the active document.
        refresh = False
        for source, outcome in results.items():
            if source not in self._reported_sources:
                refresh |= source == self.selectedSource
                self._record_outcome(source, outcome, source in failed)
        self._reported_sources.clear()
        self._sync_review_selection(refresh=refresh)
        self._converting = False
        self._paused = False
        self._completed_count = (
            min(self._total_count, len(results))
            if self._total_count
            else len(results)
        )
        self._active_source = ""
        self._progress = self._progress if was_cancelled else 100 if results else 0
        if was_cancelled:
            self._set_status(
                f"Cancelled after {len(results)} input{'s' if len(results) != 1 else ''}"
                if results
                else "Cancelled"
            )
        elif failed:
            failed_count = len(failed)
            converted_count = max(0, len(results) - failed_count)
            self._set_status(
                f"{converted_count} converted, {failed_count} failed"
                if converted_count
                else f"{failed_count} failed"
            )
        else:
            self._set_status(f"Converted {len(results)} input{'s' if len(results) != 1 else ''}")
        self.worker = None
        self._cancel_requested = False
        self.resultsChanged.emit()
        self.convertingChanged.emit()
        self.pausedChanged.emit()
        self.progressChanged.emit()
        self.conversionActivityChanged.emit()
        if was_cancelled:
            self.toastRequested.emit("success", self.translate("workspace_cancelled"))
        elif failed:
            failed_count = len(failed)
            self.toastRequested.emit(
                "error",
                self.translate("workspace_one_failed" if failed_count == 1 else "workspace_conversions_failed")
                .replace("{count}", str(failed_count)),
            )
        else:
            self.toastRequested.emit("success", self.translate("workspace_complete"))

    def _set_status(self, value: str) -> None:
        if value == self._status:
            return
        self._status = value
        self.statusChanged.emit()

    def _queue_change_locked(self) -> bool:
        if not self._converting:
            return False
        self.toastRequested.emit(
            "error",
            "Wait for conversion to finish before changing the queue.",
        )
        return True

    def _request_result_discard(
        self,
        action_description: str,
        action: Callable[[], None],
    ) -> bool:
        if not self.hasUnsavedSuccessfulResults:
            return False
        if self._pending_result_discard is None:
            self._pending_result_discard = action
            self.discardResultsRequested.emit(action_description)
        return True

    @Slot(result=bool)
    def requestShutdown(self) -> bool:
        if self._request_result_discard(
            self.translate("workspace_action_close"),
            self._discard_results_and_close,
        ):
            return False
        return self.shutdown()

    def _discard_results_and_close(self) -> None:
        if not self.shutdown():
            return
        self._clear_results()
        self.closeApproved.emit()

    def _preflight_conversion(self, sources: list[str] | None = None) -> bool:
        if self.reader.busy:
            self.toastRequested.emit("error", self.translate("reader_wait"))
            return False
        preflight_options = self._build_conversion_options(create_asset_root=False)
        if (
            not preflight_options.ocr_enabled
            or not self._queue_has_ocr_input(sources)
        ):
            return True
        preflight = validate_ocr_setup(preflight_options)
        if preflight.ok:
            return True
        self._set_status("OCR setup needs attention")
        self.toastRequested.emit("error", preflight.message)
        return False

    def _queue_has_ocr_input(self, sources: list[str] | None = None) -> bool:
        return any(
            not is_web_url(source)
            and Path(source).suffix.lower() in (IMAGE_EXTENSIONS | {PDF_EXTENSION})
            for source in (
                self.queue_model.sources() if sources is None else sources
            )
        )

    def _record_exports(self, outputs: dict[str, set[str]]) -> None:
        if not self.result_model.record_exports(outputs):
            return
        if not self.hasUnsavedSuccessfulResults:
            self._pending_result_discard = None
        self.resultsChanged.emit()

    def _discard_results_and_continue(self, action: Callable[[], None]) -> None:
        self._clear_results()
        action()

    def _save_prepared_markdown(
        self,
        output_path: str,
        prepared_output: PreparedMarkdownAssets,
    ) -> None:
        staged_markdown = None
        try:
            staged_markdown = self.file_manager.stage_markdown_file(
                output_path,
                prepared_output.markdown,
            )
            prepared_output.commit_assets()
            staged_markdown.commit()
        except Exception:
            prepared_output.rollback_assets()
            raise
        else:
            prepared_output.finalize_assets()
        finally:
            if staged_markdown is not None:
                staged_markdown.abort()

    def _cleanup_temp_assets(self) -> None:
        asset_roots = set(self._temp_asset_roots)
        if self._temp_asset_root:
            asset_roots.add(self._temp_asset_root)
        for asset_root in asset_roots:
            cleanup_temp_asset_root(asset_root)
        self._temp_asset_roots.clear()
        self._temp_asset_root = None

    def _paths_from_variant(self, values: Any) -> list[str]:
        if values is None:
            return []
        if isinstance(values, (str, QUrl)):
            values = [values]
        return [self._path_from_url(value) for value in values]

    def _path_from_url(self, value: Any) -> str:
        if isinstance(value, QUrl):
            if value.isLocalFile():
                return value.toLocalFile()
            return value.toString()
        text = str(value or "").strip()
        if not text:
            return ""
        url = QUrl(text)
        if url.isValid() and url.isLocalFile():
            return url.toLocalFile()
        if text.startswith("file:///"):
            return QUrl(text).toLocalFile()
        return text

    def _input_paths(self, rules: OutputNameRules) -> set[str]:
        # A missing input may be retried later. Creating an output in its place
        # would silently turn that retry into a conversion of the wrong document.
        return {
            rules.key(source)
            for source in self.queue_model.sources()
            if not is_web_url(source)
        }

    def _aliases_existing_input(self, destination: Path) -> bool:
        """Real paths alone do not catch hard links."""
        if not destination.exists():
            return False
        for source in self.queue_model.sources():
            if is_web_url(source):
                continue
            try:
                if destination.samefile(source):
                    return True
            except (FileNotFoundError, NotADirectoryError):
                continue
        return False

    def _unique_output_path(
        self,
        output_dir: str,
        source: str,
        reserved_names: set[str] | None = None,
        input_paths: set[str] | None = None,
        rules: OutputNameRules = OutputNameRules(),
    ) -> str:
        output_ext = self.settings.get_default_output_format()
        stem = relocated_output_stem(source, self._folder_inputs.get(source, ""))
        reserved = reserved_names or set()
        path = Path(output_dir) / f"{stem}{output_ext}"
        counter = 1
        while (
            path.name.lower() in reserved
            or path.exists()
            or path.is_symlink()
            or (input_paths and rules.key(path) in input_paths)
        ):
            path = Path(output_dir) / f"{stem}_{counter}{output_ext}"
            counter += 1
        return str(path)

    def _separate_output_dir(self, fallback_dir: str, source: str) -> str:
        if self._clipboard_dir and Path(source).parent == Path(self._clipboard_dir.name).resolve():
            return fallback_dir
        if self.settings.get_save_to_source_folder():
            source_dir = source_output_dir(source)
            if source_dir and self._is_writable_output_dir(source_dir):
                return source_dir
        return fallback_dir

    def _can_save_separate_without_dialog(self, items: list[ResultItem] | None = None) -> bool:
        if not self.settings.get_save_to_source_folder():
            return False

        if items is None:
            items = self.result_model.included_items()
        if not items:
            return False

        return all(self._separate_output_dir("", item.source) for item in items)

    def _dialog_output_dir(self) -> str:
        output_dir = self.settings.get_default_output_folder()
        if output_dir:
            return output_dir

        items = self.result_model.included_items()
        if not items:
            return ""
        return self._separate_output_dir("", items[0].source)

    def _failed_result_items(self) -> list[ResultItem]:
        return [item for item in self.result_model.items() if item.failed]

    @staticmethod
    def _folder_url(folder: str) -> str:
        return QUrl.fromLocalFile(folder).toString() if folder else ""

    @staticmethod
    def _is_writable_output_dir(output_dir: str) -> bool:
        if not output_dir or not os.path.isdir(output_dir):
            return False
        probe_path = ""
        try:
            with tempfile.NamedTemporaryFile(
                dir=output_dir,
                prefix=".markitdown-gui-",
                suffix=".tmp",
                delete=False,
            ) as probe:
                probe_path = probe.name
            return True
        except OSError:
            return False
        finally:
            if probe_path:
                try:
                    os.unlink(probe_path)
                except OSError:
                    pass

    def _preview_css(self) -> str:
        if self.darkMode:
            return (
                "body{background:#2b313c;color:#eceff4;"
                "font-size:15px;line-height:1.4;margin:0;} "
                "h1{font-size:18px;line-height:1.28;margin:0 0 14px;font-weight:700;color:#f4f7fb;} "
                "h2{font-size:15px;line-height:1.36;margin:18px 0 8px;font-weight:700;color:#eceff4;} "
                "h3{font-size:14px;margin:18px 0 8px;color:#eceff4;} p{margin:0 0 14px;} "
                "a{color:#88c0d0;} strong{color:#f4f7fb;} "
                "code{background:#3b4252;border-radius:5px;padding:2px 5px;font-family:Cascadia Mono,Consolas,monospace;"
                "font-size:13px;color:#eceff4;} pre{background:#3b4252;border:1px solid #566176;border-radius:8px;"
                "padding:12px 14px;margin:14px 0;color:#eceff4;} "
                "table{border-collapse:collapse;margin:12px 0 16px;font-size:13px;} "
                "th{background:#3b4252;color:#f4f7fb;font-weight:700;} "
                "td,th{border:1px solid #657083;padding:7px 10px;} "
                "blockquote{border-left:3px solid #88c0d0;background:#303744;margin:14px 0;padding:10px 14px;"
                "border-radius:6px;color:#d8dee9;} ul,ol{margin:0 0 14px 22px;} hr{border:0;border-top:1px solid #4c566a;}"
            )
        return (
            "body{background:#fffef7;color:#073642;"
            "font-size:15px;line-height:1.4;margin:0;} "
            "h1{font-size:18px;line-height:1.28;margin:0 0 14px;font-weight:700;color:#073642;} "
            "h2{font-size:15px;line-height:1.36;margin:18px 0 8px;font-weight:700;color:#073642;} "
            "h3{font-size:14px;margin:18px 0 8px;color:#073642;} p{margin:0 0 14px;} "
            "a{color:#687700;} strong{color:#073642;} "
            "code{background:#eee8d5;border-radius:5px;padding:2px 5px;font-family:Cascadia Mono,Consolas,monospace;"
            "font-size:13px;color:#073642;} pre{background:#eee8d5;border:1px solid #d6ccb2;border-radius:8px;"
            "padding:12px 14px;margin:14px 0;color:#073642;} "
            "table{border-collapse:collapse;margin:12px 0 16px;font-size:13px;} "
            "th{background:#eee8d5;color:#073642;font-weight:700;} "
            "td,th{border:1px solid #cfc4a8;padding:7px 10px;} "
            "blockquote{border-left:3px solid #687700;background:#f6efd8;margin:14px 0;padding:10px 14px;"
            "border-radius:6px;color:#586e75;} ul,ol{margin:0 0 14px 22px;} hr{border:0;border-top:1px solid #d6ccb2;}"
        )

    @staticmethod
    def _compact_preview_html(html: str) -> str:
        # Qt RichText applies built-in heading scale even when the span font is restyled.
        html = (
            html.replace("font-size:xx-large;", "font-size:18px;")
            .replace("font-size:x-large;", "font-size:15px;")
            .replace("font-size:large;", "font-size:14px;")
        )
        html = _PREVIEW_HEADING_RE.sub(AppController._preview_heading_to_paragraph, html)
        return (
            html.replace("</h1>", "</p>")
            .replace("</h2>", "</p>")
            .replace("</h3>", "</p>")
        )

    @staticmethod
    def _preview_heading_to_paragraph(match: re.Match[str]) -> str:
        level, style, span_style = match.groups()
        margin = _PREVIEW_HEADING_MARGINS[level]
        if level != "1":
            style = style.replace("margin-top:0px;", "margin-top:16px;")
        style = style.replace("margin-bottom:0px;", f"margin-bottom:{margin};")
        return f'<p style="{style}"><span style="{span_style}">'

    @Slot(str, result=str)
    def translate(self, key: str) -> str:
        return get_translation(self.currentLanguage, key)
