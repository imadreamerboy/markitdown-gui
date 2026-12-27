from pathlib import Path
import json
import plistlib
import subprocess
import sys

from PIL import Image
import pytest

from markitdowngui.core import pages, readers, conversion
from markitdowngui.core.conversion import ConversionOptions, convert_file_with_details
from markitdowngui.core.finder import local_markdown, write_quick_action


def options(reader, **kwargs):
    return ConversionOptions(ocr_enabled=True, ocr_provider=reader, **kwargs)


def test_vision_replaces_only_the_table_and_keeps_signs():
    data = {"transcript": "Title\nName\nChange\nNorth|West\n-8%\nNote\nFooter",
            "tables": [[["Name", "Change"], ["North|West", "-8%"]]]}
    assert readers.vision_markdown(data) == (
        "Title\n\n| Name | Change |\n| --- | --- |\n| North\\|West | -8% |\n\nNote\n\nFooter"
    )


def test_vision_merged_header_keeps_columns_and_empty_cells_without_eating_footnotes():
    record = {
        "transcript": "April\nCurrency\nRate\nUSD\nDollar\n1.23\nJPY\n\n147.10\nSource",
        "tables": [[["Currency", None, "Rate"], ["USD", "Dollar", "1.23"], ["JPY", "", "147.10"]]],
    }
    assert readers.vision_markdown(record) == (
        "April\n\n| Currency |  | Rate |\n| --- | --- | --- |\n"
        "| USD | Dollar | 1.23 |\n| JPY |  | 147.10 |\n\nSource"
    )


def test_vision_marks_repeated_blank_cells_but_excludes_spans_and_occasional_gaps():
    def needs_review(rows):
        return readers.vision_layout({"tables": [rows]}).check_cells

    assert needs_review([["Site", "Cover"], *[["North", ""]] * 6])
    assert not needs_review([["Title", None]] * 6)
    assert not needs_review([["North", ""]] * 4)
    assert not needs_review([["North", ""]] * 5 + [["Lake", "1.5"]] * 30)


def test_vision_shares_one_process_and_checks_page_count(monkeypatch, tmp_path):
    helper = tmp_path / "vision"
    monkeypatch.setattr(readers, "setup_error", lambda _: "")
    monkeypatch.setattr(readers, "_vision_binary", lambda: helper)
    paths = [tmp_path / "first.png", tmp_path / "last.png"]
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return "".join(json.dumps({"transcript": text, "tables": []}, ensure_ascii=False) + "\n"
                       for text in ["A\u2028B", "Channel -8%"])

    monkeypatch.setattr(readers, "_run", run)
    assert readers.read_pages("vision", paths) == ["A\n\nB", "Channel -8%"]
    assert calls == [[helper, *paths]]
    with pytest.raises(RuntimeError, match="incomplete"):
        readers.read_pages("vision", paths[:1])
    monkeypatch.setattr(readers, "_run", lambda *args, **kwargs: "{}\n")
    with pytest.raises(RuntimeError, match="invalid page"):
        readers.read_pages("vision", paths[:1])


@pytest.mark.parametrize("provider", ["vision", "docling"])
def test_page_progress_follows_recognition_not_batch_rendering(monkeypatch, tmp_path, provider):
    source = tmp_path / "input.tif"
    first = Image.new("RGB", (4, 4), "red")
    first.save(source, save_all=True, append_images=[Image.new("RGB", (4, 4), "blue")])
    monkeypatch.setattr(readers, "setup_error", lambda _: "")
    monkeypatch.setattr(readers, "_vision_binary", lambda: tmp_path / "reader")
    events = []
    records = [json.dumps({"transcript": word, "tables": []}) for word in ("One", "Two")]

    def run(args, *, on_output, **kwargs):
        assert events == [(1, 2)]
        marker = records[0].encode() if provider == "vision" else b"MARKITDOWN_PAGE"
        on_output(marker)
        assert events == [(1, 2)]
        on_output(marker + b"\n")
        on_output(marker + b"\n")
        assert events == [(1, 2), (2, 2)]
        if provider == "docling":
            args[4].write_text(json.dumps(["One", "Two"]))
        return "\n".join(records) + "\n"

    monkeypatch.setattr(readers, "_run", run)
    result = convert_file_with_details(str(source), options(provider),
                                       page_progress=lambda n, total: events.append((n, total)))
    assert result.markdown == "One\n\nTwo"


