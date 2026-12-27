from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import cached_property

from PySide6.QtCore import QAbstractListModel, QModelIndex, QSortFilterProxyModel, Qt, Signal, Slot

from markitdowngui.core.conversion import ConversionAsset, ConversionOutcome
from markitdowngui.core.pages import Page
from markitdowngui.core.input_sources import is_web_url, source_display_name


_LINK_TARGET = re.compile(r"\]\([^()\n]*\)")
_HAN_CHARACTER = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_WORD = re.compile(r"[^\W_]+(?:[.'’-][^\W_]+)*")


@dataclass(frozen=True)
class QueueItem:
    source: str
    display_name: str = ""

    @property
    def name(self) -> str:
        return self.display_name or source_display_name(self.source)

    @property
    def kind(self) -> str:
        return "URL" if is_web_url(self.source) else "File"


@dataclass(frozen=True)
class ResultItem:
    source: str
    outcome: ConversionOutcome
    failed: bool = False
    display_name: str = ""
    original_markdown: str | None = None

    @property
    def edited(self) -> bool:
        return self.original_markdown is not None

    @property
    def export_assets(self) -> list[ConversionAsset]:
        if not self.edited:
            return self.outcome.assets
        return [
            asset for asset in self.outcome.assets
            if asset.preview_markdown_path and asset.preview_markdown_path in self.outcome.markdown
        ]

    @property
    def name(self) -> str:
        return self.display_name or source_display_name(self.source)

    @property
    def backend_label(self) -> str:
        labels = {
            "vision": "Apple Vision",
            "docling": "Granite Docling",
            "azure": "Azure OCR",
            "defuddle": "Defuddle",
            "glmocr": "GLM-OCR",
            "http-ocr": "HTTP OCR",
            "local": "Tesseract",
            "native": "Native",
            "anydoc": "anydoc",
            "docx-images": "DOCX assets",
            "pdf-images": "PDF assets",
            "pdf-inspector": "Fast PDF",
        }
        return labels.get(self.outcome.backend, self.outcome.backend or "Native")

    @property
    def backend_key(self) -> str:
        keys = {
            "azure": "conversion_backend_azure",
            "defuddle": "conversion_backend_defuddle",
            "glmocr": "conversion_backend_glmocr",
            "http-ocr": "conversion_backend_http_ocr",
            "local": "conversion_backend_local",
            "native": "conversion_backend_native",
            "anydoc": "conversion_backend_anydoc",
            "docx-images": "conversion_backend_docx_images",
            "pdf-images": "conversion_backend_pdf_images",
            "pdf-inspector": "conversion_backend_pdf_inspector",
        }
        return keys.get(self.outcome.backend, "")

    @cached_property
    def review_hint(self) -> tuple[str, int]:
        """Return one translation key and page number. Unread scans come first."""
        hint = ("", 0)
        for number, page in enumerate(self.outcome.pages, start=1):
            if page.reader != "native" and not page.text.strip():
                return "reader_empty_scan", number
            if not hint[1]:
                if page.layout.check_cells:
                    hint = ("reader_table_gaps", number)
                elif page.layout.column_draft:
                    hint = ("reader_column_page", number)
        return hint

    @cached_property
    def word_count(self) -> int:
        # Estimate text volume without rendering every document in the batch.
        # Keep link labels, ignore Markdown separators, and count Han characters
        # individually in text which does not use spaces between words.
        text = _LINK_TARGET.sub("] ", self.outcome.markdown)
        text, han_count = _HAN_CHARACTER.subn(" ", text)
        return han_count + sum(1 for _ in _WORD.finditer(text))


