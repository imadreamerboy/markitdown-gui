"""One local operation at a time, with all document edits on the GUI thread."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import tempfile

from PySide6.QtCore import QObject, Property, QThread, QUrl, Signal, Slot

from markitdowngui.core import pages, readers
from markitdowngui.core.conversion import ConversionOptions, read_tesseract_page


_SIGNED_VALUE = re.compile(r"(?<![\w.+-])([+−-])(\d+(?:[.,]\d+)*%?)(?!\w)")


def _changed_signs(before: str, after: str) -> list[tuple[str, str]]:
    """Flag explicit sign reversals, ignoring ordering, bullets, dates and IDs."""
    def values(text):
        return Counter(
            ("+" if sign == "+" else "−", amount)
            for sign, amount in _SIGNED_VALUE.findall(text)
        )

    original, candidate = values(before), values(after)
    added = candidate - original
    changes = []
    for sign, amount in original - candidate:
        opposite = "−" if sign == "+" else "+"
        if (opposite, amount) in added:
            changes.append((sign + amount, opposite + amount))
    return changes


class ReaderJob(QThread):
    progress = Signal(str, int)

    def __init__(self, owner, action: str, path: Path, index: int, output: Path,
                 options: ConversionOptions, version: tuple[int, int, int] | None):
        super().__init__(owner)
        self.action = action
        self.path = path
        self.index = index
        self.output = output
        self.options = options
        self.version = version
        self.text = ""
        self.error = ""
        self.cancelled = False

    def run(self) -> None:
        with readers.interruptible(self.isInterruptionRequested):
            self._read()

    def _read(self) -> None:
        try:
            if self.action == "install":
                readers.install_docling(self.progress.emit)
            elif self.action == "packs":
                readers.install_packs()
            elif self.action == "preview":
                if self.version and pages.source_version(self.path) != self.version:
                    raise RuntimeError("The source file changed. Convert it again to review this page.")
                pages.preview_page(self.path, self.index, self.output)
                if self.version and pages.source_version(self.path) != self.version:
                    raise RuntimeError("The source file changed. Convert it again to review this page.")
            elif self.action == "local":
                self.text = read_tesseract_page(self.output, self.options)
            else:
                self.text = readers.read_pages(self.action, [self.output])[0]
            if self.action not in ("packs", "install"):
                readers.check_cancelled()
        except InterruptedError:
            self.cancelled = True
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class PageReview(QObject):
    changed = Signal()
    loaded = Signal(str, str)
    setupChanged = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.job: ReaderJob | None = None
        self._tmp = None
        self._source = ""
        self._version = None
        self._expected = ""
        self._pages = ()
        self._history = {}
        self._index = 0
        self._image = ""
        self._changed_value = ""
        self._message = ""
        self._error = False

    @Property(bool, constant=True)
    def visionAvailable(self):
        return not readers.setup_error(readers.VISION)

    @Property(bool, constant=True)
    def doclingSupported(self):
        return readers.docling_supported()

    @Property(bool, notify=setupChanged)
    def doclingReady(self):
        return readers.docling_ready()

    @Property(bool, notify=setupChanged)
    def packsReady(self):
        return readers.has_packs("deu+eng")

    @Property(bool, notify=changed)
    def busy(self):
        return self.job is not None

    @Property(str, notify=changed)
    def message(self):
        return self._message

    @Property(str, notify=changed)
    def changedValue(self):
        return self._changed_value

    @Property(bool, notify=changed)
    def failed(self):
        return self._error

    @Property(str, notify=changed)
    def image(self):
        return self._image

    @Property(int, notify=changed)
    def count(self):
        return len(self._pages)

    @Property(int, notify=changed)
    def index(self):
        return self._index

    @Property(str, notify=changed)
    def currentReader(self):
        return self._pages[self._index].reader if self._pages else ""

    @Property(str, notify=changed)
    def currentText(self):
        return self._pages[self._index].text if self._pages else ""

    @Property(bool, notify=changed)
    def hasColumns(self):
        return bool(self._pages and self._pages[self._index].layout.column_draft)

    @Slot()
    def previewColumns(self):
        if self.hasColumns and self._image and not self.busy:
            self.loaded.emit(self._pages[self._index].layout.column_draft, self.currentReader)

    @Property(bool, notify=changed)
    def canUndo(self):
        return bool(self._history.get(self._index))

    @Slot(result=bool)
    def begin(self):
        app = self.parent()
        item = app.result_model.item_at(app.selectedResultIndex)
        if self.busy or app.converting or not item or not item.outcome.pages:
            return False
        self._source = item.source
        self._version = item.outcome.source_version
        self._pages = item.outcome.pages
        self._expected = item.outcome.markdown
        self._history = {}
        self._tmp = tempfile.TemporaryDirectory(prefix="markitdown-review-")
        self.go(max(0, item.review_hint[1] - 1))
        return True

    @Slot(int)
    def go(self, index):
        if self.busy or not 0 <= index < self.count:
            return
        self._index = index
        self._image = ""
        self.loaded.emit(self.currentText, self.currentReader)
        self.run("preview")

    @Slot(str)
    def run(self, action):
        app = self.parent()
        if self.busy or app.converting:
            return
        if action in ("install", "packs"):
            output = Path()
        elif self._tmp and action in ("preview", "local", *readers.LOCAL_READERS):
            output = Path(self._tmp.name) / "page.png"
            if action != "preview" and not self._image:
                return
        else:
            return
        self.job = ReaderJob(self, action, Path(self._source), self._index,
                             output, app._build_conversion_options(create_asset_root=False), self._version)
        self.job.finished.connect(self._finish)
        self.job.progress.connect(self._setup_progress)
        self._error = False
        self._progress(app.translate("reader_installing" if action in ("install", "packs")
                                    else "reader_working"))
        self.job.start()

    @Slot(str, int)
    def _setup_progress(self, stage, mb):
        text = self.parent().translate(stage)
        self._progress(f"{text} · {mb} MB" if mb else text)

    def _progress(self, text):
        self._changed_value = ""
        self._message = text
        self.changed.emit()

    @Slot()
    def _finish(self):
        job = self.job
        self.job = None
        job.deleteLater()
        self._error = bool(job.error)
        self._message = job.error
        if job.cancelled:
            self._message = self.parent().translate("reader_cancelled")
        elif not job.error:
            if job.action in ("install", "packs"):
                self.setupChanged.emit()
                self._message = self.parent().translate("reader_installed")
            elif job.action == "preview":
                self._image = QUrl.fromLocalFile(str(job.output)).toString()
            elif job.text.strip():
                changes = _changed_signs(self.currentText, job.text)
                if changes:
                    summary = ", ".join(f"{old} → {new}" for old, new in changes[:3])
                    if len(changes) > 3:
                        summary += " …"
                    if len(changes) == 1:
                        self._changed_value = changes[0][1]
                    self._message = self.parent().translate("reader_changed_signs").format(values=summary)
                self.loaded.emit(job.text, job.action)
            else:
                self._error = True
                self._message = self.parent().translate("reader_no_text")
        self.changed.emit()

    @Slot(str, str, result=bool)
    def apply(self, text: str, reader: str):
        if not self._pages or self.busy or text == self.currentText:
            return False
        if not text.strip():
            if self.count == 1:
                return False
            text = ""
        previous = self._pages[self._index]
        if not self._write(pages.Page(text, reader)):
            return False
        self._history.setdefault(self._index, []).append(previous)
        self.resetDraft()
        return True

    @Slot()
    def undo(self):
        if self.canUndo and not self.busy:
            history = self._history[self._index]
            if self._write(history[-1]):
                history.pop()
                self.resetDraft()

    @Slot()
    def resetDraft(self):
        self._changed_value = ""
        self._message = ""
        self._error = False
        self.loaded.emit(self.currentText, self.currentReader)
        self.changed.emit()

    def _write(self, page):
        app = self.parent()
        row = app.result_model.row_for(self._source)
        item = app.result_model.item_at(row)
        if not item or item.outcome.markdown != self._expected or item.outcome.pages != self._pages:
            self._error = True
            self._progress(app.translate("workspace_edit_changed"))
            return False
        parts = list(self._pages)
        parts[self._index] = page
        updated = tuple(parts)
        markdown = pages.assemble(updated)
        if not markdown.strip():
            self._error = True
            self._progress(app.translate("reader_no_text"))
            return False
        if not app.result_model.edit_markdown(row, markdown, pages=updated):
            return False
        self._pages = updated
        self._expected = markdown
        app._sync_review_selection(refresh=True)
        app.resultsChanged.emit()
        return True

    @Slot()
    def cancel(self):
        if self.job:
            self.job.requestInterruption()

    @Slot()
    def end(self):
        if self.busy:
            return
        if self._tmp:
            self._tmp.cleanup()
            self._tmp = None
        self._pages = ()
        self._history = {}
        self._source = self._expected = self._image = self._message = self._changed_value = ""
        self._error = False
        self.changed.emit()
