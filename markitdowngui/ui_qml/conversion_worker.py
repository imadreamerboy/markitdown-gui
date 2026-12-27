"""Qt signals and interruption for the serial conversion queue."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from markitdowngui.core import conversion, readers
from markitdowngui.core.conversion import ConversionOptions, ConversionOutcome
from markitdowngui.core.input_sources import is_web_url


class ConversionWorker(QThread):
    progress = Signal(int, str)
    itemStarted = Signal(str)
    pageStarted = Signal(int, int)
    itemFinished = Signal(str, object, bool)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(
        self,
        files: list[str],
        batch_size: int = 1,
        options: ConversionOptions | None = None,
    ):
        super().__init__()
        self.files = files
        # Retained for callers/settings profiles created before serial scheduling.
        # A batch boundary never produced concurrency, so it no longer affects work.
        self.batch_size = batch_size
        self.options = options or ConversionOptions()
        self.failed_files: set[str] = set()
        self.unattempted_files: set[str] = set()
        self.processing_backends: dict[str, str] = {}
        self.is_paused = False
        self.is_cancelled = False

    def run(self) -> None:
        with readers.interruptible(self.isInterruptionRequested):
            self._convert()

    def _convert(self) -> None:
        results: dict[str, ConversionOutcome] = {}
        self.failed_files = set()
        self.unattempted_files = set()
        self.processing_backends = {}
        markitdown_session = conversion.MarkItDownSession()
        defuddle_rate_limited = False

        for index, file_path in enumerate(self.files):
            while self.is_paused:
                if self.is_cancelled:
                    break
                self.msleep(100)
            if self.is_cancelled:
                break

            failed = False
            try:
                if defuddle_rate_limited and is_web_url(file_path):
                    self.unattempted_files.add(file_path)
                    raise RuntimeError(
                        "Not attempted because Defuddle rate-limited an earlier URL. Retry this URL later."
                    )
                self.itemStarted.emit(file_path)
                outcome = conversion.convert_file_with_details(
                    file_path,
                    self.options,
                    markitdown_session=markitdown_session,
                    page_progress=self.pageStarted.emit,
                )
                self.processing_backends[file_path] = outcome.backend
            except Exception as exc:
                if isinstance(exc, InterruptedError) and self.is_cancelled:
                    break
                failed = True
                self.failed_files.add(file_path)
                if isinstance(exc, conversion.DefuddleRateLimitError):
                    defuddle_rate_limited = True
                outcome = ConversionOutcome(markdown=conversion.format_conversion_error(file_path, exc))

            results[file_path] = outcome
            self.itemFinished.emit(file_path, outcome, failed)
            progress = int((index + 1) / len(self.files) * 100)
            self.progress.emit(progress, file_path)

        self.finished.emit(results)