class QueueModel(QAbstractListModel):
    SourceRole = Qt.ItemDataRole.UserRole + 1
    NameRole = SourceRole + 1
    KindRole = SourceRole + 2
    StatusRole = SourceRole + 3

    def __init__(self, results: ResultModel | None = None) -> None:
        super().__init__()
        self._items: list[QueueItem] = []
        self._rows: dict[str, int] = {}
        self._results = results
        if results is not None:
            results.outcomeChanged.connect(self._outcome_changed)
            results.modelReset.connect(self._refresh_statuses)

    def _outcome_changed(self, source: str) -> None:
        row = self._rows.get(source)
        if row is not None:
            index = self.index(row, 0)
            self.dataChanged.emit(index, index, [self.StatusRole])

    def _refresh_statuses(self) -> None:
        if self._items:
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(self._items) - 1, 0), [self.StatusRole]
            )

    def pending_sources(self) -> list[str]:
        return [
            item.source for item in self._items
            if self._results is None or self._results.row_for(item.source) < 0
        ]

    def contains(self, source: str) -> bool:
        return source in self._rows

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._items):
            return None

        item = self._items[index.row()]
        if role in {Qt.ItemDataRole.DisplayRole, self.NameRole}:
            return item.name
        if role == self.SourceRole:
            return item.source
        if role == self.KindRole:
            return item.kind
        if role == self.StatusRole:
            if self._results is not None:
                result = self._results.item_at(self._results.row_for(item.source))
                if result:
                    return "failed" if result.failed else "ready"
            return "pending"
        return None

    def roleNames(self) -> dict[int, bytes]:
        return {
            self.SourceRole: b"source",
            self.NameRole: b"name",
            self.KindRole: b"kind",
            self.StatusRole: b"conversionState",
        }

    def add_sources(
        self,
        sources: list[str],
        *,
        display_names: dict[str, str] | None = None,
    ) -> int:
        """Add unique sources, keeping an optional per-source display label."""

        labels = display_names or {}
        new_items: list[QueueItem] = []
        for source in dict.fromkeys(sources):
            if source in self._rows:
                continue
            new_items.append(QueueItem(source, labels.get(source, "")))
        if not new_items:
            return 0

        start = len(self._items)
        self.beginInsertRows(QModelIndex(), start, start + len(new_items) - 1)
        self._items.extend(new_items)
        self._rows.update((item.source, row) for row, item in enumerate(new_items, start))
        self.endInsertRows()
        return len(new_items)

    def remove(self, row: int) -> None:
        if not 0 <= row < len(self._items):
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        self._items.pop(row)
        self._rows = {item.source: i for i, item in enumerate(self._items)}
        self.endRemoveRows()

    def clear(self) -> None:
        if not self._items:
            return
        self.beginResetModel()
        self._items.clear()
        self._rows.clear()
        self.endResetModel()

    def sources(self) -> list[str]:
        return [item.source for item in self._items]