def test_core_does_not_import_qt_or_load_markitdown_for_local_images(tmp_path):
    path = tmp_path / "image.png"
    Image.new("RGB", (10, 10)).save(path)
    subprocess.run([sys.executable, "-c", """
import sys
from markitdowngui.core import readers
from markitdowngui.core.conversion import ConversionOptions, convert_file
readers.read_pages = lambda *args, **kwargs: ['one']
assert convert_file(sys.argv[1], ConversionOptions(ocr_enabled=True, ocr_provider='vision')) == 'one'
assert 'PySide6' not in sys.modules and 'markitdown' not in sys.modules
""", str(path)], cwd=Path(__file__).resolve().parents[2], check=True, timeout=30)


def test_cancel_requests_are_scoped_to_the_current_job():
    readers.check_cancelled()
    with pytest.raises(InterruptedError), readers.interruptible(lambda: True):
        readers.check_cancelled()
    readers.check_cancelled()


@pytest.mark.parametrize("provider", ["vision", "docling", "tesseract"])
def test_no_recognised_text_is_not_a_successful_export(tmp_path, monkeypatch, provider):
    path = tmp_path / "empty.png"
    Image.new("RGB", (20, 20), "white").save(path)
    monkeypatch.setattr(readers, "read_pages", lambda *_, **kwargs: ["  "])
    monkeypatch.setattr(conversion, "read_tesseract_page", lambda *_: "")
    with pytest.raises(ValueError, match="No text recognised"):
        convert_file_with_details(str(path), options(provider))
    with pytest.raises(ValueError, match="Choose a text reader"):
        convert_file_with_details(str(path))


def test_standalone_tesseract_ignores_saved_azure_and_http(tmp_path, monkeypatch):
    path = tmp_path / "scan.png"
    Image.new("RGB", (10, 10)).save(path)
    opts = options("tesseract", ocr_fallback_provider="http", docintel_endpoint="https://invalid.invalid")
    assert opts.normalized_ocr_fallback_provider == "none"
    monkeypatch.setattr(conversion, "_convert_image_with_ocr", lambda *_: pytest.fail("server route"))
    monkeypatch.setattr(conversion, "read_tesseract_page", lambda _path, _opts: "local text")
    result = convert_file_with_details(str(path), opts)
    assert result.pages == (pages.Page("local text", "local"),)
    assert result.backend == "local"

    def fail(*_args):
        raise RuntimeError("local installation failed")

    monkeypatch.setattr(conversion, "read_tesseract_page", fail)
    with pytest.raises(RuntimeError, match="installation failed"):
        convert_file_with_details(str(path), opts)


@pytest.mark.parametrize("provider", readers.LOCAL_READERS)
def test_local_readers_never_inherit_network_or_tesseract_fallback(tmp_path, monkeypatch, provider):
    image = tmp_path / "page.png"
    Image.new("RGB", (10, 10)).save(image)
    def fail(reader, files, *, on_completed=None, on_layout=None):
        assert reader == provider
        raise RuntimeError("local error")
    monkeypatch.setattr(readers, "read_pages", fail)
    opts = options(provider, ocr_fallback_enabled=True, ocr_fallback_provider="http",
                   http_ocr_endpoint="https://invalid.invalid")
    assert opts.normalized_ocr_fallback_provider == "none"
    with pytest.raises(RuntimeError, match="local error"):
        convert_file_with_details(str(image), opts)


