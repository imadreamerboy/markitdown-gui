"""Render converted and edited Markdown without fetching linked resources."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QUrl
from PySide6.QtGui import QGuiApplication, QTextCharFormat, QTextDocument, QTextFormat

from markitdowngui.core.conversion import ConversionAsset
from markitdowngui.core.markdown_assets import rewrite_markdown_for_preview


_INLINE_IMAGE = re.compile(r"data:image/(?:png|jpe?g|gif|webp|bmp);base64,", re.IGNORECASE)
# QTextDocument serialises table and cell background images to this attribute.
_BACKGROUND = re.compile(r'(<(?:body|table|tr|th|td)\b[^>]*?) background="[^"]*"')


class _PreviewDocument(QTextDocument):
    def loadResource(self, resource_type: int, name: QUrl) -> QByteArray:
        # Parsing embedded HTML can itself request a background or stylesheet.
        return QByteArray()


def render_preview(markdown: str, assets: list[ConversionAsset], image_label: str) -> str:
    """Keep only conversion-owned and self-contained images in the QML preview.

    QML parses the returned HTML in a second document with its own image loader.
    Work on Qt's parsed image objects so raw HTML, Markdown and reference-style
    images receive the same treatment, without altering text in code blocks.
    """
    doc = _PreviewDocument()
    font = QGuiApplication.font()
    font.setPixelSize(15)
    doc.setDefaultFont(font)
    preview = rewrite_markdown_for_preview(markdown, assets)
    # Qt drops images with an empty description, including those produced by
    # the DOCX converter. A zero-width character makes Qt retain the image.
    # Remove it again from the output, including any literal code examples.
    alt_marker = "\u200b"
    doc.setMarkdown(preview.replace("![](", f"![{alt_marker}]("))
    allowed = {
        Path(asset.source_path).resolve().as_uri()
        for asset in assets if asset.source_path and Path(asset.source_path).is_file()
    }
    image = doc.find("\ufffc")
    while not image.isNull():
        fmt = image.charFormat()
        if fmt.isImageFormat():
            src = fmt.toImageFormat().name()
            if src not in allowed and not _INLINE_IMAGE.match(src):
                alt = (fmt.property(QTextFormat.Property.ImageAltText) or "").strip(alt_marker)
                caption = f"{image_label} · {alt}" if alt else image_label
                image.insertText(f"[{caption}]", QTextCharFormat())
        image = doc.find("\ufffc", image)
    html = doc.toHtml().replace(f"![{alt_marker}](", "![](").replace(f'alt="{alt_marker}"', 'alt=""')
    return _BACKGROUND.sub(r"\1", html)