class ResultModel(QAbstractListModel):
    SourceRole = Qt.ItemDataRole.UserRole + 1
    NameRole = SourceRole + 1
    BackendRole = SourceRole + 2
    FailedRole = SourceRole + 3
    WordCountRole = SourceRole + 4
    BackendKeyRole = SourceRole + 5
    IncludedRole = SourceRole + 6
    EditedRole = SourceRole + 7
    ResultIndexRole = SourceRole + 8
    SavedRole = SourceRole + 9
    ReviewHintRole = SourceRole + 10

    outcomeChanged = Signal(str)
    selectionChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._items: list[ResultItem] = []
        self._rows: dict[str, int] = {}
        self._included: set[str] = set()
        self.unsaved_sources: set[str] = set()
        self._saved_outputs: dict[str, set[str]] = {}
        self._include_new = True
        self.included_words = 0
        self.failed_count = 0

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._items):
            return None

        item = self._items[index.row()]
        if role in {Qt.ItemDataRole.DisplayRole, self.NameRole}:
            return item.name
        if role == self.SourceRole:
            return item.source
        if role == self.BackendRole:
            return item.backend_label
        if role == self.BackendKeyRole:
            return item.backend_key
        if role == self.FailedRole:
            return item.failed
        if role == self.WordCountRole:
            return item.word_count
        if role == self.IncludedRole:
            return item.source in self._included
        if role == self.EditedRole:
            return item.edited
        if role == self.ResultIndexRole:
            return index.row()
        if role == self.SavedRole:
            return not item.failed and item.source not in self.unsaved_sources
        if role == self.ReviewHintRole:
            key, page = item.review_hint
            return {"key": key, "page": page}
        return None

    def roleNames(self) -> dict[int, bytes]:
        return {
            self.SourceRole: b"source",
            self.NameRole: b"name",
            self.BackendRole: b"backend",
            self.FailedRole: b"failed",
            self.WordCountRole: b"wordCount",
            self.IncludedRole: b"included",
            self.EditedRole: b"edited",
            self.ResultIndexRole: b"resultIndex",
            self.SavedRole: b"saved",
            self.ReviewHintRole: b"reviewHint",
            self.BackendKeyRole: b"backendKey",
        }

    def set_results(
        self,
        results: dict[str, ConversionOutcome],
        failed_sources: set[str] | None = None,
        *,
        display_names: dict[str, str] | None = None,
    ) -> None:
        failed_sources = failed_sources or set()
        labels = display_names or {}
        items = [
            ResultItem(
                source,
                outcome,
                source in failed_sources,
                labels.get(source, ""),
            )
            for source, outcome in results.items()
        ]
        self._reset(items, include_all=True)

    def _reset(self, items: list[ResultItem], *, include_all: bool) -> None:
        self.beginResetModel()
        self._items = items
        self._rows = {item.source: row for row, item in enumerate(items)}
        self.failed_count = sum(item.failed for item in items)
        if include_all:
            self._include_new = True
            self._included = {item.source for item in items if not item.failed}
            self.unsaved_sources = self._included.copy()
            self._saved_outputs.clear()
        else:
            self._included.intersection_update(self._rows)
            self.unsaved_sources.intersection_update(self._rows)
        self.included_words = sum(item.word_count for item in self.included_items())
        self.endResetModel()
        self.selectionChanged.emit()

    @property
    def included_count(self) -> int:
        return len(self._included)

    def included_items(self) -> list[ResultItem]:
        return [item for item in self._items if item.source in self._included]

    def record_exports(self, outputs: dict[str, set[str]]) -> bool:
        """Track which current results still have a copy after each successful write."""
        self._saved_outputs.update(outputs)
        saved = set().union(*self._saved_outputs.values())
        unsaved = {
            item.source for item in self._items if not item.failed and item.source not in saved
        }
        changed = unsaved ^ self.unsaved_sources
        if not changed:
            return False
        self.unsaved_sources = unsaved
        rows = [self._rows[source] for source in changed]
        self.dataChanged.emit(
            self.index(min(rows), 0), self.index(max(rows), 0), [self.SavedRole]
        )
        return True

    def _forget_exports(self, sources: set[str]) -> None:
        # A previous export contains an earlier revision of an edited result.
        for path, saved in list(self._saved_outputs.items()):
            saved.difference_update(sources)
            if not saved:
                del self._saved_outputs[path]

    def row_for(self, source: str) -> int:
        return self._rows.get(source, -1)

    def set_included(self, row: int, included: bool) -> None:
        item = self.item_at(row)
        if not item or item.failed or (item.source in self._included) == included:
            return
        if included:
            self._included.add(item.source)
            self.included_words += item.word_count
        else:
            self._included.remove(item.source)
            self.included_words -= item.word_count
        self._include_new = self.included_count == len(self._items) - self.failed_count
        index = self.index(row, 0)
        self.dataChanged.emit(index, index, [self.IncludedRole])
        self.selectionChanged.emit()

    def include_sources(self, sources: set[str] | None) -> None:
        """None selects all, including later completions. A set is an exact snapshot."""
        self._include_new = sources is None
        self._included = {
            item.source for item in self._items
            if not item.failed and (sources is None or item.source in sources)
        }
        self.included_words = sum(item.word_count for item in self.included_items())
        if self._items:
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(self._items) - 1, 0), [self.IncludedRole]
            )
        self.selectionChanged.emit()

    def edit_markdown(
        self, row: int, markdown: str, *, pages: tuple[Page, ...] = (),
    ) -> bool:
        item = self.item_at(row)
        if not item or item.failed or item.outcome.markdown == markdown:
            return False
        original = item.original_markdown if item.edited else item.outcome.markdown
        if not pages and len(item.outcome.pages) == 1:
            pages = (replace(item.outcome.pages[0], text=markdown),)
        updated = replace(
            item,
            # Free-form document edits invalidate page offsets. Never reassemble
            # old pages over a more recent edit.
            outcome=replace(item.outcome, markdown=markdown, pages=pages),
            original_markdown=None if markdown == original else original,
        )
        self._items[row] = updated
        self._forget_exports({item.source})
        self.unsaved_sources.add(item.source)
        if item.source in self._included:
            self.included_words += updated.word_count - item.word_count
        index = self.index(row, 0)
        self.dataChanged.emit(index, index)
        self.selectionChanged.emit()
        return True

    def add_result(
        self,
        source: str,
        outcome: ConversionOutcome,
        *,
        failed: bool = False,
        display_name: str = "",
    ) -> None:
        """Append or replace one completed conversion without resetting the model."""
        item = ResultItem(source, outcome, failed, display_name)
        row = self.row_for(source)
        existing = self.item_at(row)
        include = self._include_new
        if existing is None:
            row = len(self._items)
            self.beginInsertRows(QModelIndex(), row, row)
            self._rows[source] = row
            self._items.append(item)
        else:
            if not existing.failed:
                include = source in self._included
                self._forget_exports({source})
            self.failed_count -= int(existing.failed)
            if source in self._included:
                self.included_words -= existing.word_count
                self._included.remove(source)
            self._items[row] = item

        self.failed_count += int(failed)
        if failed:
            self.unsaved_sources.discard(source)
        else:
            self.unsaved_sources.add(source)
        if not failed and include:
            self._included.add(source)
            self.included_words += item.word_count
        if existing is None:
            self.endInsertRows()
        else:
            index = self.index(row, 0)
            self.dataChanged.emit(index, index)
        self.outcomeChanged.emit(source)
        self.selectionChanged.emit()

    def remove_sources(self, sources: set[str]) -> None:
        remaining = [item for item in self._items if item.source not in sources]
        if len(remaining) != len(self._items):
            self._forget_exports(sources)
            self._reset(remaining, include_all=not remaining)

    def clear(self) -> None:
        if self._items:
            self._reset([], include_all=True)

    def item_at(self, row: int) -> ResultItem | None:
        if not 0 <= row < len(self._items):
            return None
        return self._items[row]

    def items(self) -> list[ResultItem]:
        return list(self._items)


