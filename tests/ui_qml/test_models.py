from PySide6.QtCore import Qt

from markitdowngui.core.conversion import ConversionOutcome
from markitdowngui.ui_qml.models import QueueModel, ResultFilter, ResultModel


def test_search_fast_path_keeps_literal_matching_and_unicode_offsets():
    model = ResultModel()
    model.set_results({
        "first.txt": ConversionOutcome("Notes [S]"),
        "second.txt": ConversionOutcome("🌊 [ſ] station"),
        "third.txt": ConversionOutcome("notes s"),
    })
    filtered = ResultFilter(model)
    filtered.set_filter(" [s] ", False)
    assert filtered.rowCount() == 2
    assert filtered.excerpt(0) == "Notes [S]"
    assert filtered.matchOffsets("🌊 [ſ] station") == [3]
    filtered.set_filter("[ſ]", False)
    assert filtered.rowCount() == 2
    assert model.edit_markdown(0, "New text")
    assert filtered.rowCount() == 1
    assert filtered.source_row(0) == 1


def test_included_word_estimate_ignores_markdown_syntax_and_link_destinations():
    model = ResultModel()
    model.add_result("survey.xlsx", ConversionOutcome(
        "# **Field report**\n\n"
        "| Site | Distance |\n| --- | ---: |\n"
        "| [North-east](https://example.org/stations) | 1.2 km |\n"
        "\n![Field plot](temp/chart-image.png)"
    ))
    assert model.included_words == 9
    model.add_result("notes.txt", ConversionOutcome("沿岸调查 PDF"))
    assert model.included_words == 14
    assert model.edit_markdown(0, "One change")
    assert model.included_words == 7
    model.set_included(1, False)
    assert model.included_words == 2


def test_queue_model_adds_unique_sources_with_display_roles():
    model = QueueModel()

    added = model.add_sources([
        "C:/tmp/report.pdf",
        "https://example.com/article",
        "C:/tmp/report.pdf",
    ])

    assert added == 2
    assert model.rowCount() == 2
    assert model.data(model.index(0, 0), QueueModel.NameRole) == "report.pdf"
    assert model.data(model.index(1, 0), QueueModel.KindRole) == "URL"


def test_result_model_exposes_backend_and_failure_state():
    model = ResultModel()
    model.set_results(
        {
            "C:/tmp/report.pdf": ConversionOutcome(
                markdown="hello world",
                backend="native",
            )
        },
        {"C:/tmp/report.pdf"},
    )

    index = model.index(0, 0)
    assert model.rowCount() == 1
    assert model.data(index, Qt.ItemDataRole.DisplayRole) == "report.pdf"
    assert model.data(index, ResultModel.BackendRole) == "Native"
    assert model.data(index, ResultModel.FailedRole) is True
    assert model.data(index, ResultModel.WordCountRole) == 2


def test_review_hint_gives_an_unread_page_priority_over_blank_cells():
    from markitdowngui.core.pages import Page
    from markitdowngui.core.readers import VisionLayout

    model = ResultModel()
    table = Page("Table", "vision", VisionLayout(check_cells=True))
    model.set_results({"one.pdf": ConversionOutcome("Table", pages=(table,))})
    assert model.data(model.index(0), model.ReviewHintRole) == {"page": 1, "key": "reader_table_gaps"}
    model.set_results({"one.pdf": ConversionOutcome("Table", pages=(table, Page("", "vision")))})
    assert model.data(model.index(0), model.ReviewHintRole) == {"page": 2, "key": "reader_empty_scan"}


def test_result_model_labels_fast_pdf_results():
    model = ResultModel()
    model.add_result(
        "C:/tmp/report.pdf",
        ConversionOutcome(markdown="fast text", backend="pdf-inspector"),
    )

    assert model.data(model.index(0, 0), ResultModel.BackendRole) == "Fast PDF"
    assert model.data(model.index(0, 0), ResultModel.BackendKeyRole) == "conversion_backend_pdf_inspector"


def test_result_model_add_result_preserves_existing_completed_items():
    model = ResultModel()
    model.add_result(
        "C:/tmp/first.pdf",
        ConversionOutcome(markdown="first", backend="native"),
    )
    model.add_result(
        "C:/tmp/second.pdf",
        ConversionOutcome(markdown="second", backend="http-ocr"),
        failed=True,
    )
    model.add_result(
        "C:/tmp/first.pdf",
        ConversionOutcome(markdown="first revised", backend="native"),
    )

    assert model.rowCount() == 2
    assert model.item_at(0).outcome.markdown == "first revised"
    assert model.item_at(1).failed is True
    assert model.data(model.index(1, 0), ResultModel.BackendRole) == "HTTP OCR"
    assert (
        model.data(model.index(1, 0), ResultModel.BackendKeyRole)
        == "conversion_backend_http_ocr"
    )


def test_result_model_removes_only_sources_that_are_being_retried():
    model = ResultModel()
    model.set_results(
        {
            "C:/tmp/ok.pdf": ConversionOutcome("ok", backend="native"),
            "C:/tmp/broken.pdf": ConversionOutcome("failed", backend="native"),
        },
        {"C:/tmp/broken.pdf"},
    )

    model.remove_sources({"C:/tmp/broken.pdf"})

    assert model.rowCount() == 1
    assert model.item_at(0).source == "C:/tmp/ok.pdf"
