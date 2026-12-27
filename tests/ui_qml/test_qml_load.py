from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QMetaObject,
    QObject,
    QPoint,
    QPointF,
    QSettings,
    QThread,
    QUrl,
    Qt,
)
from PySide6.QtGui import QAccessible, QColor, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from PySide6.QtQuickControls2 import QQuickStyle

from markitdowngui.core.conversion import ConversionAsset, ConversionOutcome
from markitdowngui.core.settings import SettingsManager
from markitdowngui.ui_qml.controller import AppController


def _relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear_channels = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return (
        0.2126 * linear_channels[0]
        + 0.7152 * linear_channels[1]
        + 0.0722 * linear_channels[2]
    )


def _contrast_ratio(foreground: str, background: str) -> float:
    foreground_luminance = _relative_luminance(foreground)
    background_luminance = _relative_luminance(background)
    lighter, darker = sorted((foreground_luminance, background_luminance), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _load_main_qml(monkeypatch, tmp_path, qml_warnings=None):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    if QGuiApplication.instance() is None:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    if QQuickStyle.name() != "Basic":
        QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    QCoreApplication.setOrganizationName("MarkItDown")
    QCoreApplication.setApplicationName("QML Load Test")

    controller = AppController()
    settings = SettingsManager()
    settings.settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    controller.settings = settings

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("app", controller)
    if qml_warnings is not None:
        engine.warnings.connect(
            lambda warnings: qml_warnings.extend(
                warning.toString() for warning in warnings
            )
        )
    qml_path = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    )
    engine.load(QUrl.fromLocalFile(str(qml_path)))

    assert len(engine.rootObjects()) == 1
    return app, controller, engine, engine.rootObjects()[0]


def _close_main_qml(app, controller, engine):
    controller.shutdown()
    for root in engine.rootObjects():
        root.hide()
    # Tear down bindings while their controller is still alive.
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(engine, QEvent.Type.DeferredDelete)
    controller.deleteLater()
    QCoreApplication.sendPostedEvents(controller, QEvent.Type.DeferredDelete)
    app.processEvents()


def _find_by_property(root, property_name, value):
    matches = [
        item
        for item in root.findChildren(QObject)
        if item.property(property_name) == value
    ]
    assert len(matches) == 1
    return matches[0]


def _accessible_name(item):
    interface = QAccessible.queryAccessibleInterface(item)
    assert interface is not None
    return interface.text(QAccessible.Text.Name)


def _visible_app_buttons(root):
    return [
        item
        for item in root.findChildren(QQuickItem)
        if "AppButton" in item.metaObject().className() and item.isVisible()
    ]


def test_main_qml_loads_with_controller_context(monkeypatch, tmp_path):
    app, controller, engine, _ = _load_main_qml(monkeypatch, tmp_path)

    try:
        assert len(engine.rootObjects()) == 1
    finally:
        _close_main_qml(app, controller, engine)


def test_multiple_urls_modal_is_accessible_and_fits_desktop_and_compact_windows(
    monkeypatch,
    tmp_path,
):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        trigger = _find_by_property(root, "objectName", "multipleUrlsButton")
        dialog = _find_by_property(root, "objectName", "multipleUrlsDialog")
        url_input = _find_by_property(root, "objectName", "multipleUrlsInput")
        import_button = _find_by_property(root, "objectName", "importUrlsTxtButton")
        add_button = _find_by_property(root, "objectName", "addMultipleUrlsButton")

        assert _accessible_name(trigger) == "Multiple URLs"
        trigger_interface = QAccessible.queryAccessibleInterface(trigger)
        assert trigger_interface.text(QAccessible.Text.Description) == (
            "Open a multiline input for adding several webpage URLs."
        )

        for width, height in ((1180, 760), (820, 560)):
            root.setWidth(width)
            root.setHeight(height)
            app.processEvents()

            trigger_point = trigger.mapToScene(trigger.boundingRect().center())
            assert 0 <= trigger_point.x() <= width
            assert 0 <= trigger_point.y() <= height
            QTest.mouseClick(
                root,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(round(trigger_point.x()), round(trigger_point.y())),
            )
            app.processEvents()

            assert dialog.property("visible") is True
            assert dialog.property("width") <= width - 48
            assert dialog.property("height") <= height - 48
            assert url_input.isVisible() is True
            assert url_input.hasActiveFocus() is True
            assert _accessible_name(url_input) == "URL list"
            input_interface = QAccessible.queryAccessibleInterface(url_input)
            assert input_interface.text(QAccessible.Text.Description) == (
                "One full http or https URL per line."
            )
            assert _accessible_name(import_button) == "Import .txt"
            assert _accessible_name(add_button) == "Add URLs"

            dialog.close()
            app.processEvents()

        controller.result_model.set_results(
            {"notes.md": ConversionOutcome("# Text-only result")}
        )
        controller._selected_result_index = 0
        controller.resultsChanged.emit()
        controller.selectedResultChanged.emit()
        assert QMetaObject.invokeMethod(root, "requestCopy") is True
        app.processEvents()

        assert dialog.property("visible") is False
    finally:
        _close_main_qml(app, controller, engine)


def test_batch_url_import_filter_is_txt_only_without_changing_conversion_inputs():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    assert 'nameFilters: [root.tr("qml_text_files_filter")]' in main_text
    assert "*.txt *.md *.csv" in main_text