def test_docling_is_optional_and_missing_setup_is_explicit(monkeypatch, tmp_path):
    monkeypatch.setattr(readers, "reader_home", lambda: tmp_path)
    monkeypatch.setattr(readers, "docling_supported", lambda: True)
    check = conversion.validate_ocr_setup(options("docling"))
    assert not check.ok and "Install" in check.message
    with pytest.raises(RuntimeError, match="Install"):
        readers.read_pages("docling", [])
    assert not list(tmp_path.iterdir())


def test_tiff_frames_stay_ordered_with_blank_page(tmp_path, monkeypatch):
    file = tmp_path / "input.tif"
    frames = [Image.new("RGB", (4, 4), (v, 0, 0)) for v in (1, 2, 3)]
    frames[0].save(file, save_all=True, append_images=frames[1:])
    def read(reader, paths, *, on_completed=None, on_layout=None):
        assert reader == "docling"
        assert [Image.open(path).getpixel((0, 0))[0] for path in paths] == [1, 2, 3]
        return ["one", "", "three"]
    monkeypatch.setattr(readers, "read_pages", read)
    result = convert_file_with_details(str(file), options("docling"))
    assert result.markdown == "one\n\nthree"
    assert result.pages[1] == pages.Page("", "docling")
    assert result.backend == "docling"


def test_quick_vision_preserves_digital_pdf_and_reads_scanned_body(tmp_path, monkeypatch):
    import pymupdf
    pdf = tmp_path / "pages.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((20, 100), "First page")
    doc.save(pdf)
    opts = options("vision", scans_only=True)
    native = convert_file_with_details(str(pdf))
    assert convert_file_with_details(str(pdf), opts).markdown == native.markdown
    scan = tmp_path / "scan.png"
    Image.new("RGB", (100, 150), "white").save(scan)
    page = doc.new_page()
    page.insert_text((20, 30), "Second page")
    for top in (55, 295, 535):
        page.insert_image(pymupdf.Rect(20, top, 550, top + 240), filename=str(scan), keep_proportion=False)
    doc.save(pdf)
    doc.close()
    calls = []
    def read(reader, files, *, on_completed=None, on_layout=None):
        calls.extend(p.name for p in files)
        return ["Second page\n\nScanned text"]
    monkeypatch.setattr(readers, "read_pages", read)
    output = convert_file_with_details(str(pdf), opts)
    assert calls == ["1.png"]
    assert output.markdown == "First page\n\nSecond page\n\nScanned text"
    assert [part.reader for part in output.pages] == ["native", "vision"]


@pytest.mark.parametrize("line_count", [3, 4, 5])
def test_heading_length_cannot_hide_a_scanned_table(tmp_path, monkeypatch, line_count):
    import pymupdf
    filename = tmp_path / "handover.pdf"
    scan = tmp_path / "table.png"
    Image.new("RGB", (200, 200), "#444444").save(scan)
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((20, 40), "Notes")
        page = pdf.new_page(width=612, height=850)
        for i in range(line_count):
            page.insert_text((37, 45 + i * 16),
                             f"Reading {i}: verify each signed change in the attached image before the final handover.")
        page.insert_image((0, 160, 612, 810), filename=str(scan))
        pdf.save(filename)

    calls = []
    def process(provider, paths, *, on_completed=None, on_layout=None):
        calls.append((provider, [p.name for p in paths]))
        return ["Header\n\nChannel | -8%"]

    monkeypatch.setattr(readers, "read_pages", process)
    progress = []
    output = convert_file_with_details(
        str(filename), options("vision", scans_only=True, fast_pdf_conversion=True, anydoc_conversion=True),
        page_progress=lambda n, total: progress.append((n, total)),
    )
    assert calls == [("vision", ["1.png"])]
    assert [page.reader for page in output.pages] == ["native", "vision"]
    assert "Notes" in output.markdown and "Channel | -8%" in output.markdown
    assert progress == [(1, 2), (2, 2)]
    with pytest.raises(ValueError, match="Page 2 needs text recognition"):
        convert_file_with_details(str(filename))
    assert len(calls) == 1


