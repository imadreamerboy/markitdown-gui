"""Page boundaries are captured during conversion, never guessed from Markdown."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import tempfile

from . import readers

MAX_PAGE_TEXT = 100_000
MAX_OUTPUT = 10_000_000


def _limit(message: str):
    # Importing the document stack on every local image adds to cold start.
    from markitdown import ResourceLimitExceeded

    raise ResourceLimitExceeded(message)


@dataclass(frozen=True)
class Page:
    text: str
    reader: str
    layout: readers.VisionLayout = readers.VisionLayout()


def source_version(path: Path) -> tuple[int, int, int]:
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def assemble(pages: tuple[Page, ...]) -> str:
    return "\n\n".join(page.text for page in pages if page.text)


@contextmanager
def open_source(path: Path):
    if path.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        if path.stat().st_size > 256 * 1024 * 1024:
            _limit("This PDF exceeds 256 MiB. Split it before converting.")
        with closing(pdfium.PdfDocument(path)) as pdf:
            pdf.init_forms()  # Must precede even the page count for filled widgets.
            yield pdf, len(pdf)
    else:
        from PIL import Image

        with Image.open(path) as image:
            yield image, image.n_frames if image.format == "TIFF" else 1


def _render(source, index: int, is_pdf: bool):
    from PIL import Image, ImageOps

    if is_pdf:
        with closing(source[index]) as page:
            width, height = page.get_size()
            scale = min(3.0, 3600 / max(width, height))
            with closing(page.render(scale=scale)) as bitmap:
                return bitmap.to_pil().convert("RGB")
    source.seek(index)
    frame = ImageOps.exif_transpose(source)
    if "A" in frame.getbands() or "transparency" in frame.info:
        with frame.convert("RGBA") as rgba:
            opaque = Image.new("RGB", rgba.size, "white")
            opaque.paste(rgba, mask=rgba.getchannel("A"))
            return opaque
    return frame.convert("RGB")


def preview_page(path: Path, index: int, output: Path) -> None:
    with open_source(path) as (source, count):
        if not 0 <= index < count:
            raise RuntimeError("The page is no longer available.")
        with _render(source, index, path.suffix.lower() == ".pdf") as image:
            image.save(output, "PNG")


def _has_scanned_body(page, text) -> bool:
    """Look for a large image or tiled scan without a selectable text layer.

    Measure coverage on a small mask so repeated images and off-page objects
    do not add up to a scan. Check the interior to ignore page numbers and
    captions printed across the edge of a scan.
    """
    from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

    width, height = page.get_size()
    mask = None
    for image in page.get_objects(filter=[FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = image.get_bounds()
        left, bottom = max(0, left), max(0, bottom)
        right, top = min(width, right), min(height, top)
        if right <= left or top <= bottom:
            continue
        dx, dy = (right - left) / 10, (top - bottom) / 10
        if text.get_text_bounded(left + dx, bottom + dy, right - dx, top - dy).strip():
            continue
        if mask is None:
            from PIL import Image
            mask = Image.new("L", (64, 64))
        mask.paste(255, (
            round(left / width * 64), round(bottom / height * 64),
            round(right / width * 64), round(top / height * 64),
        ))
        if mask.histogram()[255] >= 0.4 * 64 * 64:
            return True
    return False


def _native_text(pdf, index: int) -> str:
    with closing(pdf[index]) as page, closing(page.get_textpage()) as text:
        if text.count_chars() > MAX_PAGE_TEXT:
            _limit("PDF page exceeds the text limit.")
        content = text.get_text_bounded().replace("\r\n", "\n").replace("\xa0", " ").strip()
        return "" if content and _has_scanned_body(page, text) else content


def embedded_pdf_pages(path: Path) -> tuple[Page, ...]:
    """Verify that a text-only export would not silently skip a scan."""
    parts = []
    size = 0
    with open_source(path) as (pdf, count):
        for index in range(count):
            readers.check_cancelled()
            text = _native_text(pdf, index)
            size += len(text)
            if size > 2_000_000:
                _limit("PDF exceeds the text limit.")
            if not text:
                with _render(pdf, index, True) as image:
                    if image.getextrema() != ((255, 255),) * 3:
                        raise ValueError(f"Page {index + 1} needs text recognition. Choose a reader and retry.")
            parts.append(Page(text, "native"))
    return tuple(parts)


def fast_pdf_pages(path: Path, embedded: tuple[Page, ...]) -> tuple[Page, ...]:
    """Keep distinct headings and printed page labels omitted by document-wide extraction."""
    from pdf_inspector import extract_pages_markdown

    readers.check_cancelled()
    result = extract_pages_markdown(str(path))
    count = len(embedded)
    if len(result.pages) != count:
        raise ValueError("Fast PDF returned the wrong page count. Turn off Fast PDF and retry.")
    parts = []
    size = 0
    for index, (page, source) in enumerate(zip(result.pages, embedded, strict=True)):
        readers.check_cancelled()
        text = (page.markdown or "").strip()
        if page.page != index or page.needs_ocr or (source.text and not text):
            raise ValueError(f"Fast PDF could not read page {index + 1}. Turn off Fast PDF and retry.")
        # A printed label must actually be present and match both page numbers.
        # Never synthesise a footer for a document that has none.
        last_line = source.text.rpartition("\n")[2].strip()
        if last_line and last_line not in text and re.fullmatch(
            rf"(?:[^\W\d_]{{1,12}}\.?\s*)?0*{index + 1}\s*(?:/|[^\W\d_]{{1,6}})\s*0*{count}",
            last_line,
        ):
            text += "\n\n" + last_line
        size += len(text) + (2 if index else 0)
        if len(text) > MAX_PAGE_TEXT or size > MAX_OUTPUT:
            _limit("Fast PDF exceeds the text limit.")
        parts.append(Page(text, "native"))
    return tuple(parts)


def convert_pages(
    path: Path, reader: str, *, scans_only: bool = False,
    native_page: Callable[[Path], str] | None = None,
    read_single: Callable[[Path], str] | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[Page, ...]:
    """With scans_only, classify by the presence of embedded text before OCR."""
    is_pdf = path.suffix.lower() == ".pdf"
    pages: list[Page] = []
    with open_source(path) as (source, count), tempfile.TemporaryDirectory() as tmp:
        if not count:
            raise ValueError("This document has no pages.")
        pending: list[int] = []
        paths: list[Path] = []
        chars = 0
        output_size = 0

        def batch_progress(completed: int):
            if progress and completed < len(pending):
                progress(pending[completed] + 1, count)

        for index in range(count):
            readers.check_cancelled()
            if progress and count > 1 and not pending:
                progress(index + 1, count)
            native = _native_text(source, index) if is_pdf and scans_only else ""
            chars += len(native)
            output_size += len(native) + (2 if index else 0)
            if output_size > MAX_OUTPUT:
                _limit("OCR exceeds the output limit.")
            if chars > 2_000_000:
                _limit("PDF exceeds the text limit.")
            pages.append(Page(native, "native" if native else reader))
            if not native:
                filename = Path(tmp) / f"{index}.png"
                with _render(source, index, is_pdf) as image:
                    # A white separator has no text to recognise. Keep it on
                    # the native path without dropping its page number.
                    if is_pdf and scans_only and image.getextrema() == ((255, 255),) * 3:
                        pages[index] = Page("", "native")
                    else:
                        image.save(filename, "PNG", compress_level=1)
                        paths.append(filename)
                        pending.append(index)
            # Share a helper across pages, but check the result after each
            # page as we approach the output limit. Tesseract reads one page.
            batch = 4 if reader == readers.VISION else 12
            if read_single or MAX_OUTPUT - output_size < batch * MAX_PAGE_TEXT:
                batch = 1
            if paths and (len(paths) >= batch or index + 1 == count):
                layouts: dict[int, readers.VisionLayout] = {}
                if read_single:
                    texts = [read_single(paths[0])]
                else:
                    texts = readers.read_pages(
                        reader, paths,
                        on_completed=batch_progress if progress and len(paths) > 1 else None,
                        on_layout=layouts.__setitem__ if reader == readers.VISION else None,
                    )
                for position, (number, text) in enumerate(zip(pending, texts, strict=True)):
                    output_size += len(text)
                    if output_size > MAX_OUTPUT:
                        _limit("OCR exceeds the output limit.")
                    pages[number] = Page(text, reader, layouts.get(position, readers.VisionLayout()))
                for file in paths:
                    file.unlink()
                pending.clear()
                paths.clear()
        # For a mixed document, preserve MarkItDown's table and form formatting
        # on each digital page. A fully digital PDF is converted once as a whole.
        if is_pdf and native_page and any(part.reader != "native" for part in pages):
            import pypdfium2 as pdfium
            single = Path(tmp) / "native.pdf"
            for index, part in enumerate(pages):
                if part.reader != "native" or not part.text:
                    continue
                readers.check_cancelled()
                with closing(pdfium.PdfDocument.new()) as subset:
                    subset.import_pages(source, pages=[index])
                    subset.save(single)
                text = native_page(single).rstrip("\r\n\f")
                output_size += len(text) - len(part.text)
                if output_size > MAX_OUTPUT:
                    _limit("OCR exceeds the output limit.")
                pages[index] = Page(text, "native")
    return tuple(pages)