def test_main_qml_exposes_a_folder_picker_for_queue_inputs(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.addFiles([str(tmp_path / "digital.pdf")])
        app.processEvents()

        folder_dialog = _find_by_property(root, "objectName", "openFolderDialog")
        add_folder = _find_by_property(root, "objectName", "addFolderButton")

        assert folder_dialog.property("title") == "Add Folder"
        assert _accessible_name(add_folder) == "Add Folder"
    finally:
        _close_main_qml(app, controller, engine)


def test_main_qml_empty_state_offers_the_folder_picker():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    assert 'id: openFolderDialog' in main_text
    assert "onAccepted: app.addFolders(selectedFolder)" in main_text
    assert main_text.count('onClicked: openFolderDialog.open()') >= 2


def test_main_qml_drop_handler_routes_directories_through_expansion():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    assert "app.openInputs(drop.urls)" in main_text


def test_folder_picker_button_stays_inside_compact_and_desktop_windows(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        for width, height in ((1180, 760), (820, 560)):
            root.setWidth(width)
            root.setHeight(height)
            app.processEvents()

            buttons = [
                item
                for item in _visible_app_buttons(root)
                if item.property("text") == "Add Folder"
            ]
            assert buttons
            for button in buttons:
                top_left = button.mapToScene(QPointF(0, 0))
                bottom_right = button.mapToScene(QPointF(button.width(), button.height()))
                assert 0 <= top_left.x()
                assert 0 <= top_left.y()
                assert bottom_right.x() <= width + 0.5
                assert bottom_right.y() <= height + 0.5
    finally:
        _close_main_qml(app, controller, engine)


def test_results_view_exposes_save_all_to_folder(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        dialog = _find_by_property(root, "objectName", "saveAllResultsDialog")
        assert dialog.property("title") == "Save all converted files to a folder"

        controller.result_model.set_results(
            {str(tmp_path / name): ConversionOutcome("# Converted") for name in ("first.pdf", "second.pdf")}
        )
        controller._selected_result_index = 0
        controller.resultsChanged.emit()
        controller.selectedResultChanged.emit()
        app.processEvents()

        button = _find_by_property(root, "objectName", "saveAllResultsButton")
        assert button.isVisible() is True
        assert _accessible_name(button) == "Save all to folder"
        interface = QAccessible.queryAccessibleInterface(button)
        assert interface.text(QAccessible.Text.Description) == (
            "Write every converted file into one folder, named after each input file."
        )

        root.setWidth(820)
        root.setHeight(560)
        app.processEvents()

        toolbar = next(
            item
            for item in root.findChildren(QQuickItem)
            if item.property("compactActions") is True
        )
        right_edge = button.mapToItem(
            toolbar,
            QPointF(button.width(), 0),
        ).x()
        assert right_edge <= toolbar.width() + 0.1
    finally:
        _close_main_qml(app, controller, engine)


def test_folder_filter_keeps_conversion_inputs_and_adds_folder_formats():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    for extension in ("*.odt", "*.odp", "*.ods", "*.rtf", "*.doc", "*.ppt", "*.xls", "*.xml", "*.bmp", "*.webp"):
        assert extension in main_text
    assert "*.msg" not in main_text
    assert "*.mp3" not in main_text
    assert "*.wav" not in main_text


def test_main_qml_loads_secondary_pages_on_demand(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        loaders = {
            item.objectName(): item
            for item in root.findChildren(QObject)
            if item.objectName() in {
                "workspacePageLoader",
                "settingsPageLoader",
                "helpPageLoader",
            }
        }

        assert loaders["workspacePageLoader"].property("item") is not None
        assert loaders["settingsPageLoader"].property("item") is None
        assert loaders["helpPageLoader"].property("item") is None

        root.setProperty("pageIndex", 1)
        app.processEvents()

        assert loaders["settingsPageLoader"].property("item") is not None
    finally:
        _close_main_qml(app, controller, engine)


def test_ocr_connection_button_reflects_worker_lifecycle(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.setOcrEnabled(True)
        controller.setOcrProvider("http")
        root.setProperty("pageIndex", 1)
        app.processEvents()
        button = _find_by_property(
            root,
            "objectName",
            "testOcrConnectionButton",
        )

        assert button.property("enabled") is True
        assert button.property("text") == "Test connection"

        controller._ocr_connection_test_running = True
        controller.ocrConnectionTestChanged.emit()
        app.processEvents()

        assert button.property("enabled") is False
        assert button.property("text") == "Checking OCR…"

        controller._ocr_connection_test_running = False
        controller.ocrConnectionTestChanged.emit()
        app.processEvents()

        assert button.property("enabled") is True
        assert button.property("text") == "Test connection"
    finally:
        _close_main_qml(app, controller, engine)


def test_ocr_settings_keep_feedback_inline_and_follow_the_current_provider(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    chosen = tmp_path / "custom path" / "Tesseract #1"
    checked = []

    def check(options):
        checked.append((options.tesseract_path, options.ocr_languages))
        if options.ocr_languages == "deu":
            raise RuntimeError("Missing language data for deu")
        return "Found eng"

    monkeypatch.setattr("markitdowngui.ui_qml.controller.test_ocr_provider_connection", check)
    try:
        root.resize(820, 560)
        controller.setOcrEnabled(True)
        controller.setOcrProvider("azure_tesseract")
        root.setProperty("pageIndex", 1)
        button = root.findChild(QQuickItem, "testOcrConnectionButton")
        feedback = root.findChild(QQuickItem, "ocrCheckFeedback")
        browse = root.findChild(QQuickItem, "browseTesseract")
        assert _wait_for_gui(lambda: button.width() > 0 and button.isVisible())
        assert _accessible_name(browse) == "Select Tesseract Executable"
        assert button.property("text") == "Test Tesseract"
        controller.setTesseractPath(QUrl.fromLocalFile(str(chosen)).toString())
        assert root.findChild(QQuickItem, "tesseractPath").property("text") == str(chosen)

        # Position the check at the bottom where notifications used to cover it.
        viewport = root.findChild(QQuickItem, "settingsScroll").property("contentItem")
        bottom = button.mapToItem(viewport, QPointF(0, button.height())).y()
        viewport.setProperty("contentY", bottom - viewport.height() + 28)
        # Test immediately after typing, without Return or clicking away.
        _click_control(root, "tesseractLanguages")
        for key in (Qt.Key_D, Qt.Key_E, Qt.Key_U):
            QTest.keyClick(root, key)
        assert root.findChild(QQuickItem, "tesseractLanguages").property("text") == "deu"
        _click_control(root, "testOcrConnectionButton")
        assert _wait_for_gui(lambda: not controller.ocrConnectionTestRunning)
        assert feedback.property("text") == "Missing language data for deu"
        assert not root.findChild(QQuickItem, "notification").property("showing")
        controller.setOcrLanguages("eng")
        assert "Missing" not in feedback.property("text")
        _click_control(root, "testOcrConnectionButton")
        assert _wait_for_gui(lambda: not controller.ocrConnectionTestRunning)
        assert feedback.property("text") == "Found eng"
        assert checked == [(str(chosen), "deu"), (str(chosen), "eng")]

        controller.setDocintelEndpoint("https://example.invalid/")
        assert button.property("text") == "Test Azure OCR"
        assert "Found eng" not in feedback.property("text")
        _click_control(root, "docintelEndpoint")
        root.findChild(QQuickItem, "docintelEndpoint").selectAll()
        QTest.keyClick(root, Qt.Key_Backspace)
        assert button.property("text") == "Test Tesseract"
        _click_control(root, "validateOcrButton")
        assert not controller.docintelEndpoint
        controller.setOcrProvider("glmocr")
        assert button.property("text") == "Check API key"
        controller.setGlmocrMode("ollama")
        assert "Ollama" in feedback.property("text")
        controller.setOcrProvider("http")
        assert "OPTIONS" in feedback.property("text")
    finally:
        _close_main_qml(app, controller, engine)


def test_app_buttons_are_hoverable_and_accessible_across_pages(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.addFiles([str(tmp_path / "digital.pdf")])
        for page_index in (0, 1, 2):
            root.setProperty("pageIndex", page_index)
            QTest.qWait(220)
            app.processEvents()

            buttons = _visible_app_buttons(root)
            assert buttons
            for button in buttons:
                text = button.property("text")
                if not text:
                    continue
                interface = QAccessible.queryAccessibleInterface(button)
                assert interface is not None
                assert interface.role() == QAccessible.Role.Button
                assert button.property("hoverEnabled") is True
                assert interface.text(QAccessible.Text.Name) == text

        controller.result_model.set_results(
            {
                str(tmp_path / "digital.md"): ConversionOutcome("# Converted\n\nPreview")
            }
        )
        controller._selected_result_index = 0
        controller.resultsChanged.emit()
        controller.selectedResultChanged.emit()
        root.setProperty("pageIndex", 0)
        QTest.qWait(220)
        app.processEvents()

        for button in _visible_app_buttons(root):
            text = button.property("text")
            if not text:
                continue
            interface = QAccessible.queryAccessibleInterface(button)
            assert interface is not None
            assert interface.role() == QAccessible.Role.Button
            assert button.property("hoverEnabled") is True
            assert interface.text(QAccessible.Text.Name) == text
    finally:
        _close_main_qml(app, controller, engine)


def test_buttons_and_reader_picker_respond_to_clicks_and_keyboard(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        root.setWidth(820)
        root.setHeight(560)
        app.processEvents()

        button = next(
            item
            for item in _visible_app_buttons(root)
            if item.property("text") == "Add webpage"
        )
        button_point = button.mapToScene(button.boundingRect().center())
        point = QPoint(round(button_point.x()), round(button_point.y()))
        QTest.mouseMove(root, point)
        app.processEvents()
        assert button.property("hovered") is True

        QTest.mousePress(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
        QTest.qWait(60)
        app.processEvents()
        assert button.property("down") is True
        assert button.scale() < 1
        QTest.mouseRelease(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)

        controller.addFiles([str(tmp_path / "digital.pdf")])
        app.processEvents()
        picker = root.findChild(QQuickItem, "quickReader")
        _click_control(root, "quickReader")
        QTest.keyClick(root, Qt.Key_End)
        QTest.keyClick(root, Qt.Key_Return)
        assert _wait_for_gui(lambda: controller.readerChoice == "none")
        assert picker.property("currentText") == "Embedded text only"
        _click_control(root, "quickReader")
        QTest.keyClick(root, Qt.Key_Up)
        QTest.keyClick(root, Qt.Key_Return)
        assert _wait_for_gui(lambda: controller.readerChoice == "tesseract")
        assert picker.property("currentText") == "Tesseract"
        assert not controller.readerMaySendFiles
    finally:
        _close_main_qml(app, controller, engine)


def test_queue_shows_only_options_for_the_selected_files(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)

    def visible(name):
        return root.findChild(QQuickItem, name).isVisible()

    try:
        controller.addFiles([str(tmp_path / "notes.txt"), "https://example.com/report.pdf"])
        app.processEvents()
        assert not visible("quickReader") and not visible("advancedConversion")
        assert not visible("queueAnydoc")
        controller.addFiles([str(tmp_path / "records.XLSX")])
        app.processEvents()
        assert visible("queueAnydoc") and not visible("quickReader")
        assert "00027" in root.findChild(QQuickItem, "queueAnydoc").property("detail")
        assert not controller.anydocForConversion
        controller.addFiles([str(tmp_path / "scan.png")])
        app.processEvents()
        assert visible("quickReader") and not visible("advancedConversion")
        controller.addFiles([str(tmp_path / "minutes.docx")])
        app.processEvents()
        assert visible("advancedConversion")
        _click_control(root, "advancedConversion")
        assert not visible("queueFastPdf")
        assert _find_by_property(root, "title", "Preserve DOCX images").isVisible()
        controller.addFiles([str(tmp_path / "export.pdf")])
        app.processEvents()
        assert visible("queueFastPdf")
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_compact_workspace_keeps_inspector_rows_inside_the_scroll_body(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        root.setWidth(820)
        root.setHeight(560)
        controller.addFiles([str(tmp_path / "digital.pdf"), str(tmp_path / "minutes.docx")])
        app.processEvents()

        _click_control(root, "advancedConversion")
        rows = [root.findChild(QQuickItem, "quickReader")] + [
            _find_by_property(root, "title", title)
            for title in {
                "Fast PDF conversion",
                "Use anydoc for this conversion",
                "Preserve PDF images",
                "Preserve DOCX images",
            }
        ]
        available_width = float(rows[0].parent().property("width"))

        assert available_width > 0
        assert all(row.isVisible() for row in rows)
        assert all(float(row.property("width")) <= available_width + 0.1 for row in rows)
    finally:
        _close_main_qml(app, controller, engine)


def test_compact_results_keep_preview_actions_inside_the_panel(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.result_model.set_results(
            {
                str(tmp_path / "digital.md"): ConversionOutcome(
                    "# Converted\n\nA compact preview.",
                )
            }
        )
        controller._selected_result_index = 0
        controller.resultsChanged.emit()
        controller.selectedResultChanged.emit()
        root.setWidth(820)
        root.setHeight(560)
        app.processEvents()

        save_button = root.findChild(QQuickItem, "saveSingleDocument")
        assert save_button.isVisible() and save_button.isEnabled()
        toolbar = save_button.parentItem()
        right_edge = save_button.mapToItem(
            toolbar,
            QPointF(save_button.width(), 0),
        ).x()

        assert toolbar.width() <= root.width()
        assert right_edge <= toolbar.width() + 0.1
    finally:
        _close_main_qml(app, controller, engine)


def test_copy_image_dialog_is_accessible_and_fits_desktop_and_compact_windows(
    monkeypatch,
    tmp_path,
):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    asset = ConversionAsset(
        filename="page.png",
        source_path=str(tmp_path / "page.png"),
        preview_markdown_path="temp/page.png",
        page_number=1,
        kind="image",
    )

    try:
        controller.result_model.set_results(
            {
                "report.pdf": ConversionOutcome(
                    "# Report\n\n![Page](temp/page.png)",
                    assets=[asset],
                )
            }
        )
        controller._selected_result_index = 0
        controller.resultsChanged.emit()
        controller.selectedResultChanged.emit()
        app.processEvents()

        dialog = _find_by_property(root, "objectName", "copyMarkdownDialog")
        chats_button = _find_by_property(
            root,
            "objectName",
            "copyMarkdownForChatsButton",
        )
        cancel_button = _find_by_property(
            root,
            "objectName",
            "cancelCopyMarkdownButton",
        )
        images_button = _find_by_property(
            root,
            "objectName",
            "copyMarkdownWithImagesButton",
        )

        assert dialog.property("title") == "Copy Markdown"
        assert _accessible_name(cancel_button) == "Cancel"
        assert _accessible_name(chats_button) == "Copy text for chats"
        assert _accessible_name(images_button) == "Copy with images"

        for width, height in ((1180, 760), (820, 560)):
            root.setWidth(width)
            root.setHeight(height)
            assert QMetaObject.invokeMethod(root, "requestCopy") is True
            app.processEvents()

            assert dialog.property("visible") is True
            assert dialog.property("width") <= width - 48
            assert dialog.property("height") <= height - 48
            assert chats_button.isVisible() is True
            assert images_button.isVisible() is True

            dialog.close()
            app.processEvents()

        clipboard = QGuiApplication.clipboard()
        clipboard.setText("clipboard-before-cancel")
        assert QMetaObject.invokeMethod(root, "requestCopy") is True
        app.processEvents()
        assert QMetaObject.invokeMethod(cancel_button, "click") is True
        app.processEvents()

        assert dialog.property("visible") is False
        assert clipboard.text() == "clipboard-before-cancel"
    finally:
        _close_main_qml(app, controller, engine)


def test_reduce_motion_updates_qml_controls(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        motion_controls = [
            item
            for item in root.findChildren(QObject)
            if item.property("reduceMotion") is not None
        ]

        assert motion_controls
        assert {bool(item.property("reduceMotion")) for item in motion_controls} == {False}

        controller.setReduceMotion(True)
        app.processEvents()

        assert root.property("reduceMotion") is True
        assert {bool(item.property("reduceMotion")) for item in motion_controls} == {True}
    finally:
        _close_main_qml(app, controller, engine)


def test_toggle_row_exposes_a_valid_accessible_role(monkeypatch, tmp_path):
    qml_warnings = []
    app, controller, engine, root = _load_main_qml(
        monkeypatch,
        tmp_path,
        qml_warnings=qml_warnings,
    )

    try:
        controller.addFiles([str(tmp_path / "digital.pdf")])
        app.processEvents()
        toggle = _find_by_property(root, "title", "Fast PDF conversion")
        switch = next(
            item
            for item in toggle.findChildren(QQuickItem)
            if item.property("checked") is not None
        )
        interface = QAccessible.queryAccessibleInterface(switch)

        assert interface is not None
        assert interface.role() == QAccessible.Role.CheckBox
        assert not any("QAccessible::Role" in warning for warning in qml_warnings)
        assert not any("multiple key bindings" in warning for warning in qml_warnings)
    finally:
        _close_main_qml(app, controller, engine)


def test_light_olive_tokens_do_not_leak_into_component_defaults():
    qml_root = Path(__file__).resolve().parents[2] / "markitdowngui" / "qml"
    component_root = qml_root / "components"

    component_text = "\n".join(
        path.read_text(encoding="utf-8") for path in component_root.glob("*.qml")
    )
    main_text = (qml_root / "Main.qml").read_text(encoding="utf-8")

    assert "#687700" not in component_text
    assert "#7C6F00" not in component_text
    assert "#E8EBC8" not in component_text
    assert 'dark ? Qt.color("#88C0D0") : Qt.color("#687700")' in main_text


def test_ocr_fallback_selector_is_provider_independent():
    qml_root = Path(__file__).resolve().parents[2] / "markitdowngui" / "qml"
    main_text = (qml_root / "Main.qml").read_text(encoding="utf-8")

    fallback_marker = 'label: root.tr("qml_fallback_provider")'
    glm_panel_marker = 'title: root.tr("settings_glmocr_group")'

    assert main_text.count(fallback_marker) == 1
    assert main_text.index(fallback_marker) < main_text.index(glm_panel_marker)
    assert 'visible: app.ocrEnabled && app.ocrProvider !== "azure_tesseract"' in main_text
    assert "model: root.ocrFallbackLabels()" in main_text


def test_workspace_exposes_fast_pdf_conversion_control():
    qml_root = Path(__file__).resolve().parents[2] / "markitdowngui" / "qml"
    main_text = (qml_root / "Main.qml").read_text(encoding="utf-8")

    assert 'title: root.tr("home_fast_pdf_conversion_label")' in main_text
    assert 'root.tr("home_fast_pdf_conversion_label")' in main_text
    assert 'root.tr("home_fast_pdf_conversion_detail")' in main_text
    assert "checked: app.fastPdfConversion" in main_text
    assert "target: fastPdfConversionToggle" in main_text
    assert "function onToggled(enabled)" in main_text
    assert "app.setFastPdfConversion(enabled)" in main_text
    assert "required property string backendKey" in (
        qml_root / "components" / "ReviewList.qml"
    ).read_text(encoding="utf-8")


def test_workspace_exposes_anydoc_conversion_control():
    qml_root = Path(__file__).resolve().parents[2] / "markitdowngui" / "qml"
    main_text = (qml_root / "Main.qml").read_text(encoding="utf-8")

    assert 'title: root.tr("home_anydoc_conversion_label")' in main_text
    assert 'root.tr("home_anydoc_conversion_detail")' in main_text
    assert "checked: app.anydocForConversion" in main_text
    assert "app.setAnydocForConversion(checked)" in main_text
    assert 'title: root.tr("settings_anydoc_default_label")' in main_text
    assert "checked: app.anydocDefaultEnabled" in main_text
    assert "app.setAnydocDefaultEnabled(checked)" in main_text


def test_fast_pdf_conversion_toggle_updates_controller(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.addFiles([str(tmp_path / "digital.pdf")])
        app.processEvents()
        _click_control(root, "advancedConversion")
        toggle = _find_by_property(root, "title", "Fast PDF conversion")
        assert _wait_for_gui(lambda: toggle.isVisible() and toggle.height() > 0)
        switch = next(
            item
            for item in toggle.findChildren(QQuickItem)
            if item.property("checked") is not None
        )
        position = switch.mapToScene(switch.boundingRect().center())

        QTest.mouseClick(
            root,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(position.x()), round(position.y())),
        )
        app.processEvents()

        assert controller.fastPdfConversion is True
    finally:
        _close_main_qml(app, controller, engine)


def test_anydoc_conversion_toggle_updates_controller(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.addFiles([str(tmp_path / "report.docx")])
        app.processEvents()
        _click_control(root, "advancedConversion")
        toggle = _find_by_property(root, "title", "Use anydoc for this conversion")
        assert _wait_for_gui(lambda: toggle.isVisible() and toggle.height() > 0)
        switch = next(
            item
            for item in toggle.findChildren(QQuickItem)
            if item.property("checked") is not None
        )
        position = switch.mapToScene(switch.boundingRect().center())

        QTest.mouseClick(
            root,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(position.x()), round(position.y())),
        )
        app.processEvents()

        assert controller.anydocForConversion is True
        assert controller.anydocDefaultEnabled is False
    finally:
        _close_main_qml(app, controller, engine)


def test_anydoc_default_setting_toggle_updates_controller(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        root.setProperty("pageIndex", 1)
        app.processEvents()
        toggle = _find_by_property(root, "title", "Use anydoc by default")
        switch = next(
            item
            for item in toggle.findChildren(QQuickItem)
            if item.property("checked") is not None
        )
        position = switch.mapToScene(switch.boundingRect().center())

        QTest.mouseClick(
            root,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(position.x()), round(position.y())),
        )
        app.processEvents()

        assert controller.anydocDefaultEnabled is True
        assert controller.anydocForConversion is True
    finally:
        _close_main_qml(app, controller, engine)


def test_fast_pdf_conversion_strings_follow_language_setting(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.addFiles([str(tmp_path / "digital.pdf")])
        app.processEvents()
        toggle = _find_by_property(root, "title", "Fast PDF conversion")
        controller.settings.set_current_language("zh_CN")
        controller.settingsChanged.emit()
        app.processEvents()

        assert toggle.property("title") == "快速 PDF 转换"
    finally:
        _close_main_qml(app, controller, engine)


def test_qml_language_selector_updates_visible_interface(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        root.setProperty("pageIndex", 1)
        app.processEvents()

        language_combo = _find_by_property(root, "currentText", "English")
        assert _accessible_name(language_combo) == "Language"

        controller.setLanguage("zh_CN")
        app.processEvents()

        assert language_combo.property("currentText") == "简体中文"
        assert _find_by_property(root, "label", "语言")
        assert _find_by_property(root, "title", "外观")
        assert _find_by_property(root, "text", "工作区")
    finally:
        _close_main_qml(app, controller, engine)


def test_toggle_row_emits_the_switch_value():
    toggle_row = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "components"
        / "ToggleRow.qml"
    ).read_text(encoding="utf-8")

    assert "onToggled: root.toggled(switchControl.checked)" in toggle_row


def test_workspace_confirms_before_discarding_unsaved_results():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    assert "id: discardResultsDialog" in main_text
    assert "function onDiscardResultsRequested(actionDescription)" in main_text
    assert "app.cancelPendingResultDiscard()" in main_text
    assert "app.discardPendingResults()" in main_text
    assert "onClicked: app.backToQueue()" in main_text
    assert "onClicked: app.startNew()" in main_text
    assert "close.accepted = app.requestShutdown()" in main_text
    assert "function onCloseApproved()" in main_text


def test_workspace_keeps_conversion_controls_with_progressive_results(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        root.resize(820, 560)
        controller.addFiles(["a.pdf", "b.pdf"])
        controller._converting = True
        controller._total_count = 2
        controller.convertingChanged.emit()
        for stage in ("inputs", "review"):
            if stage == "review":
                controller._handle_item_finished("a.pdf", ConversionOutcome("# First"), False)
            app.processEvents()
            for name in ("pauseConversion", "stopConversion"):
                control = _find_by_property(root, "objectName", name)
                assert control.isVisible()
                assert control.mapToScene(QPointF(control.width(), 0)).x() <= root.width()
    finally:
        _close_main_qml(app, controller, engine)


def test_workspace_clear_shortcut_does_not_steal_text_input_focus():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    clear_shortcut = main_text[main_text.index('sequence: "Ctrl+L"') :]

    assert (
        "enabled: root.pageIndex === 0 && !app.converting && !root.focusedTextControl()"
        in clear_shortcut
    )
    assert "onActivated: app.clearQueue()" in clear_shortcut


def test_workspace_clear_shortcut_respects_url_field_focus(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        assert controller.addUrl("https://example.com")
        url_fields = [
            item
            for item in root.findChildren(QObject)
            if item.property("placeholderText") in {"Add webpage URL", "Paste webpage URL"}
        ]
        assert len(url_fields) == 1
        url_field = url_fields[0]
        url_field.forceActiveFocus()
        app.processEvents()

        QTest.keyClick(root, Qt.Key_L, Qt.ControlModifier)
        app.processEvents()

        assert controller.queue_model.sources() == ["https://example.com"]

        workspace_buttons = [
            item
            for item in root.findChildren(QObject)
            if item.property("text") == "Add webpage" and item.property("iconName") == "link"
            and item.isVisible()
        ]
        assert len(workspace_buttons) == 1
        workspace_button = workspace_buttons[0]
        workspace_button.forceActiveFocus()
        app.processEvents()
        QTest.keyClick(root, Qt.Key_L, Qt.ControlModifier)
        app.processEvents()

        assert controller.queue_model.sources() == []
    finally:
        _close_main_qml(app, controller, engine)


def test_settings_controls_have_explicit_accessible_names():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    expected_names = (
        'Accessible.name: root.tr("qml_application_theme")',
        'Accessible.name: root.tr("qml_primary_ocr_provider")',
        'Accessible.name: root.tr("qml_fallback_ocr_provider")',
        'Accessible.name: root.tr("qml_glmocr_mode")',
        'Accessible.name: root.tr("qml_glmocr_ollama_host")',
        'Accessible.name: root.tr("qml_glmocr_ollama_port")',
        'Accessible.name: root.tr("qml_glmocr_ollama_model")',
        'Accessible.name: root.tr("qml_glmocr_sdk_server_endpoint")',
        'Accessible.name: root.tr("qml_http_ocr_endpoint")',
        'Accessible.name: root.tr("qml_http_ocr_model")',
        'Accessible.name: root.tr("qml_http_ocr_timeout")',
        'Accessible.name: root.tr("qml_http_ocr_api_key_environment_variable")',
        'Accessible.name: root.tr("qml_dismiss_update")',
    )

    for accessible_name in expected_names:
        assert accessible_name in main_text

    assert (
        'Accessible.name: app.ocrProvider === "glmocr"\n'
        '                            ? root.tr("qml_fallback_azure_endpoint")\n'
        '                            : root.tr("qml_azure_endpoint")'
        in main_text
    )
    assert (
        'Accessible.name: app.ocrProvider === "glmocr"\n'
        '                            ? root.tr("qml_fallback_tesseract_languages")\n'
        '                            : root.tr("qml_tesseract_languages")'
        in main_text
    )
    assert (
        'Accessible.name: app.ocrProvider === "glmocr" '
        '? root.tr("qml_fallback_tesseract_executable") : root.tr("qml_tesseract_executable")'
        in " ".join(main_text.split())
    )


def test_settings_accessible_names_are_exposed_to_qt_accessibility(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        root.setProperty("pageIndex", 1)
        controller.setOcrEnabled(True)
        controller.setOcrProvider("azure_tesseract")
        app.processEvents()

        assert _accessible_name(
            _find_by_property(root, "currentText", "Solarized Light")
        ) == "Application theme"
        reader = root.findChild(QQuickItem, "settingsReader")
        assert reader.property("currentText") == "Azure/Tesseract OCR"
        assert _accessible_name(reader) == "Primary OCR provider"
        assert _accessible_name(
            _find_by_property(
                root,
                "placeholderText",
                "https://example.cognitiveservices.azure.com/",
            )
        ) == "Azure endpoint"
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "eng or eng+deu")
        ) == "Tesseract languages"
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "Optional executable path")
        ) == "Tesseract executable"

        controller.setOcrProvider("glmocr")
        controller.setGlmocrMode("ollama")
        app.processEvents()

        assert reader.property("currentText") == "GLM-OCR"
        assert _accessible_name(reader) == "Primary OCR provider"
        assert _accessible_name(_find_by_property(root, "currentText", "None")) == (
            "Fallback OCR provider"
        )
        assert _accessible_name(_find_by_property(root, "currentText", "Ollama")) == (
            "GLM-OCR mode"
        )
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "127.0.0.1")
        ) == "GLM-OCR Ollama host"
        assert _accessible_name(
            _find_by_property(root, "value", 11434)
        ) == "GLM-OCR Ollama port"
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "glm-ocr:latest")
        ) == "GLM-OCR Ollama model"

        controller.setOcrProvider("http")
        app.processEvents()

        assert _accessible_name(
            _find_by_property(root, "placeholderText", "http://127.0.0.1:8000/ocr")
        ) == "HTTP OCR endpoint"
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "surya, doctr, paddleocr, ...")
        ) == "HTTP OCR model"
        assert _accessible_name(_find_by_property(root, "value", 300)) == (
            "HTTP OCR timeout in seconds"
        )
        assert _accessible_name(
            _find_by_property(root, "placeholderText", "OCR_HTTP_API_KEY")
        ) == "HTTP OCR API key environment variable"
    finally:
        _close_main_qml(app, controller, engine)


def test_light_theme_warning_and_error_tokens_meet_normal_text_contrast():
    main_text = (
        Path(__file__).resolve().parents[2]
        / "markitdowngui"
        / "qml"
        / "Main.qml"
    ).read_text(encoding="utf-8")

    assert 'danger: dark ? Qt.color("#E8949C") : Qt.color("#C82624")' in main_text
    assert 'warning: dark ? Qt.color("#EBCB8B") : Qt.color("#7A5900")' in main_text
    assert _contrast_ratio("#7A5900", "#FFFCF0") >= 4.5
    assert _contrast_ratio("#C82624", "#FFF2F0") >= 4.5
    assert _contrast_ratio("#C82624", "#F7F0D8") >= 4.5


def test_light_theme_runtime_palette_meets_normal_text_contrast(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)

    try:
        controller.setThemeMode("light")
        app.processEvents()
        colors = root.property("colors")
        if hasattr(colors, "toVariant"):
            colors = colors.toVariant()

        def color_name(name):
            return colors[name].name()

        assert _contrast_ratio(color_name("text"), color_name("window")) >= 4.5
        assert _contrast_ratio(color_name("muted"), color_name("surface")) >= 4.5
        assert _contrast_ratio(color_name("warning"), color_name("surface")) >= 4.5
        assert _contrast_ratio(color_name("danger"), QColor("#FFF2F0").name()) >= 4.5
        assert _contrast_ratio(color_name("success"), QColor("#EEF8F0").name()) >= 4.5
        assert _contrast_ratio(color_name("onAction"), color_name("action")) >= 4.5
        assert _contrast_ratio(color_name("onAccent"), color_name("danger")) >= 4.5
    finally:
        _close_main_qml(app, controller, engine)


def _wait_for_gui(predicate, timeout=3.0):
    """Pump the Qt event loop and release the GIL for Python conversion workers."""
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _click_control(root, name):
    item = root.findChild(QQuickItem, name)
    assert item is not None and item.isVisible() and item.isEnabled(), name
    point = item.mapToScene(item.boundingRect().center())
    assert 0 < point.x() < root.width() and 0 < point.y() < root.height(), name
    QTest.mouseClick(
        root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point.toPoint()
    )
    QCoreApplication.processEvents()


def test_convert_review_edit_and_export_subset_then_append(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    folder = tmp_path / "work"
    folder.mkdir()
    contents = {
        "a.txt": "Shore one",
        "b.txt": "Forest",
        "c.txt": "Along the shore",
    }
    for name, body in contents.items():
        (folder / name).write_text(body, encoding="utf-8")
    try:
        root.resize(820, 560)
        root.requestActivate()
        controller.setOcrEnabled(False)
        controller.setSaveCombined(True)
        assert controller.addFolders([str(folder)])
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "convertButton").width() > 0)
        _click_control(root, "convertButton")
        assert _wait_for_gui(lambda: not controller.converting, 30), controller.statusText
        assert controller.successfulResultCount == 3, controller.statusText
        assert controller.exportCount == 3

        QTest.keyClick(root, Qt.Key_F, Qt.ControlModifier)
        search = root.findChild(QQuickItem, "resultSearch")
        assert search.hasActiveFocus()
        for key in (Qt.Key_S, Qt.Key_H, Qt.Key_O, Qt.Key_R, Qt.Key_E):
            QTest.keyClick(root, key)
        assert _wait_for_gui(lambda: controller.filteredResults.rowCount() == 2)
        assert controller.exportCount == 3
        # A click gives buttons focus on Windows and Linux, but not on macOS.
        root.findChild(QQuickItem, "onlyMatches").forceActiveFocus()
        _click_control(root, "onlyMatches")
        assert controller.exportCount == 2
        assert root.findChild(QQuickItem, "reviewList").hasActiveFocus()
        assert controller.selectedName == "work/a.txt"
        QTest.keyClick(root, Qt.Key_Down)
        assert controller.selectedName == "work/c.txt"
        QTest.keyClick(root, Qt.Key_Space)
        assert controller.exportCount == 1
        QTest.keyClick(root, Qt.Key_Space)
        assert controller.exportCount == 2

        _click_control(root, "editMarkdownButton")
        editor = root.findChild(QObject, "markdownEditor")
        draft = root.findChild(QQuickItem, "editDraft")
        assert draft.hasActiveFocus()
        assert draft.property("text") == "Along the shore"
        revision = "# Shore report\n\n**Revised** observations.\n"
        draft.setProperty("text", revision)
        preview = root.findChild(QQuickItem, "editPreview")
        assert _wait_for_gui(lambda: "Revised" in preview.property("document"))
        QTest.keyClick(root, Qt.Key_Escape)
        assert editor.property("confirming")
        _click_control(root, "keepEditing")
        QTest.keyClick(root, Qt.Key_Return, Qt.ControlModifier)
        assert _wait_for_gui(lambda: not editor.property("visible"))
        assert controller.selectedEdited and controller.selectedMarkdown == revision

        _click_control(root, "copySelectionButton")
        expected = "## work/a.txt\n\nShore one\n\n## work/c.txt\n\n" + revision
        assert app.clipboard().text() == expected
        target = tmp_path / "selection.md"
        controller.saveCombinedOutput(str(target))
        assert target.read_text(encoding="utf-8") == expected
        assert controller.unsavedCount == 1
        assert (folder / "c.txt").read_text(encoding="utf-8") == contents["c.txt"]
        _click_control(root, "clearSearch")
        _click_control(root, "selectUnsaved")
        assert [item.name for item in controller.result_model.included_items()] == ["work/b.txt"]

        later = tmp_path / "another.txt"
        later.write_text("Another file", encoding="utf-8")
        assert controller.addFiles([str(later)])
        assert controller.pendingCount == 1
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "convertButton").width() > 0)
        _click_control(root, "convertButton")
        assert _wait_for_gui(lambda: not controller.converting, 30), controller.statusText
        assert controller.totalCount == 1
        assert controller.successfulResultCount == 4 and controller.unsavedCount == 2
        assert controller.selectedMarkdown == revision
        assert controller.exportCount == 1
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_saving_during_conversion_uses_results_checked_when_picker_opened(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    paths = [str(tmp_path / name) for name in ("early.pdf", "second.txt", "late.pdf")]
    try:
        controller.setOutputFolder(str(tmp_path))
        controller.setSaveCombined(True)
        controller.setReduceMotion(True)
        controller.addFiles(paths)
        root.requestActivate()
        controller._converting = True
        controller._total_count = len(paths)
        controller.convertingChanged.emit()
        controller._handle_item_finished(paths[0], ConversionOutcome("First"), False)
        button = root.findChild(QQuickItem, "saveResultsButton")
        assert _wait_for_gui(lambda: root.isActive() and button.isVisible() and button.isEnabled())
        QTest.keyClick(root, Qt.Key_S, Qt.ControlModifier)
        dialog = root.findChild(QObject, "saveCombinedDialog")
        assert _wait_for_gui(lambda: dialog.property("visible"))
        output = tmp_path / "early.md"
        assert Path(dialog.property("selectedFile").toLocalFile()) == output
        controller._handle_item_finished(paths[1], ConversionOutcome("Second"), False)
        assert controller.exportCount == 2
        assert QMetaObject.invokeMethod(dialog, "accept")
        assert _wait_for_gui(output.exists)
        assert output.read_text(encoding="utf-8") == "First"
        assert controller.result_model.unsaved_sources == {paths[1]}

        assert _wait_for_gui(lambda: not dialog.property("visible"))
        _click_control(root, "saveAllResultsButton")
        folder = root.findChild(QObject, "saveAllResultsDialog")
        assert _wait_for_gui(lambda: folder.property("visible"))
        controller._handle_item_finished(paths[2], ConversionOutcome("Third"), False)
        assert folder.setProperty("selectedFolder", QUrl.fromLocalFile(str(tmp_path)))
        assert QMetaObject.invokeMethod(folder, "accept")
        assert _wait_for_gui(lambda: (tmp_path / "second.md").exists())
        assert (tmp_path / "early_1.md").read_text(encoding="utf-8") == "First"
        assert (tmp_path / "second.md").read_text(encoding="utf-8") == "Second"
        assert not (tmp_path / "late.md").exists()
        assert controller.result_model.unsaved_sources == {paths[2]}
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_only_matches_uses_the_text_just_typed(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.addFiles(["a.txt", "b.txt"])
        controller._handle_finished({
            "a.txt": ConversionOutcome("shore"), "b.txt": ConversionOutcome("shoreline"),
        })
        controller.setResultQuery("shore")
        search = root.findChild(QQuickItem, "resultSearch")
        assert _wait_for_gui(lambda: search.isVisible() and search.width() > 0)
        search.forceActiveFocus()
        search.setProperty("cursorPosition", 5)
        QTest.keyClick(root, Qt.Key_L)
        assert search.property("text") == "shorel"
        _click_control(root, "onlyMatches")
        assert controller.exportSources() == ["b.txt"]
        assert controller.selectedSource == "b.txt"
    finally:
        _close_main_qml(app, controller, engine)


def test_image_copy_keeps_its_document_when_search_changes(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.addFiles(["photo.pdf", "other.txt"])
        asset = ConversionAsset("plot.png", None, "temp/plot.png", None, "image")
        controller._handle_finished({
            "photo.pdf": ConversionOutcome("![Plot](temp/plot.png)", assets=[asset]),
            "other.txt": ConversionOutcome("Unrelated"),
        })
        controller.setResultIncluded(0, False)
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "copyDocumentButton").width() > 0)
        _click_control(root, "copyDocumentButton")
        assert root.findChild(QObject, "copyMarkdownDialog").property("visible")
        controller.setResultQuery("unrelated")
        assert controller.selectedSource == "other.txt"
        _click_control(root, "copyMarkdownForChatsButton")
        assert app.clipboard().text() == "[Image: Plot]"
        assert controller.exportSources() == ["other.txt"]
    finally:
        _close_main_qml(app, controller, engine)


def test_editor_keeps_its_document_when_search_changes(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.addFiles(["one.txt", "two.txt"])
        controller._handle_finished({
            "one.txt": ConversionOutcome("First"), "two.txt": ConversionOutcome("Unrelated"),
        })
        assert controller.applyMarkdownEdit("one.txt", "In progress")
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "editMarkdownButton").width() > 0)
        _click_control(root, "editMarkdownButton")
        draft = root.findChild(QQuickItem, "editDraft")
        assert draft.property("text") == "In progress"
        controller.setResultQuery("unrelated")
        assert controller.selectedSource == "two.txt"
        _click_control(root, "restoreOriginal")
        assert draft.property("text") == "First"
        draft.setProperty("text", "Reviewed")
        _click_control(root, "applyEdit")
        assert not root.findChild(QObject, "markdownEditor").property("visible")
        assert controller.selectedMarkdown == "Unrelated"
        controller.setResultQuery("reviewed")
        assert controller.selectedSource == "one.txt"
        assert controller.selectedMarkdown == "Reviewed"
    finally:
        _close_main_qml(app, controller, engine)


def test_image_copy_dialog_keeps_the_requested_batch_while_converting(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    paths = ["photo.pdf", "caption.txt", "later.txt"]
    asset = ConversionAsset("plot.png", None, "temp/plot.png", None, "image")
    try:
        controller.addFiles(paths)
        controller._converting = True
        controller._total_count = len(paths)
        controller.convertingChanged.emit()
        controller._handle_item_finished(
            paths[0], ConversionOutcome("![Plot](temp/plot.png)", assets=[asset]), False,
        )
        controller._handle_item_finished(paths[1], ConversionOutcome("Survey"), False)
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "copySelectionButton").isVisible())
        _click_control(root, "copySelectionButton")
        dialog = root.findChild(QObject, "copyMarkdownDialog")
        assert dialog.property("visible")
        controller._handle_item_finished(paths[2], ConversionOutcome("Later"), False)
        assert controller.exportCount == 3
        _click_control(root, "copyMarkdownForChatsButton")
        assert app.clipboard().text() == "## photo.pdf\n\n[Image: Plot]\n\n## caption.txt\n\nSurvey"
        assert controller.unsavedCount == 3
    finally:
        _close_main_qml(app, controller, engine)


def test_preview_preserves_raw_text_errors_and_active_row_during_a_batch(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    sources = [str(tmp_path / f"note-{i}.txt") for i in range(100)]
    data = {source: ConversionOutcome(f"# Title {i}\n\n**Note**") for i, source in enumerate(sources)}
    renders = []
    compact = controller._compact_preview_html

    def track_preview(html):
        renders.append(html)
        return compact(html)

    monkeypatch.setattr(controller, "_compact_preview_html", track_preview)
    try:
        root.resize(820, 560)
        controller.addFiles(sources)
        queue = root.findChild(QQuickItem, "queueList")
        assert _wait_for_gui(lambda: queue.property("contentHeight") > queue.height() > 0)
        assert queue.property("contentY") == queue.property("originY")
        for source, outcome in data.items():
            controller._handle_item_finished(source, outcome, False)
            app.processEvents()
        controller._handle_finished(data)
        app.processEvents()
        assert len(renders) == 1
        _click_control(root, "rawTab")
        plain = root.findChild(QQuickItem, "plainPreviewText")
        assert plain.isVisible()
        assert plain.property("text") == data[sources[0]].markdown
        _click_control(root, "renderedTab")
        assert not plain.isVisible()

        controller.selectResult(10)
        controller.addFiles(["broken.pdf"])
        app.processEvents()
        controller._converting = True
        controller.convertingChanged.emit()
        error = ConversionOutcome("<error> The PDF could not be opened.")
        controller._handle_item_finished("broken.pdf", error, True)
        controller._handle_finished({"broken.pdf": error})
        results = root.findChild(QQuickItem, "reviewList")

        def active_row_visible():
            row = results.property("currentItem")
            if row is None:
                return False
            point = row.mapToItem(results, row.boundingRect().center())
            return 0 <= point.y() < results.height() and row.property("resultIndex") == 10

        assert _wait_for_gui(active_row_visible)
        _click_control(root, "failureFilter")
        assert controller.selectedResultFailed
        plain = root.findChild(QQuickItem, "plainPreviewText")
        assert plain.isVisible()
        assert plain.property("text") == error.markdown
        assert not root.findChild(QQuickItem, "editMarkdownButton").isVisible()
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_workspace_models_are_released_on_the_gui_thread(monkeypatch, tmp_path):
    app, controller, engine, _ = _load_main_qml(monkeypatch, tmp_path)
    released = []
    for model in (controller.result_model, controller.queue_model, controller.result_filter):
        model.destroyed.connect(
            lambda _obj=None, name=type(model).__name__: released.append(
                (name, QThread.currentThread() == app.thread())
            )
        )
    _close_main_qml(app, controller, engine)
    assert sorted(released) == [("QueueModel", True), ("ResultFilter", True), ("ResultModel", True)]


def test_filter_and_both_previews_agree_on_unicode_matches(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.addFiles(["city.txt"])
        controller._handle_finished({
            "city.txt": ConversionOutcome("📓 İstanbul and 📍 ISTANBUL"),
        })
        controller.setResultQuery("istanbul")
        assert controller.filteredResults.rowCount() == 1
        for mode, name in (("rendered", "documentPreviewText"), ("raw", "plainPreviewText")):
            controller.setPreviewMode(mode)
            area = root.findChild(QQuickItem, name)
            assert _wait_for_gui(lambda: area.property("selectedText") == "İstanbul"), mode
            _click_control(root, "nextMatch")
            assert area.property("selectedText") == "ISTANBUL", mode
    finally:
        _close_main_qml(app, controller, engine)


def test_search_finds_literal_matches_and_reaches_wide_table_columns(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        root.resize(820, 560)
        table = (
            "| " + " | ".join(f"Sample{i:02}" for i in range(24)) + " |\n"
            + "| --- " * 24 + "|\n" + "| 123456789012 " * 24 + "|"
        )
        controller.addFiles(["data.csv"])
        controller._handle_finished({
            "data.csv": ConversionOutcome("First a+b, then A+B.\n\n" + table),
        })
        controller.setResultQuery("a+b")
        label = root.findChild(QQuickItem, "matchPosition")
        area = root.findChild(QQuickItem, "documentPreviewText")
        assert _wait_for_gui(lambda: label.property("text") == "1 / 2")
        assert area.property("selectedText") == "a+b"
        _click_control(root, "nextMatch")
        assert label.property("text") == "2 / 2"
        assert area.property("selectedText") == "A+B"
        _click_control(root, "nextMatch")
        assert area.property("selectedText") == "a+b"
        _click_control(root, "previousMatch")
        assert area.property("selectedText") == "A+B"
        controller.setResultQuery("Sample23")
        view = root.findChild(QQuickItem, "documentPreview")
        flick = view.property("contentItem")
        assert _wait_for_gui(lambda: flick.property("contentX") > 0)
        assert area.property("selectedText") == "Sample23"
        assert area.width() >= view.property("contentWidth") > view.width()
        _click_control(root, "clearSearch")
        assert _wait_for_gui(lambda: not area.property("selectedText"))
        assert flick.property("contentX") == 0
        for width in (1180, 820):
            root.resize(width, 620)
            assert _wait_for_gui(
                lambda: 700 < view.width() < 820 if width == 820 else view.width() > 1000
            )
            assert _wait_for_gui(
                lambda: area.width() >= area.property("contentWidth") > view.width()
            ), (width, area.width(), area.property("contentWidth"), view.width())
            flick.setProperty("contentX", view.property("contentWidth") - view.width())
            assert flick.property("contentX") > 0
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_window_close_resumes_after_editor_but_respects_unsaved_results(monkeypatch, tmp_path):
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.addFiles(["one.txt"])
        controller._handle_finished({"one.txt": ConversionOutcome("First")})
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "editMarkdownButton").width() > 0)
        dialog = root.findChild(QObject, "discardResultsDialog")
        _click_control(root, "editMarkdownButton")
        assert not root.close()
        assert _wait_for_gui(lambda: dialog.property("visible"))
        _click_control(root, "keepResults")
        _click_control(root, "editMarkdownButton")
        root.findChild(QQuickItem, "editDraft").setProperty("text", "Unsaved draft")
        assert not root.close()
        _click_control(root, "discardEdit")
        assert _wait_for_gui(lambda: dialog.property("visible"))
        assert root.isVisible() and controller.selectedMarkdown == "First"
        _click_control(root, "keepResults")
        controller.saveAllResultsToFolder(str(tmp_path))
        _click_control(root, "editMarkdownButton")
        root.close()
        assert _wait_for_gui(lambda: not root.isVisible())
        assert (tmp_path / "one.md").read_text(encoding="utf-8") == "First"
    finally:
        _close_main_qml(app, controller, engine)


def test_close_and_single_row_removal_respect_drafts_and_saved_results(monkeypatch, tmp_path):
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        controller.addFiles(["one.txt", "two.txt"])
        controller._handle_finished({
            "one.txt": ConversionOutcome("One"),
            "two.txt": ConversionOutcome("Two"),
        })
        controller.saveAllResultsToFolder(str(tmp_path))
        assert not controller.hasUnsavedSuccessfulResults
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "editMarkdownButton").width() > 0)
        _click_control(root, "editMarkdownButton")
        editor = root.findChild(QObject, "markdownEditor")
        draft = root.findChild(QQuickItem, "editDraft")
        draft.setProperty("text", "Changed")
        assert not root.close()
        assert editor.property("confirming") and root.isVisible()
        _click_control(root, "keepEditing")
        _click_control(root, "applyEdit")
        assert controller.selectedMarkdown == "Changed" and controller.unsavedCount == 1
        assert not root.close()
        dialog = root.findChild(QObject, "discardResultsDialog")
        assert dialog.property("visible") and not dialog.property("removalName")
        _click_control(root, "keepResults")
        _click_control(root, "editMarkdownButton")
        _click_control(root, "restoreOriginal")
        assert draft.property("text") == "One"
        _click_control(root, "cancelEdit")
        _click_control(root, "discardEdit")
        assert controller.selectedMarkdown == "Changed"
        _click_control(root, "inputsTab")
        controller.removeQueued(0)
        assert dialog.property("visible") and dialog.property("removalName") == "one.txt"
        _click_control(root, "discardResults")
        assert controller.selectedMarkdown == "Two"
        assert controller.queue_model.sources() == ["two.txt"]
        assert not controller.hasUnsavedSuccessfulResults
        assert (tmp_path / "one.md").read_text(encoding="utf-8") == "One"
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_page_comparison_only_flags_explicit_sign_reversals():
    from markitdowngui.ui_qml.page_review import _changed_signs

    assert _changed_signs("2026-03-09 Beach-17 - 7 +1 −1", "−1 +1 +03 +09 +17 +7") == []
    assert _changed_signs("−2.50 +2.50 -2.50 +1,8%", "-2.50 +2.50 +2.50 −1,8%") == [
        ("−2.50", "+2.50"), ("+1,8%", "−1,8%"),
    ]


def test_page_review_keeps_drafts_separate_and_undo_restores_export(monkeypatch, tmp_path):
    from PIL import Image
    from markitdowngui.core import readers

    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "docling_ready", lambda: True)
    monkeypatch.setattr(readers, "docling_supported", lambda: True)
    monkeypatch.setattr(readers, "read_pages", lambda reader, files, **kwargs: (
        [{"0.png": "First page", "1.png": "Beach-17 -1.8"}[file.name] for file in files]
        if reader == "vision" else ["## Beach-17 +1.8"]
    ))
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        root.resize(820, 560)
        path = tmp_path / "two.tiff"
        first = Image.new("RGB", (100, 100), "white")
        first.save(path, save_all=True, append_images=[Image.new("RGB", (100, 100), "red")])
        assert controller.openInputs([str(path)])
        assert _wait_for_gui(lambda: controller.canReviewPages and not controller.converting)
        original = "First page\n\nBeach-17 -1.8"
        assert controller.selectedMarkdown == original
        _click_control(root, "reviewPagesButton")
        review = controller.reader
        assert _wait_for_gui(lambda: review.image and not review.busy)
        number = root.findChild(QQuickItem, "reviewPageNumber")
        assert number.property("text") == "1"
        _click_control(root, "reviewPageNumber")
        number.setProperty("text", "2")
        QTest.keyClick(root, Qt.Key.Key_Return)
        assert _wait_for_gui(lambda: review.index == 1 and not review.busy)
        _click_control(root, "previousPage")
        assert _wait_for_gui(lambda: review.index == 0 and not review.busy)
        assert number.property("text") == "1"
        _click_control(root, "nextPage")
        assert _wait_for_gui(lambda: review.index == 1 and not review.busy)
        _click_control(root, "read_docling")
        draft = root.findChild(QQuickItem, "pageDraft")
        assert _wait_for_gui(lambda: not review.busy and draft.property("text") == "## Beach-17 +1.8")
        assert "−1.8 → +1.8" in review.message and not review.failed
        # Visibility changes before Qt lays out the new warning. The right edge
        # of every action row must fit even with wide Windows font metrics.
        for action in ("read_docling", "showChangedValue", "editPage", "applyPage"):
            button = root.findChild(QQuickItem, action)
            assert _wait_for_gui(lambda: (
                button.isVisible() and button.width() > 0
                and button.mapToScene(QPointF(0, 0)).x() >= 16
                and button.mapToScene(QPointF(button.width(), 0)).x() <= root.width() - 16
            )), (action, button.mapToScene(QPointF(0, 0)), button.width(), root.width())
        _click_control(root, "showChangedValue")
        assert root.findChild(QQuickItem, "reviewPreviewText").property("selectedText") == "+1.8"
        assert controller.selectedMarkdown == original
        _click_control(root, "editPage")
        assert draft.hasActiveFocus()
        draft.setProperty("text", "## Corrected")
        assert not number.isEnabled()
        assert not root.findChild(QQuickItem, "previousPage").isEnabled()
        assert not root.findChild(QQuickItem, "finishReview").isEnabled()
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "applyPage").width() > 0)
        _click_control(root, "applyPage")
        assert _wait_for_gui(lambda: controller.selectedMarkdown == "First page\n\n## Corrected")
        assert not review.message
        output = tmp_path / "export.md"
        controller.saveCombinedOutput(str(output))
        assert output.read_text() == controller.selectedMarkdown
        assert controller.unsavedCount == 0
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "undoPage").width() > 0)
        _click_control(root, "undoPage")
        assert controller.selectedMarkdown == original and controller.unsavedCount == 1
        draft.setProperty("text", "")
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "applyPage").isEnabled())
        _click_control(root, "applyPage")
        assert controller.selectedMarkdown == "First page" and review.count == 2
        _click_control(root, "finishReview")
        assert controller.applyMarkdownEdit(str(path), "Full edit")
        assert not controller.canReviewPages
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_preview_column_order_is_local_to_one_page_and_reversible(monkeypatch, tmp_path):
    from PIL import Image
    from markitdowngui.core import readers

    calls = []

    def read(provider, images, *, on_completed, on_layout):
        calls.append(provider)
        on_layout(1, readers.VisionLayout("Left 1\n\nLeft 2\n\nRight 1"))
        return ["Intro", "Left 1\n\nRight 1\n\nLeft 2"]

    warnings = []
    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "read_pages", read)
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        path = tmp_path / "notes.tiff"
        image = Image.new("RGB", (40, 40), "grey")
        image.save(path, save_all=True, append_images=[image])
        controller.setReaderChoice("vision")
        assert controller.openInputs([str(path)])
        assert _wait_for_gui(lambda: controller.canReviewPages and not controller.converting)
        before = controller.selectedMarkdown
        assert "column order on page 2" in controller.selectedDetail
        _click_control(root, "reviewPagesButton")
        review = controller.reader
        assert _wait_for_gui(lambda: review.image and not review.busy)
        assert review.index == 1
        _click_control(root, "previewColumns")
        assert controller.selectedMarkdown == before
        # Wait until the two draft buttons have separate, clickable bounds.
        reset = root.findChild(QQuickItem, "resetPage")
        apply = root.findChild(QQuickItem, "applyPage")
        assert _wait_for_gui(lambda: 0 < reset.width() and reset.x() + reset.width() <= apply.x())
        _click_control(root, "resetPage")
        assert controller.selectedMarkdown == before
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "previewColumns").isVisible())
        _click_control(root, "previewColumns")
        assert _wait_for_gui(lambda: apply.width() > 0 and apply.isVisible())
        _click_control(root, "applyPage")
        assert controller.selectedMarkdown == "Intro\n\nLeft 1\n\nLeft 2\n\nRight 1"
        assert "column order" not in controller.selectedDetail
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "undoPage").width() > 0)
        _click_control(root, "undoPage")
        assert controller.selectedMarkdown == before
        assert review.hasColumns and calls == ["vision"]
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_review_opens_on_an_empty_scan_and_can_correct_it(monkeypatch, tmp_path):
    from PIL import Image
    from markitdowngui.core import readers

    warnings = []
    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "read_pages", lambda *args, **kwargs: ["North", "", "South"])
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        path = tmp_path / "log.tiff"
        frames = [Image.new("RGB", (40, 40), colour) for colour in ("blue", "white", "grey")]
        frames[0].save(path, save_all=True, append_images=frames[1:])
        controller.setReaderChoice("vision")
        assert controller.openInputs([str(path)])
        assert _wait_for_gui(lambda: controller.canReviewPages and not controller.converting)
        assert controller.selectedMarkdown == "North\n\nSouth"
        assert "No text on page 2" in controller.selectedDetail
        _click_control(root, "reviewPagesButton")
        review = controller.reader
        assert _wait_for_gui(lambda: review.image and not review.busy)
        assert review.index == 1
        assert review.apply("East", "vision")
        assert controller.selectedMarkdown == "North\n\nEast\n\nSouth"
        assert "No text" not in controller.selectedDetail
        review.undo()
        assert "No text on page 2" in controller.selectedDetail
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_queue_uses_same_vision_as_single_and_retry_only_replaces_failed_image(monkeypatch, tmp_path):
    from PIL import Image
    from markitdowngui.core import readers
    calls = []

    def read(provider, images, *, on_completed=None, on_layout=None):
        calls.append((provider, len(images)))
        return ["Shoreline survey"] * len(images)

    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "read_pages", read)
    source = tmp_path / "folder"
    source.mkdir()
    path = source / "scan.png"
    Image.new("RGB", (40, 40)).save(path)
    (source / "notes.txt").write_text("Digital page", encoding="utf-8")
    warnings = []
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path, warnings)
    try:
        assert controller.openInputs([str(source)])
        assert not controller.converting
        assert _wait_for_gui(lambda: root.findChild(QQuickItem, "quickReader").width() > 0)
        assert root.findChild(QQuickItem, "quickReader").property("currentText") == "Apple Vision"
        _click_control(root, "convertButton")
        assert _wait_for_gui(lambda: not controller.converting, timeout=15)
        assert controller.exportCount == 2 and calls == [("vision", 1)]
        row = controller.result_model.row_for(str(path))
        assert controller.result_model.item_at(row).outcome.markdown == "Shoreline survey"
        assert controller.result_model.item_at(row).outcome.backend == "vision"
        controller.setReaderChoice("none")
        second = tmp_path / "second.png"
        Image.new("RGB", (10, 10)).save(second)
        controller.addFiles([str(second)])
        controller.convert()
        assert _wait_for_gui(lambda: not controller.converting)
        assert controller.failedResultCount == 1 and controller.exportCount == 2
        controller.setReaderChoice("vision")
        controller.retryFailedResults()
        assert _wait_for_gui(lambda: not controller.converting)
        assert calls == [("vision", 1)] * 2
        assert controller.failedResultCount == 0 and controller.exportCount == 3
        assert not warnings
    finally:
        _close_main_qml(app, controller, engine)