@pytest.mark.parametrize("reader", ["none", "vision", "tesseract"])
def test_fast_digital_pages_keep_distinct_headings_and_printed_labels(tmp_path, monkeypatch, reader):
    import pymupdf
    filename = tmp_path / "survey.pdf"
    with pymupdf.open() as pdf:
        for i in range(1, 9):
            page = pdf.new_page(width=612, height=790)
            page.insert_text((38, 42), f"Field survey / Sheet {i:03d}", fontsize=17, fontname="hebo")
            for j in range(10):
                page.insert_text((40, 72 + 26 * j), f"A{i:03d}B{j:02d} Depth 3.75 m. Net change -8%. Record at low tide.")
            if i != 4:
                page.insert_text((44, 750), f"Page {i} of 8", fontsize=10)
        pdf.save(filename)

    def unexpected(*args, **kwargs):
        pytest.fail("A digital page must not be sent to a scanner")

    monkeypatch.setattr(readers, "read_pages", unexpected)
    monkeypatch.setattr(conversion, "read_tesseract_page", unexpected)
    opts = ConversionOptions(ocr_enabled=reader != "none", ocr_provider=reader,
                             scans_only=reader == "vision", fast_pdf_conversion=True)
    outcome = convert_file_with_details(str(filename), opts)
    assert outcome.backend == conversion.BACKEND_PDF_INSPECTOR
    assert len(outcome.pages) == 8
    assert outcome.source_version == pages.source_version(filename)
    assert pages.assemble(outcome.pages) == outcome.markdown
    for i, part in enumerate(outcome.pages, start=1):
        assert f"Sheet {i:03d}" in part.text
        assert part.text.count(f"Page {i} of 8") == (0 if i == 4 else 1)
        assert part.text.count("-8%") == 10


@pytest.mark.parametrize("issue", ["missing", "reordered", "ocr", "empty"])
def test_fast_pdf_rejects_incomplete_digital_pages(tmp_path, monkeypatch, issue):
    import pdf_inspector
    from types import SimpleNamespace

    read = [SimpleNamespace(page=i, needs_ocr=False, markdown=f"Section {i}") for i in range(2)]
    if issue == "missing":
        read.pop()
    if issue == "reordered":
        read.reverse()
    if issue == "ocr":
        read[1].needs_ocr = True
    if issue == "empty":
        read[1].markdown = ""
    monkeypatch.setattr(pdf_inspector, "extract_pages_markdown", lambda _: SimpleNamespace(pages=read))
    with pytest.raises(ValueError, match="Turn off Fast PDF"):
        pages.fast_pdf_pages(tmp_path / "file.pdf", (pages.Page("one", "native"), pages.Page("two", "native")))


def test_embedded_text_layer_and_overlapping_logos_do_not_trigger_ocr(tmp_path, monkeypatch):
    import pymupdf
    file = tmp_path / "layer.pdf"
    raster = tmp_path / "background.png"
    Image.new("RGB", (200, 200), "#cccccc").save(raster)
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=400)
        page.insert_image(page.rect, filename=str(raster))
        page.insert_text((50, 180), "Already recognised", render_mode=3)
        page = doc.new_page(width=400, height=400)
        for _ in range(5):
            page.insert_image((10, 10, 180, 180), filename=str(raster))
        page.insert_text((20, 220), "Digital page")
        doc.save(file)
    monkeypatch.setattr(readers, "read_pages", lambda *_, **kwargs: pytest.fail("unnecessary OCR"))
    assert all(page.reader == "native" for page in pages.embedded_pdf_pages(file))
    output = convert_file_with_details(str(file), options("vision", scans_only=True))
    assert output.backend == "native" and "Digital page" in output.markdown


