"""Render the README screenshots with Qt and sample documents.

From the repository root, run `uv run --frozen --extra test python docs/screenshots/capture.py`.
Pass --out /tmp/preview to inspect the captures before updating the tracked files.
"""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_SCALE_FACTOR"] = "1"

from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QSettings, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest

from markitdowngui.core.conversion import ConversionOutcome
from markitdowngui.ui_qml.app import _configure_style, _platform_font
from markitdowngui.ui_qml.controller import AppController


SURVEY = """# Shoreline survey

At low tide, the eastern shore of **Lindisfarne** reveals a band of eelgrass. In September, the field team returned to measure how much the meadow had grown.

## Field observations

The team surveyed three stations along a 1.2 km transect. The densest growth was at the sheltered inlet.

| Station | Cover | Change |
| --- | --- | --- |
| North bank | 42% | +6% |
| Sheltered inlet | 78% | +12% |
| Outer flats | 31% | −3% |

## Next visit

Repeat the survey at spring tide and check the salinity logger.
"""

SAMPLES = {
    "Shoreline survey.docx": SURVEY,
    "Station readings.xlsx": SURVEY[SURVEY.index("| Station") : SURVEY.index("## Next")],
    "Transect notes.pdf": (
        "At each station, the team followed the markers from the last survey. "
        "Three plots were sampled at each marker. The third marker on the outer flats needs replacing."
    ),
    "Sampling plan.pptx": "# Spring tide\n\n- Check the weather\n- Mark out the plots\n- Review the route home",
    "Field log.md": "# Field log\n\nVisibility was good. The team finished sampling one hour before high tide.",
    "Salinity.csv": "| Site | Salinity |\n| --- | --- |\n| North bank | 32 |\n| Sheltered inlet | 31 |",
    "Tide tables.pdf": "Low water at 07:25 and 19:42. High water at 13:30. All times are local.",
}


def capture(output: Path, theme: str, language: str) -> None:
    _configure_style()
    app = QGuiApplication([])
    app.setFont(_platform_font())
    app.setOrganizationName("MarkItDown")
    app.setApplicationName("Screenshot preview")
    controller = AppController()
    engine = QQmlApplicationEngine()
    with tempfile.TemporaryDirectory() as temporary:
        controller.settings.settings = QSettings(
            str(Path(temporary) / "preview.ini"), QSettings.Format.IniFormat
        )
        controller.setThemeMode(theme)
        controller.setLanguage(language)
        controller.setReduceMotion(True)
        engine.rootContext().setContextProperty("app", controller)
        engine.load(QUrl.fromLocalFile(str(Path.cwd() / "markitdowngui/qml/Main.qml")))
        if not engine.rootObjects():
            raise RuntimeError("Qt Quick could not load Main.qml")
        window = engine.rootObjects()[0]
        window.resize(1180, 760)

        def save(name: str) -> None:
            # Let the renderer settle after resizing, changing tabs or editing a draft.
            QTest.qWait(240)
            path = output / name
            path.parent.mkdir(exist_ok=True, parents=True)
            if not window.grabWindow().save(str(path)):
                raise OSError(f"Could not write {path}")

        save("docs/screenshots/start.png")
        results = {
            f"/Documents/Fieldwork/{name}": ConversionOutcome(text)
            for name, text in SAMPLES.items()
        }
        controller.addFiles(list(results))
        controller.result_model.set_results(results)
        controller.selectResult(0)
        controller.resultsChanged.emit()
        controller.conversionActivityChanged.emit()
        controller.includeAllResults(False)
        for row in (0, 1, 2, 4):
            controller.setResultIncluded(row, True)
        save("image.png")
        editor = window.findChild(QObject, "markdownEditor")
        QMetaObject.invokeMethod(editor, "begin")
        draft = window.findChild(QObject, "editDraft")
        draft.setProperty("text", SURVEY.replace("In September", "On 18 September"))
        draft.setProperty("cursorPosition", SURVEY.index("In September") + len("On 18 September"))
        save("docs/screenshots/editor.png")
        QMetaObject.invokeMethod(editor, "reject")
        window.setProperty("pageIndex", 1)
        save("docs/screenshots/settings.png")
        window.setProperty("pageIndex", 2)
        save("docs/screenshots/help.png")
        window.hide()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(engine, QEvent.Type.DeferredDelete)
        controller.shutdown()
        controller.deleteLater()
        QCoreApplication.sendPostedEvents(controller, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path.cwd())
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--language", choices=("en", "zh_CN", "zh_TW"), default="en")
    args = parser.parse_args()
    capture(args.out, args.theme, args.language)