def test_cancel_reader_stops_helper_and_leaves_file_pending(monkeypatch, tmp_path):
    import sys
    from PIL import Image
    from markitdowngui.core import readers
    marker = tmp_path / "reading"
    path = tmp_path / "scan.png"
    Image.new("RGB", (10, 10)).save(path)
    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    def delayed(_reader, _files, *, on_completed=None, on_layout=None):
        readers._run([sys.executable, "-c",
                      "import sys,time,pathlib;pathlib.Path(sys.argv[1]).touch();time.sleep(15)", marker])
        return ["Late output"]
    monkeypatch.setattr(readers, "read_pages", delayed)
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        assert controller.openInputs([str(path)])
        assert _wait_for_gui(marker.exists)
        assert controller.canInterruptReader
        controller.cancel()
        assert _wait_for_gui(lambda: not controller.converting, timeout=3.0)
        assert not controller.hasResults
        assert controller.pendingCount == 1
    finally:
        _close_main_qml(app, controller, engine)


def test_cancel_review_stops_tesseract_and_preserves_draft(monkeypatch, tmp_path):
    import shlex
    import pytest
    from PIL import Image
    from markitdowngui.core import readers
    if not Path("/bin/sh").exists():
        pytest.skip("Uses a POSIX stub executable")
    marker = tmp_path / "reading"
    tesseract = tmp_path / "test tesseract"
    tesseract.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\nexec sleep 15\n")
    tesseract.chmod(0o700)
    path = tmp_path / "scan.png"
    Image.new("RGB", (10, 10)).save(path)
    monkeypatch.setattr(readers, "vision_supported", lambda: True)
    monkeypatch.setattr(readers, "read_pages", lambda *_, **kwargs: ["Original text"])
    app, controller, engine, root = _load_main_qml(monkeypatch, tmp_path)
    try:
        controller.setTesseractPath(str(tesseract))
        assert controller.openInputs([str(path)])
        assert _wait_for_gui(lambda: controller.canReviewPages and not controller.converting)
        _click_control(root, "reviewPagesButton")
        review = controller.reader
        assert _wait_for_gui(lambda: review.image and not review.busy)
        _click_control(root, "read_local")
        assert _wait_for_gui(marker.exists)
        review.cancel()
        assert _wait_for_gui(lambda: not review.busy, timeout=3.0)
        assert "Cancelled" in review.message
        assert root.findChild(QQuickItem, "pageDraft").property("text") == "Original text"
        assert controller.selectedMarkdown == "Original text"
    finally:
        _close_main_qml(app, controller, engine)
