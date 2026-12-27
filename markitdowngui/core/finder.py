"""Finder Quick Action. File selection is passed as arguments, never shell text."""
from __future__ import annotations

from pathlib import Path
import plistlib
import shlex
import uuid


def local_markdown(paths: list[str]) -> str:
    from . import readers
    from .conversion import ConversionOptions, IMAGE_EXTENSIONS, convert_file_with_details

    if not paths or any(not Path(path).is_absolute() or not Path(path).is_file() for path in paths):
        raise ValueError("Select local files in Finder.")
    vision = not readers.setup_error(readers.VISION)
    options = ConversionOptions(
        ocr_enabled=vision, ocr_provider=readers.VISION, scans_only=True, ocr_fallback_enabled=False,
    )
    documents = []
    for path in paths:
        if not vision and Path(path).suffix.lower() in IMAGE_EXTENSIONS:
            raise RuntimeError("Copying text from images requires Apple Vision on macOS 26+.")
        markdown = convert_file_with_details(path, options).markdown
        if not markdown.strip():
            raise ValueError(f"No text in {Path(path).name}. Open the file in MarkItDown to review it.")
        if len(paths) > 1:
            markdown = f"## {Path(path).name}\n\n{markdown}"
        documents.append(markdown)
    return "\n\n".join(documents)


def write_quick_action(folder: Path, executable: str) -> Path:
    """Create a workflow for macOS to install only after user confirmation."""
    name = "Copy as Markdown"
    workflow = folder / f"{name}.workflow"
    contents = workflow / "Contents"
    contents.mkdir(parents=True, exist_ok=True)
    service = {
        "NSMenuItem": {"default": name}, "NSMessage": "runWorkflowAsService",
        "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
        "NSSendFileTypes": ["public.item"],
    }
    info = {"NSServices": [service], "CFBundleIdentifier": "com.imadreamerboy.markitdown-gui.copy"}
    action = {
        "AMAccepts": {"Container": "List", "Optional": True, "Types": ["com.apple.cocoa.string"]},
        "AMProvides": {"Container": "List", "Types": ["com.apple.cocoa.string"]},
        "AMActionVersion": "2.0.3", "AMApplication": ["Automator"],
        "AMParameterProperties": {}, "BundleIdentifier": "com.apple.RunShellScript",
        "CFBundleVersion": "2.0.3", "Class Name": "RunShellScriptAction",
        "ActionName": "Run Shell Script", "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
        "UUID": str(uuid.uuid4()), "InputUUID": str(uuid.uuid4()), "OutputUUID": str(uuid.uuid4()),
        "isViewVisible": True, "isViewCollapsed": False,
        "ActionParameters": {
            "COMMAND_STRING": f'exec {shlex.quote(executable)} --copy-markdown "$@"',
            "inputMethod": 1, "shell": "/bin/sh", "source": "",
        },
    }
    metadata = {
        "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
        "serviceOutputTypeIdentifier": "com.apple.Automator.nothing",
        "serviceApplicationBundleID": "com.apple.finder",
        "serviceApplicationPath": "/System/Library/CoreServices/Finder.app",
        "serviceProcessesInput": 0,
    }
    document = {
        "AMApplicationBuild": "523", "AMApplicationVersion": "2.10",
        "AMDocumentVersion": "2", "actions": [{"action": action}], "connectors": {},
        "workflowMetaData": metadata,
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    (contents / "document.wflow").write_bytes(plistlib.dumps(document))
    return workflow