def test_finder_action_passes_selection_as_data(tmp_path):
    if not Path("/bin/sh").is_file():
        pytest.skip("macOS shell")
    command = tmp_path / "test app's executable"
    command.write_text('#!/bin/sh\nprintf "%s\\n" "$@"')
    command.chmod(0o700)
    action = write_quick_action(tmp_path, str(command))
    data = plistlib.loads((action / "Contents/document.wflow").read_bytes())
    script = data["actions"][0]["action"]["ActionParameters"]["COMMAND_STRING"]
    names = ["one two", "three & four", "$HOME.txt"]
    assert subprocess.check_output(["/bin/sh", "-c", script, "sh", *names], text=True).splitlines() == [
        "--copy-markdown", *names,
    ]
    with pytest.raises(ValueError, match="local"):
        local_markdown(["https://example.com"])


def test_vision_column_order_is_only_a_draft_and_preserves_every_paragraph(tmp_path, monkeypatch):
    def paragraph(name, x, y):
        return dict(text=f"{name} This is a sentence on a column of a page.", x=x, y=y, w=.35, h=.08)

    boxes = [dict(text="Title", x=.09, y=.93, w=.6, h=.05),
             paragraph("L1", .08, .68), paragraph("R1", .55, .68),
             paragraph("L2", .08, .27), paragraph("R2", .55, .27),
             dict(text="End", x=.5, y=.04, w=.1, h=.02)]
    record = dict(paragraphs=boxes, transcript="\n".join(b["text"] for b in boxes), tables=[])
    normal = readers.vision_markdown(record)
    alternative = "\n\n".join(boxes[i]["text"] for i in [0, 1, 3, 2, 4, 5])
    assert normal != alternative
    assert readers.vision_column_draft(record) == alternative
    assert not readers.vision_column_draft(dict(record, tables=[[["one", "two"]]]))
    assert not readers.vision_column_draft(dict(record, transcript=record["transcript"] + "\nextra"))
    assert not readers.vision_column_draft(dict(record, paragraphs=[boxes[0], dict(boxes[1], w=.60), *boxes[2:]]))

    image = tmp_path / "input.png"
    Image.new("RGB", (10, 10)).save(image)
    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "_vision_binary", lambda: tmp_path / "helper")
    monkeypatch.setattr(readers, "_run", lambda *args, **kwargs: json.dumps(record) + "\n")
    outcome = convert_file_with_details(str(image), options("vision"))
    assert outcome.pages == (pages.Page(normal, "vision", readers.VisionLayout(alternative)),)
    assert outcome.markdown == normal


def test_ambiguous_vision_table_stays_in_transcript():
    table = [["Name", "Value"], ["A", "B"]]
    record = {"transcript": "Name\nValue\nA\nB\nText\nName\nValue\nA\nB", "tables": [table]}
    result = readers.vision_markdown(record)
    assert "|" not in result and result.count("Name") == 2


def test_transparent_image_is_composited_on_white(tmp_path):
    file = tmp_path / "input.png"
    img = Image.new("RGBA", (12, 12), (0, 0, 0, 0))
    img.putpixel((1, 1), (0, 0, 0, 255))
    img.save(file)
    out = tmp_path / "output.png"
    pages.preview_page(file, 0, out)
    with Image.open(out) as rendered:
        assert rendered.getpixel((1, 1)) == (0, 0, 0)
        assert rendered.getpixel((0, 0)) == (255, 255, 255)


def test_mixed_pdf_keeps_markitdown_structure(monkeypatch, tmp_path):
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((20, 30), "First page")
    doc.new_page().draw_rect(pymupdf.Rect(10, 10, 100, 100), fill=(0, 0, 0))
    file = tmp_path / "mixed.pdf"
    doc.save(file)
    doc.close()
    def native(path, *_args, **_kwargs):
        with pymupdf.open(path) as subset:
            assert len(subset) == 1 and "First page" in subset[0].get_text()
        return "| Site | Value |\n| --- | --- |\n| A | 3 |\n"
    monkeypatch.setattr(conversion, "_convert_with_markitdown_for_session", native)
    monkeypatch.setattr(readers, "read_pages", lambda *_args, **kwargs: ["Scan"])
    result = convert_file_with_details(str(file), options("vision", scans_only=True))
    assert result.markdown.endswith("| A | 3 |\n\nScan")


