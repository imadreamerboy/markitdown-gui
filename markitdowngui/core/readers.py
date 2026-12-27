"""Opt-in local OCR. No provider switching or downloads during recognition."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Callable

VISION = "vision"
DOCLING = "docling"
LOCAL_READERS = (VISION, DOCLING)
RESOURCES = Path(__file__).resolve().parents[1] / "resources" / "readers"


def reader_home() -> Path:
    return Path.home() / "Library/Application Support/MarkItDown/Readers"


def vision_supported() -> bool:
    return sys.platform == "darwin" and int(platform.mac_ver()[0].split(".")[0]) >= 26


def docling_supported() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64" and int(
        platform.mac_ver()[0].split(".")[0]
    ) >= 15


_cancel_check: ContextVar[Callable[[], bool] | None] = ContextVar("reader_cancel_check", default=None)


@contextmanager
def interruptible(check: Callable[[], bool]):
    """Scope cancellation to the calling job. CLI conversion does not need Qt."""
    token = _cancel_check.set(check)
    try:
        yield
    finally:
        _cancel_check.reset(token)


def check_cancelled() -> None:
    check = _cancel_check.get()
    if check and check():
        raise InterruptedError("Cancelled.")


def _run(args, *, timeout=120, download=False, on_output: Callable[[bytes], None] | None = None) -> str:
    env = os.environ.copy()
    # Do not let a frozen application's Python or Qt settings leak into helpers.
    for key in ("PYTHONHOME", "PYTHONPATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH"):
        env.pop(key, None)
    env.update(HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_TELEMETRY="1")
    if not download:
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    check_cancelled()
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as proc:
        deadline = time.monotonic() + timeout
        try:
            while True:
                check_cancelled()
                try:
                    stdout, stderr = proc.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired as pending:
                    # communicate() supplies cumulative bytes, even in text mode.
                    if on_output and pending.output:
                        on_output(pending.output)
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"Reader timed out after {timeout} seconds.") from None
        except BaseException:
            proc.kill()
            proc.communicate()
            raise
        check_cancelled()
        if proc.returncode:
            reason = (stderr or stdout).strip()[-600:]
            raise RuntimeError(reason or f"Reader exited with status {proc.returncode}.")
        return stdout


def build_vision(output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    _run(["/usr/bin/xcrun", "swiftc", "-parse-as-library", "-O", "-target",
          f"{platform.machine()}-apple-macos26.0", RESOURCES / "Vision.swift", "-o", output])


def _vision_binary() -> Path:
    if not vision_supported():
        raise RuntimeError("Apple Vision document recognition requires macOS 26 or newer.")
    if getattr(sys, "frozen", False):
        binary = RESOURCES / "vision-reader"
        if not binary.is_file():
            raise RuntimeError("This build does not include Apple Vision. Rebuild with the macOS 26 SDK.")
        return binary
    digest = hashlib.sha256((RESOURCES / "Vision.swift").read_bytes()).hexdigest()[:12]
    binary = reader_home() / f"vision-{platform.machine()}-{digest}"
    if not binary.is_file():
        binary.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=binary.parent) as tmp:
            output = Path(tmp) / "vision-reader"
            build_vision(output)
            output.replace(binary)
    return binary


def _granite() -> Path:
    return reader_home() / "granite-v2-500m-1"


def docling_ready() -> bool:
    root = _granite()
    return (root / "ready").is_file() and (root / "bin/python").is_file() and (
        root / "weights/model.safetensors"
    ).is_file()


def _uv() -> str:
    for folder in (None, "/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin")):
        path = shutil.which("uv", path=folder)
        if path:
            return path
    raise RuntimeError("Install uv from astral.sh/uv, then choose Install Docling again.")


def install_docling(progress: Callable[[str, int], None]) -> None:
    if not docling_supported():
        raise RuntimeError("Granite Docling requires Apple silicon and macOS 15 or newer.")
    if docling_ready():
        return
    uv = _uv()
    root = _granite()
    root.parent.mkdir(parents=True, exist_ok=True)
    progress("reader_setup_python", 0)
    python = root / "bin/python"
    if not python.is_file():
        _run([uv, "--no-config", "venv", "--no-project", "--python", "3.12", root], timeout=600, download=True)
    progress("reader_setup_packages", 0)
    _run([uv, "--no-config", "pip", "install", "--python", python, "--only-binary=:all:",
          "-r", RESOURCES / "requirements-mlx.txt"], timeout=1200, download=True)
    downloaded = 0

    def report(output: bytes):
        nonlocal downloaded
        # Ignore partial records, duplicate polls and unrelated helper output.
        last = output.rpartition(b"\n")[0].rpartition(b"\n")[2]
        number = last.removeprefix(b"MARKITDOWN_BYTES ")
        if last != number and 0 < len(number) < 14 and number.isdigit():
            mb = int(number) // 1_000_000
            if mb > downloaded:
                downloaded = mb
                progress("reader_setup_download", mb)

    progress("reader_setup_download", 0)
    _run([python, "-I", RESOURCES / "granite.py", root / "weights", "--download"],
         timeout=1800, download=True, on_output=report)
    progress("reader_setup_offline", 0)
    _run([python, "-I", RESOURCES / "granite.py", root / "weights", root / "check.json"])
    check_cancelled()
    (root / "ready").touch()


def setup_error(reader: str) -> str:
    if reader == VISION:
        if not vision_supported():
            return "Apple Vision document recognition requires macOS 26 or newer."
        if getattr(sys, "frozen", False) and not (RESOURCES / "vision-reader").is_file():
            return "This build does not include Apple Vision."
    if reader == DOCLING:
        if not docling_supported():
            return "Granite Docling requires Apple silicon and macOS 15 or newer."
        if not docling_ready():
            return "Install Granite Docling in Settings before using it."
    return ""


def check_reader(reader: str) -> str:
    if error := setup_error(reader):
        raise RuntimeError(error)
    if reader == VISION:
        _vision_binary()
        return "Apple Vision is ready."
    read_pages(reader, [])
    return "Granite Docling loaded offline."


def vision_markdown(record: dict) -> str:
    text = record["transcript"]
    start = 0
    blocks = []
    for table in record["tables"]:
        if not table or not table[0] or any(len(row) != len(table[0]) for row in table):
            continue
        # A merged cell occupies several columns, but Vision transcribes it
        # once. Only real cells (including empty ones) consume transcript lines.
        flat = "\n".join(cell for row in table for cell in row if cell is not None)
        index = text.find(flat, start)
        if not flat or index < 0 or text.find(flat, index + len(flat)) >= 0:
            continue
        def escape(cell):
            if cell is None:
                return ""
            return cell.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")
        lines = ["| " + " | ".join(map(escape, row)) + " |" for row in table]
        lines.insert(1, "| " + " | ".join(["---"] * len(table[0])) + " |")
        blocks.extend(text[start:index].strip().splitlines())
        blocks.append("\n".join(lines))
        start = index + len(flat)
    blocks.extend(text[start:].strip().splitlines())
    return "\n\n".join(block for block in blocks if block.strip())


def vision_column_draft(record: dict) -> str:
    """Offer a reversible reading order for separated left-to-right prose columns."""
    import unicodedata

    boxes = record.get("paragraphs")
    if not boxes or record["tables"] or len(boxes) > 200:
        return ""
    text = record["transcript"]
    if len(text) > 16_000 or text != "\n".join(box["text"] for box in boxes):
        return ""
    if any(unicodedata.bidirectional(c) in {"R", "AL"} for c in text):
        return ""

    # Vision uses bottom-left coordinates. Long paragraphs locate the body
    # without capturing a running header or page number at either margin.
    def side(box):
        if box["x"] + box["w"] <= 0.49:
            return 0
        if box["x"] >= 0.51:
            return 1
        return None

    prose = [b for b in boxes if b["w"] >= 0.21 and len(b["text"].split()) >= 7]
    left = [b for b in prose if side(b) == 0]
    right = [b for b in prose if side(b) == 1]
    if min(len(left), len(right)) < 2:
        return ""
    top = [max(b["y"] + b["h"] for b in column) for column in (left, right)]
    bottom = [min(b["y"] for b in column) for column in (left, right)]
    if min(top) - max(bottom) < 0.20:
        return ""
    body = [i for i, b in enumerate(boxes)
            if min(bottom) - 0.01 <= b["y"] + b["h"] / 2 <= max(top) + 0.07]
    if not body:
        return ""
    start, end = body[0], body[-1] + 1
    region = boxes[start:end]
    if len(region) != len(body) or any(side(b) is None for b in region):
        return ""
    ordered = sorted(region, key=side)
    if region == ordered:
        return ""
    transcript = "\n".join(b["text"] for b in boxes[:start] + ordered + boxes[end:])
    return vision_markdown({"transcript": transcript, "tables": []})


@dataclass(frozen=True)
class VisionLayout:
    column_draft: str = ""
    check_cells: bool = False


def vision_layout(record: dict) -> VisionLayout:
    # This is a review hint, not a claim that the cells should contain data.
    # Ignore spanning cells and occasional blanks such as invoice subtotals.
    gaps = any(
        sum("" in row for row in table) >= max(5, len(table) / 5)
        for table in record["tables"]
    )
    return VisionLayout(vision_column_draft(record), gaps)


def read_pages(
    reader: str,
    images: list[Path],
    *,
    on_completed: Callable[[int], None] | None = None,
    on_layout: Callable[[int, VisionLayout], None] | None = None,
) -> list[str]:
    if error := setup_error(reader):
        raise RuntimeError(error)
    completed = 0

    def report(output: bytes):
        nonlocal completed
        marker = b"\n" if reader == VISION else b"MARKITDOWN_PAGE\n"
        count = output.count(marker)
        if on_completed and completed < count <= len(images):
            completed = count
            on_completed(count)

    progress = report if on_completed else None
    if reader == VISION:
        if not images:
            return []
        output = _run([_vision_binary(), *images], timeout=120 * len(images), on_output=progress)
        # Split on LF only. A transcript can contain Unicode line separators.
        records = output.rstrip("\n").split("\n")
        if len(records) != len(images):
            raise RuntimeError("Apple Vision returned an incomplete document.")
        try:
            texts = []
            for index, record in enumerate(records):
                page = json.loads(record)
                texts.append(vision_markdown(page))
                if on_layout:
                    on_layout(index, vision_layout(page))
            return texts
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise RuntimeError("Apple Vision returned an invalid page.") from exc
    if reader != DOCLING:
        raise ValueError(f"Unknown local reader {reader}")
    root = _granite()
    with tempfile.TemporaryDirectory() as tmp:
        result = Path(tmp) / "pages.json"
        _run([root / "bin/python", "-I", RESOURCES / "granite.py", root / "weights",
              result, *images], timeout=120 + 120 * len(images), on_output=progress)
        pages = json.loads(result.read_text(encoding="utf-8"))
        if not isinstance(pages, list) or len(pages) != len(images) or not all(
            isinstance(page, str) for page in pages
        ):
            raise RuntimeError("Docling returned an incomplete document.")
        return pages


def pack_dir() -> Path:
    base = reader_home() if sys.platform == "darwin" else Path.home() / ".markitdown"
    return base / "tessdata"


PACKS = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "deu": "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d",
}


def has_packs(languages: str) -> bool:
    codes = set(languages.split("+"))
    return bool(languages and codes <= PACKS.keys() and all(
        (pack_dir() / f"{code}.traineddata").is_file() for code in codes
    ))


def install_packs() -> None:
    import requests

    revision = "87416418657359cb625c412a48b6e1d6d41c29bd"
    base = pack_dir()
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        for code, digest in PACKS.items():
            filename = f"{code}.traineddata"
            url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{revision}/{filename}"
            check_cancelled()
            checksum = hashlib.sha256()
            with requests.get(url, stream=True, timeout=(10, 15)) as response:
                response.raise_for_status()
                with (Path(tmp) / filename).open("wb") as file:
                    for chunk in response.iter_content(chunk_size=65536):
                        check_cancelled()
                        checksum.update(chunk)
                        file.write(chunk)
            if checksum.hexdigest() != digest:
                raise RuntimeError(f"Incorrect checksum for {filename}.")
        check_cancelled()
        for file in Path(tmp).iterdir():
            file.replace(base / file.name)