class ResultFilter(QSortFilterProxyModel):
    """Filter the review list without changing export membership or source order."""

    ExcerptRole = ResultModel.ReviewHintRole + 1

    def __init__(self, results: ResultModel) -> None:
        super().__init__()
        self.results = results
        self.query = ""
        self.failed_only = False
        self._pattern: re.Pattern | None = None
        self._ascii_query: str | None = None
        self.setSourceModel(results)

    def roleNames(self) -> dict[int, bytes]:
        return {**self.results.roleNames(), self.ExcerptRole: b"excerpt"}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if role == self.ExcerptRole:
            return self.excerpt(self.mapToSource(index).row())
        return super().data(index, role)

    def set_filter(self, query: str, failed_only: bool) -> None:
        self.beginFilterChange()
        self.query = query
        self.failed_only = failed_only
        needle = query.strip()
        self._pattern = re.compile(re.escape(needle), re.IGNORECASE) if needle else None
        self._ascii_query = needle.lower() if needle and needle.isascii() else None
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        if self.rowCount():
            self.dataChanged.emit(
                self.index(0, 0), self.index(self.rowCount() - 1, 0), [self.ExcerptRole]
            )

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:
        item = self.results.item_at(row)
        if not item or (self.failed_only and not item.failed):
            return False
        if self._pattern is None or self._pattern.search(item.name):
            return True
        text = item.outcome.markdown
        # A literal ASCII search avoids the regex engine's per-character case
        # mapping. Unicode matches, snippets and UTF-16 offsets share one regex.
        if self._ascii_query is not None and text.isascii():
            return self._ascii_query in text.lower()
        return self._pattern.search(text) is not None

    def excerpt(self, row: int) -> str:
        item = self.results.item_at(row)
        if not item or item.failed or not self._pattern:
            return ""
        text = item.outcome.markdown
        match = self._pattern.search(text)
        if not match:
            return ""
        start = max(0, match.start() - 18)
        end = min(len(text), match.end() + 50)
        snippet = " ".join(text[start:end].split())
        return ("…" if start else "") + snippet + ("…" if end < len(text) else "")

    @Slot(str, result="QVariantList")
    def matchOffsets(self, text: str) -> list[int]:
        """Apply the list's case matching to the displayed text, in Qt UTF-16 units."""
        if not self._pattern:
            return []
        positions = []
        previous = extra_units = 0
        for match in self._pattern.finditer(text):
            start = match.start()
            if not text.isascii():
                units = len(text[previous:start].encode("utf-16-le")) // 2
                extra_units += units - (start - previous)
                previous = start
            positions.append(start + extra_units)
        return positions

    def source_row(self, row: int) -> int:
        return self.mapToSource(self.index(row, 0)).row()

    def visible_row(self, row: int) -> int:
        return self.mapFromSource(self.results.index(row, 0)).row()