def test_budget_stops_before_later_pages(tmp_path, monkeypatch):
    from markitdown import ResourceLimitExceeded
    path = tmp_path / "pages.tiff"
    img = Image.new("RGB", (10, 10))
    img.save(path, append_images=[img, img], save_all=True)
    calls = []
    def read(_reader, files, *, on_completed=None, on_layout=None):
        calls.extend(files)
        return ["abcdef"] * len(files)
    monkeypatch.setattr(pages, "MAX_OUTPUT", 5)
    monkeypatch.setattr(readers, "read_pages", read)
    with pytest.raises(ResourceLimitExceeded):
        pages.convert_pages(path, "vision")
    assert len(calls) == 1


def test_finder_sets_utf8_only_for_pbcopy(monkeypatch):
    from markitdowngui import main
    from markitdowngui.core import finder
    monkeypatch.setattr(main.sys, "argv", ["gui", "--copy-markdown", "/a"])
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.setattr(finder, "local_markdown", lambda _paths: "Küste 台灣")
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: calls.append((args, kw)))
    main.main()
    assert calls[0][0] == ["/usr/bin/pbcopy"]
    assert calls[0][1]["input"].decode() == "Küste 台灣"
    assert calls[0][1]["env"]["LC_ALL"] == "en_US.UTF-8"


def test_argument_for_windows_language_dir_has_no_literal_quotes(monkeypatch, tmp_path):
    import pytesseract
    directory = tmp_path / "language data"
    monkeypatch.setattr(readers, "has_packs", lambda _: True)
    monkeypatch.setattr(readers, "pack_dir", lambda: directory)
    monkeypatch.setattr(conversion.sys, "platform", "win32")
    calls = []
    def run(args, **kw):
        assert kw["input"].startswith(b"\x89PNG")
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=b"ok")
    monkeypatch.setattr(subprocess, "run", run)
    assert conversion._run_tesseract_ocr(
        Image.new("RGB", (8, 8)), ConversionOptions(ocr_languages="deu", use_app_tessdata=True),
    ) == "ok"
    assert calls[0][calls[0].index("--tessdata-dir") + 1] == str(directory)


def test_separator_preserves_whole_digital_pdf(monkeypatch, tmp_path):
    import pymupdf
    file = tmp_path / "digital.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((30, 30), "Before")
        doc.new_page()
        doc.new_page().insert_text((30, 30), "After")
        doc.save(file)
    expected = convert_file_with_details(str(file))
    monkeypatch.setattr(readers, "read_pages", lambda *_, **kwargs: pytest.fail("Blank separator sent to OCR"))
    result = convert_file_with_details(str(file), options("vision", scans_only=True))
    assert result.backend == "native"
    assert result.markdown == expected.markdown


def test_filled_form_widget_appears_in_preview_and_ocr(tmp_path, monkeypatch):
    import pymupdf
    file = tmp_path / "form.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=150)
        widget = pymupdf.Widget()
        widget.field_name = "station"
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_value = "Blackwater Station"
        widget.text_fontsize = 22
        widget.rect = pymupdf.Rect(15, 35, 380, 100)
        page.add_widget(widget)
        doc.save(file)
    def assert_ink(path):
        with Image.open(path) as image:
            assert image.crop((45, 105, 1140, 300)).convert("L").getextrema()[0] < 30
    preview = tmp_path / "preview.png"
    pages.preview_page(file, 0, preview)
    assert_ink(preview)
    def read(_reader, files, *, on_completed=None, on_layout=None):
        assert_ink(files[0])
        return ["Blackwater Station"]
    monkeypatch.setattr(readers, "read_pages", read)
    assert pages.convert_pages(file, "vision", scans_only=True)[0].text == "Blackwater Station"


