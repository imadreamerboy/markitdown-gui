from __future__ import annotations

from collections.abc import Callable

BASE_HIDDENIMPORTS = (
    "packaging.version",
    "requests",
    "charset_normalizer",
    "charset_normalizer.md",
    "charset_normalizer.md__mypyc",
)
MANDATORY_HIDDENIMPORT_PACKAGES = (
    "markitdown",
    "charset_normalizer",
)
OPTIONAL_HIDDENIMPORT_PACKAGES = (
)
OPTIONAL_HIDDENIMPORTS = (
    "azure.ai.documentintelligence",
    "azure.ai.documentintelligence.aio",
    "azure.identity",
    "docling_core.types.doc",
    "docling_core.types.doc.base",
    "docling_core.types.doc.document",
    "docling_core.types.doc.labels",
    "docling_parse.pdf_parser",
    "anydoc",
    "anydoc._anydoc",
    "glmocr",
    "glmocr.api",
    "glmocr.config",
    "glmocr.maas_client",
    "glmocr.parser_result",
    "glmocr.parser_result.base",
    "glmocr.parser_result.pipeline_result",
    "glmocr.utils",
    "glmocr.utils.image_utils",
    "glmocr.utils.logging",
    "glmocr.utils.markdown_utils",
    "markitdown_pdf_images",
    "markitdown_pdf_images.converter",
    "markitdown_pdf_images.export",
    "markitdown_pdf_images.models",
    "markitdown_pdf_images.ocr",
    "markitdown_pdf_images.pipeline",
    "markitdown_pdf_images.vector",
    "pdf_inspector",
    "pdf_inspector.pdf_inspector",
    "pypdfium2",
    "pypdfium2_raw",
    "pytesseract",
)
BASE_DATAS = (
    ("markitdowngui/qml", "markitdowngui/qml"),
    ("markitdowngui/resources/readers", "markitdowngui/resources/readers"),
    ("markitdowngui/resources/icons", "markitdowngui/resources/icons"),
    ("markitdowngui/resources/markitdown-gui.ico", "markitdowngui/resources"),
    ("markitdowngui/resources/markitdown-gui.png", "markitdowngui/resources"),
    ("markitdowngui/resources/moon.svg", "markitdowngui/resources"),
    ("markitdowngui/resources/sun.svg", "markitdowngui/resources"),
    ("LICENSE", "."),
    ("THIRD_PARTY_NOTICES.md", "."),
)
OPTIONAL_DATA_PACKAGES = (
    "docling_parse",
    "magika",
    "pypdfium2",
    "pypdfium2_raw",
)
BASE_EXCLUDES = (
    "tkinter",
    "_tkinter",
    "pytest",
    "_pytest",
    "pygments",
)
OPTIONAL_EXCLUDES = (
    "accelerate",
    "glmocr.cli",
    "glmocr.dataloader",
    "glmocr.layout",
    "glmocr.ocr_client",
    "glmocr.pipeline",
    "glmocr.postprocess",
    "glmocr.server",
    "glmocr.tests",
    "huggingface_hub",
    "sentencepiece",
    "tensorboard",
    "torch",
    "torch.utils.tensorboard",
    "torch.utils.viz",
    "torchvision",
    "transformers",
    "tree_sitter",
)


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def build_hiddenimports(
    collect_submodules: Callable[[str], list[str]],
    *,
    warn: Callable[[str], None] | None = None,
) -> list[str]:
    hiddenimports = list(BASE_HIDDENIMPORTS)

    for package in MANDATORY_HIDDENIMPORT_PACKAGES:
        hiddenimports.extend(collect_submodules(package))

    hiddenimports.extend(OPTIONAL_HIDDENIMPORTS)

    return _dedupe(hiddenimports)


# We select Basic in ui_qml.app. macOS controls also link to Fusion, so both
# are required even when the system appearance changes.
_UNUSED_MAC_STYLES = ("FluentWinUI3", "iOS", "Imagine", "Material", "Universal")
_UNUSED_MAC_MODULES = tuple(
    "QtQuickControls2" + ("IOS" if style == "iOS" else style) for style in _UNUSED_MAC_STYLES
)
_UNUSED_MAC_QML = tuple(f"qml/QtQuick/Controls/{style}/" for style in _UNUSED_MAC_STYLES)


def keep_macos_arm64_file(destination: str) -> bool:
    """Filter PyInstaller destinations, including top-level framework symlinks."""
    # The pinned arm64 wheel links the engine into onnxruntime_pybind11_state.so.
    # Retain new library versions until their linkage has been checked.
    if destination == "onnxruntime/capi/libonnxruntime.1.22.0.dylib":
        return False
    path = destination.removeprefix("PySide6/Qt/")
    return not (path.startswith(_UNUSED_MAC_QML) or
                path.removeprefix("lib/").startswith(_UNUSED_MAC_MODULES))


def build_excludes() -> list[str]:
    return list(_dedupe(list(BASE_EXCLUDES) + list(OPTIONAL_EXCLUDES)))


def build_datas(
    collect_data_files: Callable[[str], list[tuple[str, str]]],
    *,
    warn: Callable[[str], None] | None = None,
) -> list[tuple[str, str]]:
    datas = list(BASE_DATAS)

    for package in OPTIONAL_DATA_PACKAGES:
        try:
            datas.extend(collect_data_files(package))
        except Exception as exc:
            if warn is not None:
                warn(f"Warning: Could not collect data files for {package}: {exc}")

    return datas