def test_install_ignores_project_uv_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "reader_home", lambda: tmp_path)
    monkeypatch.setattr(readers, "docling_supported", lambda: True)
    monkeypatch.setattr(readers, "_uv", lambda: "uv")
    commands = []
    def run(command, **_kwargs):
        commands.append(command)
        if "venv" in command:
            command[-1].mkdir()
        if "--download" in command:
            for output in (b"log\n", b"MARKITDOWN_BYTES 12345678", b"MARKITDOWN_BYTES 12345678\n",
                           b"MARKITDOWN_BYTES 12345678\nMARKITDOWN_BYTES 234"):
                _kwargs["on_output"](output)
    monkeypatch.setattr(readers, "_run", run)
    progress = []
    readers.install_docling(lambda stage, size: progress.append((stage, size)))
    assert progress == [
        ("reader_setup_python", 0), ("reader_setup_packages", 0),
        ("reader_setup_download", 0), ("reader_setup_download", 12), ("reader_setup_offline", 0),
    ]
    assert [cmd[:3] for cmd in commands if cmd[0] == "uv"] == [
        ["uv", "--no-config", "venv"], ["uv", "--no-config", "pip"],
    ]


def test_cancelled_pack_download_does_not_replace_language_data(tmp_path, monkeypatch):
    import hashlib
    import requests
    from contextlib import contextmanager
    from types import SimpleNamespace
    original = tmp_path / "eng.traineddata"
    original.write_bytes(b"original")
    monkeypatch.setattr(readers, "pack_dir", lambda: tmp_path)
    monkeypatch.setattr(readers, "PACKS", dict.fromkeys(("eng", "deu"), hashlib.sha256(b"text").hexdigest()))
    cancelled = False
    @contextmanager
    def download(url, **kwargs):
        assert kwargs["stream"]
        def chunks(chunk_size):
            nonlocal cancelled
            yield b"text"
            cancelled = url.endswith("deu.traineddata")
        yield SimpleNamespace(raise_for_status=lambda: None, iter_content=chunks)
    def check():
        if cancelled:
            raise InterruptedError("Cancelled")
    monkeypatch.setattr(requests, "get", download)
    monkeypatch.setattr(readers, "check_cancelled", check)
    with pytest.raises(InterruptedError):
        readers.install_packs()
    assert list(tmp_path.iterdir()) == [original]
    assert original.read_bytes() == b"original"


@pytest.mark.parametrize("selected", [False, True])
def test_probe_recognition_and_review_share_pack_selection(monkeypatch, tmp_path, selected):
    import pytesseract
    import shlex
    seen = []
    monkeypatch.setattr(readers, "pack_dir", lambda: tmp_path)
    for code in readers.PACKS:
        (tmp_path / f"{code}.traineddata").touch()
    opts = ConversionOptions(ocr_languages="eng+deu", use_app_tessdata=selected)
    monkeypatch.setattr(conversion.shutil, "which", lambda *_: "tesseract")
    def run(command, **kwargs):
        seen.append(command)
        output = "eng\ndeu" if "--list-langs" in command else b"ok"
        return subprocess.CompletedProcess(command, 0, stdout=output)
    def recognize(_image, **kwargs):
        seen.append(shlex.split(kwargs.get("config", "")))
        return "ok"
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(pytesseract, "image_to_string", recognize)
    monkeypatch.setattr(readers, "_run", lambda command, **kw: seen.append(command) or "ok")
    conversion._test_tesseract(opts)
    conversion._run_tesseract_ocr(Image.new("RGB", (10, 10)), opts)
    conversion.read_tesseract_page(tmp_path / "render.png", opts)
    assert len(seen) == 3
    for args in seen:
        assert ("--tessdata-dir" in args) == selected, args
        if selected:
            assert args[args.index("--tessdata-dir") + 1] == str(tmp_path)
