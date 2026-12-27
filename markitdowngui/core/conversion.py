from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from html import escape as html_escape
from itertools import islice
import base64
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import requests

from markitdowngui.core import pages as page_reader, readers
from markitdowngui.core.input_sources import is_web_url
from markitdowngui.core.ocr_providers import (
    DEFAULT_GLMOCR_OLLAMA_HOST,
    DEFAULT_GLMOCR_OLLAMA_MODEL,
    DEFAULT_GLMOCR_OLLAMA_PORT,
    DEFAULT_GLMOCR_SDK_SERVER_URL,
    DEFAULT_HTTP_OCR_API_KEY_ENV,
    DEFAULT_HTTP_OCR_TIMEOUT_SECONDS,
    GLMOCR_MODE_MAAS,
    GLMOCR_MODE_OLLAMA,
    GLMOCR_MODE_SDK_SERVER,
    GLMOCR_MODE_SERVER,
    LOCAL_PROVIDERS,
    OCR_FALLBACK_PROVIDERS,
    OCR_PROVIDER_AZURE_TESSERACT,
    OCR_PROVIDER_GLMOCR,
    OCR_PROVIDER_HTTP,
    OCR_PROVIDER_NONE,
    OCR_PROVIDER_LABELS,
    OCR_PROVIDER_TESSERACT,
    normalize_ocr_provider,
)

IMAGE_EXTENSIONS = {
    ".bmp",
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
}
DOCINTEL_IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}
TIFF_EXTENSIONS = {".tif", ".tiff"}
DOCX_EXTENSION = ".docx"
PDF_EXTENSION = ".pdf"
DOCX_IMAGE_EXTENSIONS_BY_CONTENT_TYPE = {
    "image/bmp": ".bmp",
    "image/gif": ".gif",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/svg+xml": ".svg",
    "image/tiff": ".tiff",
    "image/webp": ".webp",
    "image/x-emf": ".emf",
    "image/x-wmf": ".wmf",
}
PDF_RENDER_SCALE = 3.0
LOCAL_OCR_TIMEOUT_SECONDS = 60
DEFUDDLE_REQUEST_TIMEOUT_SECONDS = 30
DEFUDDLE_API_BASE_URL = "https://defuddle.md/"
AZURE_OCR_API_KEY_ENV_VAR = "AZURE_OCR_API_KEY"
CONVERSION_ERROR_PREFIX = "Error converting "
BACKEND_AZURE = "azure"
BACKEND_DEFUDDLE = "defuddle"
BACKEND_GLMOCR = "glmocr"
BACKEND_HTTP_OCR = "http-ocr"
BACKEND_LOCAL = "local"
BACKEND_NATIVE = "native"
BACKEND_DOCX_IMAGES = "docx-images"
BACKEND_PDF_IMAGES = "pdf-images"
BACKEND_PDF_INSPECTOR = "pdf-inspector"
BACKEND_ANYDOC = "anydoc"
ANYDOC_EXTENSIONS = frozenset(
    {
        ".csv",
        ".doc",
        ".docm",
        ".docx",
        ".epub",
        ".ods",
        ".odp",
        ".odt",
        ".pdf",
        ".pot",
        ".ppt",
        ".pptm",
        ".pptx",
        ".pps",
        ".ppsm",
        ".ppsx",
        ".rtf",
        ".xls",
        ".xlsb",
        ".xlsm",
        ".xlsx",
    }
)
PDF_INSPECTOR_MIN_CONFIDENCE = 0.9
TEXT_EXTENSIONS = frozenset(
    {
        ".csv",
        ".htm",
        ".html",
        ".json",
        ".jsonl",
        ".markdown",
        ".md",
        ".text",
        ".txt",
        ".xml",
    }
)
# Documents MarkItDown converts natively without optional extras. Audio and
# Outlook are excluded because their converters depend on optional extras that
# this project does not ship (pydub/speech_recognition and olefile).
NATIVE_DOCUMENT_EXTENSIONS = frozenset(
    {".docx", ".epub", ".ipynb", ".pdf", ".pptx", ".xls", ".xlsx", ".zip"}
)
# Every extension the app can actually convert, used as the folder picker
# allow-list. It includes text (with XML), the full OCR-capable image set, the
# anydoc-supported Office formats, and the native documents above.
FOLDER_INPUT_EXTENSIONS = (
    ANYDOC_EXTENSIONS | TEXT_EXTENSIONS | IMAGE_EXTENSIONS | NATIVE_DOCUMENT_EXTENSIONS
)
process_pdf = None
GLMOCR_OLLAMA_API_PATH = "/api/generate"
GLMOCR_OLLAMA_TIMEOUT_SECONDS = 300
GLMOCR_OLLAMA_MAX_TOKENS = 16384
GLMOCR_OLLAMA_PROMPT = (
    "Recognize the text in the image and output in Markdown format. "
    "Preserve the original layout, including headings, paragraphs, tables, and formulas. "
    "Do not fabricate content that does not exist in the image."
)
GLMOCR_SDK_SERVER_API_KEY = "markitdown-gui-sdk-server"
ZHIPU_API_KEY_ENV_VAR = "ZHIPU_API_KEY"
GLMOCR_API_KEY_ENV_VAR = "GLMOCR_API_KEY"
OCR_CONNECTION_TEST_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class OcrSetupValidation:
    ok: bool
    message: str
    issues: tuple[str, ...] = ()
    checked_providers: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConversionOptions:
    """User-controlled conversion behavior."""

    ocr_enabled: bool = False
    fast_pdf_conversion: bool = False
    anydoc_conversion: bool = False
    preserve_pdf_images: bool = False
    preserve_docx_images: bool = False
    ocr_provider: str = OCR_PROVIDER_AZURE_TESSERACT
    ocr_fallback_enabled: bool = True
    ocr_fallback_provider: str = OCR_PROVIDER_AZURE_TESSERACT
    docintel_endpoint: str = ""
    ocr_languages: str = ""
    tesseract_path: str = ""
    pdf_artifacts_dir: str = ""
    docx_artifacts_dir: str = ""
    glmocr_mode: str = GLMOCR_MODE_MAAS
    glmocr_ollama_host: str = DEFAULT_GLMOCR_OLLAMA_HOST
    glmocr_ollama_port: int = DEFAULT_GLMOCR_OLLAMA_PORT
    glmocr_ollama_model: str = DEFAULT_GLMOCR_OLLAMA_MODEL
    glmocr_sdk_server_url: str = DEFAULT_GLMOCR_SDK_SERVER_URL
    http_ocr_endpoint: str = ""
    http_ocr_model: str = ""
    http_ocr_api_key_env: str = DEFAULT_HTTP_OCR_API_KEY_ENV
    http_ocr_timeout_seconds: int = DEFAULT_HTTP_OCR_TIMEOUT_SECONDS
    scans_only: bool = False
    use_app_tessdata: bool = False

    @property
    def normalized_ocr_provider(self) -> str:
        return normalize_ocr_provider(self.ocr_provider)

    @property
    def normalized_ocr_fallback_provider(self) -> str:
        if self.normalized_ocr_provider in LOCAL_PROVIDERS or not self.ocr_fallback_enabled:
            return OCR_PROVIDER_NONE

        provider = self.ocr_fallback_provider.strip().lower()
        if provider == OCR_PROVIDER_NONE:
            return OCR_PROVIDER_NONE

        normalized = normalize_ocr_provider(provider)
        if normalized in OCR_FALLBACK_PROVIDERS:
            return normalized
        return OCR_PROVIDER_AZURE_TESSERACT

    @property
    def normalized_preserve_pdf_images(self) -> bool:
        return bool(self.preserve_pdf_images)

    @property
    def normalized_fast_pdf_conversion(self) -> bool:
        return bool(self.fast_pdf_conversion)

    @property
    def normalized_anydoc_conversion(self) -> bool:
        return bool(self.anydoc_conversion)

    @property
    def normalized_preserve_docx_images(self) -> bool:
        return bool(self.preserve_docx_images)

    @property
    def normalized_docintel_endpoint(self) -> str:
        return self.docintel_endpoint.strip()

    @property
    def normalized_ocr_languages(self) -> str:
        return self.ocr_languages.strip()

    @property
    def normalized_tesseract_path(self) -> str:
        configured = self.tesseract_path.strip()
        # Finder starts apps with a minimal PATH that excludes Homebrew.
        if not configured and sys.platform == "darwin" and getattr(sys, "frozen", False):
            if not shutil.which("tesseract"):
                return shutil.which("tesseract", path="/opt/homebrew/bin:/usr/local/bin") or ""
        return configured

    @property
    def normalized_pdf_artifacts_dir(self) -> str:
        return self.pdf_artifacts_dir.strip()

    @property
    def normalized_docx_artifacts_dir(self) -> str:
        return self.docx_artifacts_dir.strip()

    @property
    def normalized_glmocr_mode(self) -> str:
        mode = self.glmocr_mode.strip().lower()
        if mode == GLMOCR_MODE_SERVER:
            return GLMOCR_MODE_SDK_SERVER
        if mode in {
            GLMOCR_MODE_MAAS,
            GLMOCR_MODE_OLLAMA,
            GLMOCR_MODE_SDK_SERVER,
        }:
            return mode
        return GLMOCR_MODE_MAAS

    @property
    def normalized_glmocr_ollama_host(self) -> str:
        return self.glmocr_ollama_host.strip() or DEFAULT_GLMOCR_OLLAMA_HOST

    @property
    def normalized_glmocr_ollama_port(self) -> int:
        if 1 <= int(self.glmocr_ollama_port) <= 65535:
            return int(self.glmocr_ollama_port)
        return DEFAULT_GLMOCR_OLLAMA_PORT

    @property
    def normalized_glmocr_ollama_model(self) -> str:
        return self.glmocr_ollama_model.strip() or DEFAULT_GLMOCR_OLLAMA_MODEL

    @property
    def normalized_glmocr_sdk_server_url(self) -> str:
        return self.glmocr_sdk_server_url.strip() or DEFAULT_GLMOCR_SDK_SERVER_URL

    @property
    def normalized_http_ocr_endpoint(self) -> str:
        return self.http_ocr_endpoint.strip()

    @property
    def normalized_http_ocr_model(self) -> str:
        return self.http_ocr_model.strip()

    @property
    def normalized_http_ocr_api_key_env(self) -> str:
        return self.http_ocr_api_key_env.strip() or DEFAULT_HTTP_OCR_API_KEY_ENV

    @property
    def normalized_http_ocr_timeout_seconds(self) -> int:
        return max(1, min(3600, int(self.http_ocr_timeout_seconds)))


@dataclass(frozen=True)
class ConversionAsset:
    filename: str
    source_path: str | None
    preview_markdown_path: str
    page_number: int | None
    kind: str
    ocr_text: str | None = None


@dataclass(frozen=True)
class ConversionOutcome:
    markdown: str
    backend: str = BACKEND_NATIVE
    assets: list[ConversionAsset] = field(default_factory=list)
    pages: tuple[page_reader.Page, ...] = ()
    source_version: tuple[int, int, int] | None = None


class DefuddleRateLimitError(RuntimeError):
    """Defuddle rejected a website conversion because its rate limit was reached."""

    status_code = 429


class MarkItDownSession:
    """Lazily reuse native MarkItDown instances within one serial worker."""

    def __init__(self) -> None:
        self._instances: dict[tuple[bool, str], object] = {}

    def get(
        self,
        options: ConversionOptions,
        *,
        use_docintel: bool = False,
    ) -> object:
        endpoint = options.normalized_docintel_endpoint if use_docintel else ""
        key = (use_docintel, endpoint)
        instance = self._instances.get(key)
        if instance is not None:
            return instance

        # Delay the heavy import until a native conversion is actually requested.
        from markitdown import MarkItDown

        if use_docintel:
            if not endpoint:
                raise RuntimeError("Set an Azure Document Intelligence endpoint first.")
            from markitdown.converters import DocumentIntelligenceConverter

            # MarkItDown normally tries other converters after a provider error.
            # Native PDF text can be just a heading above a scan. Let the app
            # handle Azure failures so the configured OCR path still sees it.
            credential, _ = _build_docintel_credential()
            instance = MarkItDown(enable_builtins=False)
            instance.register_converter(DocumentIntelligenceConverter(
                endpoint=endpoint,
                credential=credential,
                # Keep the PDF/image features requested by MarkItDown 0.1.8.
                features=["formulas", "ocrHighResolution", "styleFont"],
            ))
        else:
            instance = MarkItDown()
        self._instances[key] = instance
        return instance


def format_conversion_error(file_path: str, error: Exception) -> str:
    return f"{CONVERSION_ERROR_PREFIX}{file_path}: {error}"


def _summarize_error(error: Exception) -> str:
    message = str(error).strip()
    return message or type(error).__name__


def validate_ocr_setup(options: ConversionOptions) -> OcrSetupValidation:
    """Validate OCR settings without running an OCR job."""
    if not options.ocr_enabled:
        return OcrSetupValidation(
            ok=False,
            message="OCR is disabled.",
            issues=("Enable OCR before validating provider settings.",),
        )

    providers = [options.normalized_ocr_provider]
    fallback = options.normalized_ocr_fallback_provider
    if fallback != OCR_PROVIDER_NONE and fallback not in providers:
        providers.append(fallback)

    issues: list[str] = []
    for provider in providers:
        issues.extend(_ocr_provider_setup_issues(provider, options))

    if issues:
        return OcrSetupValidation(
            ok=False,
            message=issues[0],
            issues=tuple(issues),
            checked_providers=tuple(providers),
        )

    labels = ", ".join(
        "local Tesseract"
        if provider == OCR_PROVIDER_AZURE_TESSERACT and not options.normalized_docintel_endpoint
        else _ocr_provider_label(provider)
        for provider in providers
    )
    return OcrSetupValidation(
        ok=True,
        message=f"OCR settings look ready for {labels}.",
        checked_providers=tuple(providers),
    )


def _ocr_provider_setup_issues(
    provider: str,
    options: ConversionOptions,
) -> list[str]:
    if provider == OCR_PROVIDER_TESSERACT:
        if not shutil.which(options.normalized_tesseract_path or "tesseract"):
            return ["Tesseract was not found. Set the executable path in Settings."]
        if options.use_app_tessdata and not readers.has_packs(options.normalized_ocr_languages):
            return ["Install the English and German language packs in Settings or use system languages."]
        return []
    if provider in readers.LOCAL_READERS:
        problem = readers.setup_error(provider)
        return [problem] if problem else []
    if provider == OCR_PROVIDER_AZURE_TESSERACT:
        return _azure_tesseract_setup_issues(options)
    if provider == OCR_PROVIDER_GLMOCR:
        return _glmocr_setup_issues(options)
    if provider == OCR_PROVIDER_HTTP:
        return _http_ocr_setup_issues(options)
    return [f"Unknown OCR provider: {provider}."]


def _azure_tesseract_setup_issues(options: ConversionOptions) -> list[str]:
    path = options.normalized_tesseract_path
    endpoint = options.normalized_docintel_endpoint
    if endpoint and not is_web_url(endpoint):
        return ["Enter a valid HTTP or HTTPS URL for Azure Document Intelligence."]
    if path and not shutil.which(path):
        return [f"Tesseract executable was not found or is not executable: {path}"]
    if not endpoint and not path and not shutil.which("tesseract"):
        return ["Azure + Tesseract needs an Azure endpoint or a usable Tesseract executable."]
    return []


def _glmocr_setup_issues(options: ConversionOptions) -> list[str]:
    mode = options.normalized_glmocr_mode
    if mode == GLMOCR_MODE_MAAS and not _glmocr_api_key_available():
        return ["GLM-OCR Official API requires ZHIPU_API_KEY or GLMOCR_API_KEY."]
    if mode == GLMOCR_MODE_OLLAMA and not is_web_url(_build_glmocr_ollama_url(options)):
        return ["Enter a valid Ollama host or HTTP or HTTPS URL."]
    if mode == GLMOCR_MODE_SDK_SERVER and not is_web_url(options.normalized_glmocr_sdk_server_url):
        return ["Enter a valid HTTP or HTTPS URL for the GLM-OCR SDK server."]
    return []


def _http_ocr_setup_issues(options: ConversionOptions) -> list[str]:
    if not options.normalized_http_ocr_endpoint:
        return ["HTTP OCR requires an endpoint URL."]
    if not is_web_url(options.normalized_http_ocr_endpoint):
        return ["Enter a valid HTTP or HTTPS URL for HTTP OCR."]
    return []


def _ocr_provider_label(provider: str) -> str:
    return OCR_PROVIDER_LABELS.get(provider, provider)


def _raise_provider_failure(
    file_label: str,
    *,
    provider: str,
    provider_error: Exception,
    fallback_provider: str = OCR_PROVIDER_NONE,
    fallback_error: Exception | None = None,
) -> str:
    provider_label = _ocr_provider_label(provider)
    if fallback_error is not None:
        fallback_label = _ocr_provider_label(fallback_provider)
        raise RuntimeError(
            f"{provider_label} failed for the {file_label} ({_summarize_error(provider_error)}), "
            f"and {fallback_label} fallback also failed ({_summarize_error(fallback_error)})."
        ) from provider_error

    raise RuntimeError(
        f"{provider_label} failed for the {file_label}: {_summarize_error(provider_error)}"
    ) from provider_error


def _raise_ocr_failure(
    file_label: str,
    *,
    native_error: Exception | None = None,
    docintel_attempted: bool = False,
    docintel_error: Exception | None = None,
    local_error: Exception | None = None,
) -> str:
    if docintel_error is not None and local_error is not None:
        raise RuntimeError(
            f"Azure OCR failed for the {file_label} ({_summarize_error(docintel_error)}), "
            f"and local OCR fallback also failed ({_summarize_error(local_error)})."
        ) from docintel_error

    if docintel_error is not None:
        raise RuntimeError(
            f"Azure OCR failed for the {file_label}: {_summarize_error(docintel_error)}"
        ) from docintel_error

    if docintel_attempted and local_error is not None:
        raise RuntimeError(
            f"Azure OCR did not extract text from the {file_label}, and local OCR fallback also failed "
            f"({_summarize_error(local_error)})."
        ) from local_error

    if native_error is not None and local_error is not None:
        raise RuntimeError(
            f"Native extraction failed for the {file_label} ({_summarize_error(native_error)}), "
            f"and local OCR fallback also failed ({_summarize_error(local_error)})."
        ) from native_error

    if native_error is not None:
        raise RuntimeError(
            f"Native extraction failed for the {file_label}: {_summarize_error(native_error)}"
        ) from native_error

    if local_error is not None:
        raise RuntimeError(
            f"Local OCR failed for the {file_label}: {_summarize_error(local_error)}"
        ) from local_error

    raise RuntimeError(f"OCR did not extract any text from the {file_label}.")


def _raise_glmocr_failure(
    file_label: str,
    *,
    glm_error: Exception,
    fallback_error: Exception | None = None,
) -> str:
    if fallback_error is not None:
        raise RuntimeError(
            f"GLM-OCR failed for the {file_label} ({_summarize_error(glm_error)}), "
            f"and fallback OCR also failed ({_summarize_error(fallback_error)})."
        ) from glm_error

    raise RuntimeError(
        f"GLM-OCR failed for the {file_label}: {_summarize_error(glm_error)}"
    ) from glm_error


def _glmocr_api_key_available() -> bool:
    return bool(
        os.getenv(ZHIPU_API_KEY_ENV_VAR, "").strip()
        or os.getenv(GLMOCR_API_KEY_ENV_VAR, "").strip()
    )


def _build_docintel_credential() -> tuple[object, str]:
    api_key = os.getenv(AZURE_OCR_API_KEY_ENV_VAR, "").strip()
    if api_key:
        from azure.core.credentials import AzureKeyCredential

        return AzureKeyCredential(api_key), "api_key"

    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential(), "azure_identity"


def test_azure_ocr_connection(options: ConversionOptions) -> str:
    endpoint = options.normalized_docintel_endpoint
    if not endpoint:
        raise RuntimeError("Set an Azure Document Intelligence endpoint first.")

    api_key = os.getenv(AZURE_OCR_API_KEY_ENV_VAR, "").strip()
    if not api_key:
        raise RuntimeError(
            "Set AZURE_OCR_API_KEY before using Test Azure OCR. This check validates API-key authentication only."
        )

    try:
        from azure.core.credentials import AzureKeyCredential
        from azure.ai.documentintelligence import DocumentIntelligenceAdministrationClient
    except ImportError as exc:
        raise RuntimeError(
            "Azure OCR testing requires azure-ai-documentintelligence to be installed."
        ) from exc

    client = DocumentIntelligenceAdministrationClient(
        endpoint=endpoint,
        credential=AzureKeyCredential(api_key),
    )
    try:
        list(islice(client.list_models(), 1))
    finally:
        if hasattr(client, "close"):
            client.close()

    return "api_key"


def test_ocr_provider_connection(options: ConversionOptions) -> str:
    """Run a lightweight provider-specific connectivity check."""
    if not options.ocr_enabled:
        raise RuntimeError("Enable OCR before testing provider connectivity.")

    provider = options.normalized_ocr_provider
    if provider == OCR_PROVIDER_TESSERACT:
        return _test_tesseract(options)
    if provider in readers.LOCAL_READERS:
        return readers.check_reader(provider)
    if provider == OCR_PROVIDER_AZURE_TESSERACT:
        if not options.normalized_docintel_endpoint:
            return _test_tesseract(options)
        auth_method = test_azure_ocr_connection(options)
        return f"Azure OCR connection succeeded with {auth_method} auth."
    if provider == OCR_PROVIDER_HTTP:
        return test_http_ocr_connection(options)
    if provider == OCR_PROVIDER_GLMOCR:
        mode = options.normalized_glmocr_mode
        if mode == GLMOCR_MODE_OLLAMA:
            return test_glmocr_ollama_connection(options)
        if mode == GLMOCR_MODE_SDK_SERVER:
            return _test_http_endpoint_reachable(
                options.normalized_glmocr_sdk_server_url,
                label="GLM-OCR SDK server",
            )
        if not _glmocr_api_key_available():
            raise RuntimeError(
                "Set ZHIPU_API_KEY or GLMOCR_API_KEY before testing GLM-OCR Official API."
            )
        return "GLM-OCR Official API key is configured."
    raise RuntimeError(f"Unsupported OCR provider: {provider}")


def read_tesseract_page(path: Path, options: ConversionOptions) -> str:
    """Read the rendered page directly so review can stop the child process."""
    executable = shutil.which(options.normalized_tesseract_path or "tesseract")
    if not executable:
        raise RuntimeError("Tesseract was not found. Set the executable path in Settings.")
    command = [executable, str(path.resolve()), "stdout"]
    if options.use_app_tessdata:
        command.extend(["--tessdata-dir", str(readers.pack_dir())])
    if options.normalized_ocr_languages:
        command.extend(["-l", options.normalized_ocr_languages])
    return readers._run(command, timeout=LOCAL_OCR_TIMEOUT_SECONDS).strip()


def _test_tesseract(options: ConversionOptions) -> str:
    """Check the selected binary on the connection worker without opening a file."""
    executable = shutil.which(options.normalized_tesseract_path or "tesseract")
    if not executable:
        raise RuntimeError("Tesseract was not found. Set the executable path in Settings.")
    try:
        # Keep this probe independent of pytesseract's process-wide command and
        # cached language list. A conversion can be running at the same time.
        command = [executable, "--list-langs"]
        if options.use_app_tessdata:
            command.extend(["--tessdata-dir", str(readers.pack_dir())])
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=OCR_CONNECTION_TEST_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Tesseract language check timed out.") from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError("Could not list Tesseract languages. Check the executable and tessdata folder.") from exc

    available = {line.strip() for line in result.stdout.splitlines()}
    languages = options.normalized_ocr_languages or "eng"
    codes = languages.split("+")
    excluded = {code[1:] for code in codes if code.startswith("~")}
    requested = [code for code in codes if code and not code.startswith("~") and code not in excluded]
    if not requested:
        raise RuntimeError("Enter at least one Tesseract language code, such as eng.")
    missing = [lang for lang in requested if lang not in available]
    if missing:
        raise RuntimeError(
            f"Missing Tesseract language data: {', '.join(missing)}. "
            "Install the missing packs or change the language codes."
        )
    return f"Tesseract found the requested language data ({languages})."


def test_http_ocr_connection(options: ConversionOptions) -> str:
    endpoint = options.normalized_http_ocr_endpoint
    if not endpoint:
        raise RuntimeError("Set an HTTP OCR endpoint before testing connectivity.")
    return _test_http_endpoint_reachable(
        endpoint,
        label="HTTP OCR endpoint",
        timeout=min(
            OCR_CONNECTION_TEST_TIMEOUT_SECONDS,
            options.normalized_http_ocr_timeout_seconds,
        ),
    )


def test_glmocr_ollama_connection(options: ConversionOptions) -> str:
    tags_url = _build_glmocr_ollama_tags_url(options)
    try:
        response = requests.get(tags_url, timeout=OCR_CONNECTION_TEST_TIMEOUT_SECONDS)
    except requests.Timeout as exc:
        raise RuntimeError("GLM-OCR Ollama test timed out.") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"GLM-OCR Ollama test could not reach {tags_url}: {exc}") from exc

    if not response.ok:
        message = response.text.strip()
        raise RuntimeError(
            message or f"GLM-OCR Ollama test failed with status {response.status_code}."
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("GLM-OCR Ollama returned an invalid /api/tags response.") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise RuntimeError("GLM-OCR Ollama returned an invalid /api/tags response.")
    model = options.normalized_glmocr_ollama_model
    names = {
        str(item.get("name") or item.get("model") or "").strip()
        for item in payload["models"] if isinstance(item, dict)
    }
    # Ollama interprets an omitted tag as :latest. Keep the generation request
    # unchanged and never match an explicitly requested tag to a different one.
    tagged = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
    if model not in names and tagged not in names:
        raise RuntimeError(f"Ollama is reachable, but model `{model}` is not installed.")
    return f"GLM-OCR Ollama is reachable and `{model}` is installed."


def _test_http_endpoint_reachable(
    endpoint: str,
    *,
    label: str,
    timeout: int = OCR_CONNECTION_TEST_TIMEOUT_SECONDS,
) -> str:
    if not endpoint:
        raise RuntimeError(f"Set a {label} URL before testing connectivity.")
    try:
        response = requests.options(endpoint, timeout=timeout)
    except requests.Timeout as exc:
        raise RuntimeError(f"{label} test timed out.") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"{label} test could not reach {endpoint}: {exc}") from exc

    if response.status_code == 404:
        raise RuntimeError(f"{label} responded with 404. Check the configured URL.")
    if response.status_code in {401, 403}:
        raise RuntimeError(
            f"{label} rejected the unauthenticated check (HTTP {response.status_code}). "
            "The check sends no API key or document."
        )
    # Some OCR handlers accept only POST and reject the OPTIONS probe.
    if response.status_code >= 400 and response.status_code != 405:
        raise RuntimeError(f"{label} responded with status {response.status_code}.")
    return f"{label} is reachable."


def convert_file_with_details(
    file_path: str,
    options: ConversionOptions | None = None,
    *,
    markitdown_session: MarkItDownSession | None = None,
    page_progress: Callable[[int, int], None] | None = None,
) -> ConversionOutcome:
    """Convert a single file to Markdown text and report which backend produced it."""
    effective_options = options or ConversionOptions()

    if is_web_url(file_path):
        return ConversionOutcome(
            markdown=_convert_url_with_defuddle(file_path),
            backend=BACKEND_DEFUDDLE,
        )

    extension = Path(file_path).suffix.lower()

    provider = effective_options.normalized_ocr_provider
    if (effective_options.ocr_enabled and provider in LOCAL_PROVIDERS
            and extension in (IMAGE_EXTENSIONS | {PDF_EXTENSION})):
        if extension == PDF_EXTENSION and effective_options.normalized_preserve_pdf_images:
            if effective_options.scans_only and provider == readers.VISION:
                # The automatic reader still applies to images in this same queue.
                return _convert_pdf_with_preserved_images(file_path, replace(effective_options, ocr_enabled=False))
            raise ValueError("Turn off Preserve PDF images to use page-based OCR.")
        path = Path(file_path)
        version = page_reader.source_version(path)

        def native_page(page_path: Path) -> str:
            return _convert_with_markitdown_for_session(
                str(page_path), effective_options, markitdown_session=markitdown_session,
            )

        tesseract = provider == OCR_PROVIDER_TESSERACT
        backend = BACKEND_LOCAL if tesseract else provider
        parts = page_reader.convert_pages(
            path, backend, scans_only=effective_options.scans_only or tesseract,
            native_page=native_page, progress=page_progress,
            read_single=(lambda image: read_tesseract_page(image, effective_options)) if tesseract else None,
        )
        if all(p.reader == BACKEND_NATIVE for p in parts):
            # Leave digital PDFs and their formatting with MarkItDown. It can
            # produce unpaginated Markdown, so only keep known boundaries.
            accelerated = _try_digital_conversion(file_path, effective_options, parts, version)
            if accelerated is not None:
                return accelerated
            backend = BACKEND_NATIVE
            markdown = native_page(path)
            if len(parts) == 1:
                parts = (page_reader.Page(markdown, BACKEND_NATIVE),)
            elif markdown != page_reader.assemble(parts):
                parts = ()
        else:
            markdown = page_reader.assemble(parts)
        if not markdown.strip():
            raise ValueError("No text recognised. Check the source or choose another reader and retry.")
        if page_reader.source_version(path) != version:
            raise RuntimeError("The source changed during conversion. Open it again.")
        return ConversionOutcome(markdown, backend=backend, pages=parts, source_version=version)

    if extension == PDF_EXTENSION and effective_options.normalized_preserve_pdf_images:
        return _convert_pdf_with_preserved_images(file_path, effective_options)

    if extension == PDF_EXTENSION and effective_options.ocr_enabled:
        return _convert_pdf_with_ocr(file_path, effective_options)

    accelerated = _try_digital_conversion(file_path, effective_options)
    if accelerated is not None:
        return accelerated

    if extension == DOCX_EXTENSION and effective_options.normalized_preserve_docx_images:
        return _convert_docx_with_preserved_images(file_path, effective_options)

    if extension in IMAGE_EXTENSIONS:
        if effective_options.ocr_enabled:
            return _convert_image_with_ocr(file_path, effective_options, extension)
        if Path(file_path).is_file():
            raise ValueError("Choose a text reader to extract text from images, then retry.")

    return ConversionOutcome(
        markdown=_convert_with_markitdown_for_session(
            file_path,
            effective_options,
            markitdown_session=markitdown_session,
        ),
        backend=BACKEND_NATIVE,
    )


def _try_digital_conversion(
    file_path: str,
    options: ConversionOptions,
    embedded: tuple[page_reader.Page, ...] | None = None,
    version: tuple[int, int, int] | None = None,
) -> ConversionOutcome | None:
    """Apply digital converters after routing scans, even in a mixed queue."""
    path = Path(file_path)
    pdf = path.suffix.lower() == PDF_EXTENSION
    if pdf and version is None and path.is_file():
        version = page_reader.source_version(path)
    outcome = _try_convert_with_anydoc(file_path) if _should_try_anydoc(file_path, options) else None
    if not pdf:
        return outcome
    if version is not None and embedded is None:
        embedded = page_reader.embedded_pdf_pages(path)
    if outcome is None and options.normalized_fast_pdf_conversion:
        outcome = _try_convert_pdf_with_pdf_inspector(file_path, embedded)
    if version is not None and page_reader.source_version(path) != version:
        raise RuntimeError("The source changed during conversion. Open it again.")
    if outcome is not None and outcome.pages:
        return replace(outcome, source_version=version)
    return outcome


def _try_convert_pdf_with_pdf_inspector(
    file_path: str, embedded: tuple[page_reader.Page, ...] | None,
) -> ConversionOutcome | None:
    """Return a trusted fast PDF result, or None so the established path can continue.

    pdf-inspector is deliberately an opt-in accelerator. It only takes ownership
    of digital PDFs when its classification and output indicate a safe result;
    scanned, mixed, uncertain, and encoding-problem PDFs retain the existing
    MarkItDown and OCR behaviour.
    """
    global process_pdf

    if process_pdf is None:
        try:
            from pdf_inspector import process_pdf as _process_pdf
        except ImportError as exc:
            logging.warning(
                "Fast PDF conversion fell back: pdf-inspector is unavailable (%s)",
                type(exc).__name__,
            )
            return None
        process_pdf = _process_pdf

    try:
        result = process_pdf(file_path)
    except Exception as exc:
        logging.warning(
            "Fast PDF conversion fell back: pdf-inspector raised %s",
            type(exc).__name__,
        )
        return None

    pdf_type = str(getattr(result, "pdf_type", "")).strip().lower()
    if pdf_type != "text_based":
        logging.warning(
            "Fast PDF conversion fell back: pdf-inspector classified it as %s",
            pdf_type or "unknown",
        )
        return None
    if bool(getattr(result, "has_encoding_issues", True)):
        logging.warning("Fast PDF conversion fell back: pdf-inspector found encoding issues")
        return None

    try:
        confidence = float(getattr(result, "confidence", 0.0))
    except (TypeError, ValueError):
        logging.warning(
            "Fast PDF conversion fell back: pdf-inspector returned invalid confidence",
        )
        return None
    if confidence < PDF_INSPECTOR_MIN_CONFIDENCE:
        logging.warning(
            "Fast PDF conversion fell back: confidence %.2f is below %.2f",
            confidence,
            PDF_INSPECTOR_MIN_CONFIDENCE,
        )
        return None

    markdown = getattr(result, "markdown", None)
    if not isinstance(markdown, str) or not markdown.strip():
        logging.warning("Fast PDF conversion fell back: pdf-inspector returned no Markdown")
        return None

    parts = ()
    if embedded:
        parts = page_reader.fast_pdf_pages(Path(file_path), embedded)
        markdown = page_reader.assemble(parts)
        if not markdown.strip():
            raise ValueError("Fast PDF found no text. Turn off Fast PDF and retry.")

    return ConversionOutcome(markdown=markdown, backend=BACKEND_PDF_INSPECTOR, pages=parts)


def _should_try_anydoc(file_path: str, options: ConversionOptions) -> bool:
    if not options.normalized_anydoc_conversion:
        return False

    extension = Path(file_path).suffix.lower()
    if extension not in ANYDOC_EXTENSIONS:
        return False
    if extension == PDF_EXTENSION and options.normalized_preserve_pdf_images:
        return False
    if extension == DOCX_EXTENSION and options.normalized_preserve_docx_images:
        return False
    return True


def _try_convert_with_anydoc(file_path: str) -> ConversionOutcome | None:
    """Return an anydoc result, or None so the established path can continue."""
    try:
        import anydoc
    except ImportError as exc:
        logging.warning(
            "Anydoc conversion fell back: anydoc is unavailable (%s)",
            type(exc).__name__,
        )
        return None

    try:
        markdown = anydoc.to_markdown(file_path)
    except anydoc.NeedsOcrError as exc:
        # Native extraction cannot recover the image-only pages either.
        # Keep this explicit rather than accepting an incomplete document.
        raise RuntimeError(f"Enable OCR to convert all PDF pages ({exc}).") from exc
    except Exception as exc:
        logging.warning(
            "Anydoc conversion fell back after an error (%s)",
            type(exc).__name__,
        )
        return None

    if not isinstance(markdown, str) or not markdown.strip():
        logging.warning("Anydoc conversion fell back: no Markdown returned")
        return None

    return ConversionOutcome(markdown=markdown, backend=BACKEND_ANYDOC)


def convert_file(file_path: str, options: ConversionOptions | None = None) -> str:
    """Convert a single file to Markdown text."""
    return convert_file_with_details(file_path, options).markdown


def _convert_image_with_ocr(
    file_path: str,
    options: ConversionOptions,
    extension: str,
) -> ConversionOutcome:
    provider = options.normalized_ocr_provider
    try:
        return _convert_image_with_ocr_provider(
            file_path,
            options,
            extension,
            provider,
        )
    except Exception as exc:
        fallback_provider = options.normalized_ocr_fallback_provider
        if fallback_provider in {OCR_PROVIDER_NONE, provider}:
            if provider == OCR_PROVIDER_AZURE_TESSERACT:
                raise
            return _raise_provider_failure(
                "image",
                provider=provider,
                provider_error=exc,
            )

        try:
            return _convert_image_with_ocr_provider(
                file_path,
                options,
                extension,
                fallback_provider,
            )
        except Exception as fallback_error:
            return _raise_provider_failure(
                "image",
                provider=provider,
                provider_error=exc,
                fallback_provider=fallback_provider,
                fallback_error=fallback_error,
            )


def _convert_image_with_ocr_provider(
    file_path: str,
    options: ConversionOptions,
    extension: str,
    provider: str,
) -> ConversionOutcome:
    if provider == OCR_PROVIDER_GLMOCR:
        return _convert_image_with_glmocr(file_path, options, extension)
    if provider == OCR_PROVIDER_AZURE_TESSERACT:
        return _convert_image_with_azure_tesseract_ocr(file_path, options, extension)
    if provider == OCR_PROVIDER_HTTP:
        return _convert_image_with_http_ocr(file_path, options)
    raise RuntimeError(f"Unsupported OCR provider: {provider}")


def _convert_image_with_glmocr(
    file_path: str,
    options: ConversionOptions,
    extension: str,
) -> ConversionOutcome:
    markdown = _convert_with_glmocr(file_path, options)
    if markdown.strip():
        return ConversionOutcome(markdown=markdown, backend=BACKEND_GLMOCR)
    raise RuntimeError("GLM-OCR did not extract any text from the image.")


def _convert_image_with_azure_tesseract_ocr(
    file_path: str,
    options: ConversionOptions,
    extension: str,
) -> ConversionOutcome:
    docintel_error: Exception | None = None
    docintel_attempted = False

    if (
        options.normalized_docintel_endpoint
        and extension in DOCINTEL_IMAGE_EXTENSIONS
    ):
        docintel_attempted = True
        try:
            markdown = _convert_with_markitdown(
                file_path,
                options,
                use_docintel=True,
            )
            if markdown.strip():
                return ConversionOutcome(markdown=markdown, backend=BACKEND_AZURE)
        except Exception as exc:
            docintel_error = exc

    local_error: Exception | None = None
    try:
        markdown = _convert_image_with_local_ocr(file_path, options)
        if markdown.strip():
            return ConversionOutcome(markdown=markdown, backend=BACKEND_LOCAL)
    except Exception as exc:
        local_error = exc

    return _raise_ocr_failure(
        "image",
        docintel_attempted=docintel_attempted,
        docintel_error=docintel_error,
        local_error=local_error,
    )


def _convert_pdf_with_ocr(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    provider = options.normalized_ocr_provider
    try:
        return _convert_pdf_with_ocr_provider(
            file_path,
            options,
            provider,
        )
    except Exception as exc:
        from markitdown import ResourceLimitExceeded

        if isinstance(exc, ResourceLimitExceeded):
            raise
        fallback_provider = options.normalized_ocr_fallback_provider
        if fallback_provider in {OCR_PROVIDER_NONE, provider}:
            if provider == OCR_PROVIDER_AZURE_TESSERACT:
                raise
            return _raise_provider_failure(
                "PDF",
                provider=provider,
                provider_error=exc,
            )

        try:
            return _convert_pdf_with_ocr_provider(file_path, options, fallback_provider)
        except Exception as fallback_error:
            return _raise_provider_failure(
                "PDF",
                provider=provider,
                provider_error=exc,
                fallback_provider=fallback_provider,
                fallback_error=fallback_error,
            )


def _convert_pdf_with_ocr_provider(
    file_path: str,
    options: ConversionOptions,
    provider: str,
) -> ConversionOutcome:
    if provider == OCR_PROVIDER_GLMOCR:
        return _convert_pdf_with_glmocr(file_path, options)
    if provider == OCR_PROVIDER_AZURE_TESSERACT:
        return _convert_pdf_with_azure_tesseract_ocr(file_path, options)
    if provider == OCR_PROVIDER_HTTP:
        return _convert_pdf_with_http_ocr(file_path, options)
    raise RuntimeError(f"Unsupported OCR provider: {provider}")


def _convert_pdf_with_preserved_images(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    artifacts_dir = options.normalized_pdf_artifacts_dir
    if not artifacts_dir:
        raise RuntimeError(
            "Preserve PDF images requires a writable temporary asset directory."
        )

    try:
        from markitdown_pdf_images import convert_pdf
    except ImportError as exc:
        raise RuntimeError(
            "Preserve PDF images requires the `markitdown-pdf-images` package to be installed."
        ) from exc

    plugin_ocr_enabled = (
        options.ocr_enabled
        and not options.use_app_tessdata  # The image plugin accepts only system language data.
        and options.normalized_ocr_provider == OCR_PROVIDER_AZURE_TESSERACT
    )
    result = convert_pdf(
        file_path,
        preserve_images=True,
        image_mode="external",
        artifacts_dir=artifacts_dir,
        path_mode="absolute",
        ocr_enabled=plugin_ocr_enabled,
        tesseract_path=options.normalized_tesseract_path or None,
        ocr_languages=options.normalized_ocr_languages,
    )
    markdown = result.markdown

    if options.ocr_enabled and not plugin_ocr_enabled:
        ocr_outcome = _convert_pdf_with_ocr(file_path, options)
        markdown = _merge_preserved_pdf_markdown_with_provider_ocr(
            markdown,
            ocr_outcome.markdown,
        )

    return ConversionOutcome(
        markdown=markdown,
        backend=BACKEND_PDF_IMAGES,
        assets=_map_pdf_assets(getattr(result, "assets", [])),
    )


def _merge_preserved_pdf_markdown_with_provider_ocr(
    preserved_markdown: str,
    ocr_markdown: str,
) -> str:
    preserved = preserved_markdown.strip()
    ocr_text = ocr_markdown.strip()
    if not ocr_text:
        return preserved
    if not preserved:
        return ocr_text
    if ocr_text in preserved:
        return preserved
    return f"{preserved}\n\n{ocr_text}"


def _convert_docx_with_preserved_images(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    artifacts_dir = options.normalized_docx_artifacts_dir
    if not artifacts_dir:
        raise RuntimeError(
            "Preserve DOCX images requires a writable temporary asset directory."
        )

    try:
        from markitdown import StreamInfo
        from markitdown.converters import DocxConverter, HtmlConverter
    except ImportError as exc:
        raise RuntimeError(
            "Preserve DOCX images requires MarkItDown's DOCX dependencies to be installed."
        ) from exc

    artifact_root = Path(artifacts_dir)
    artifact_root.mkdir(parents=True, exist_ok=True)
    document_asset_dir = Path(
        tempfile.mkdtemp(prefix="docx-images-", dir=artifact_root)
    ).resolve()
    assets: list[ConversionAsset] = []
    image_count = 0

    def image_to_html(image_stream, stream_info) -> str | None:
        nonlocal image_count
        image_count += 1

        image_bytes = image_stream.read()
        if not image_bytes:
            return None

        extension = _docx_image_extension(stream_info.mimetype or "")
        filename = f"image-{image_count:03d}{extension}"
        image_path = (document_asset_dir / filename).resolve()
        image_path.write_bytes(image_bytes)

        markdown_path = image_path.as_posix()
        assets.append(
            ConversionAsset(
                filename=filename,
                source_path=str(image_path),
                preview_markdown_path=markdown_path,
                page_number=None,
                kind="docx-image",
            )
        )
        return f'<img src="{html_escape(markdown_path, quote=True)}">'

    class ImageTableHtmlConverter(HtmlConverter):
        def convert_string(self, html_content: str, **kwargs):
            return super().convert_string(
                _extract_images_from_single_cell_tables(html_content),
                **kwargs,
            )

    class AssetDocxConverter(DocxConverter):
        def __init__(self):
            super().__init__()
            self._html_converter = ImageTableHtmlConverter()

        def _image_to_html(self, image_stream, stream_info, **_kwargs):
            return image_to_html(image_stream, stream_info)

    with Path(file_path).open("rb") as file_stream:
        result = AssetDocxConverter().convert(
            file_stream,
            StreamInfo(
                mimetype=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                extension=DOCX_EXTENSION,
                filename=Path(file_path).name,
                local_path=str(Path(file_path).resolve()),
            ),
        )

    return ConversionOutcome(
        markdown=result.markdown,
        backend=BACKEND_DOCX_IMAGES,
        assets=assets,
    )


def _docx_image_extension(content_type: str) -> str:
    normalized = content_type.split(";", 1)[0].strip().lower()
    return DOCX_IMAGE_EXTENSIONS_BY_CONTENT_TYPE.get(normalized, ".bin")


def _extract_images_from_single_cell_tables(html_content: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_content, "html.parser")
    changed = False

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) != 1:
            continue

        cells = rows[0].find_all(["td", "th"])
        if len(cells) != 1:
            continue

        cell = cells[0]
        images = cell.find_all("img")
        if not images or cell.get_text(strip=True):
            continue

        paragraph = soup.new_tag("p")
        for image in images:
            paragraph.append(image.extract())
        table.replace_with(paragraph)
        changed = True

    return str(soup) if changed else html_content


def _convert_pdf_with_glmocr(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    markdown = _convert_with_glmocr(file_path, options)
    if markdown.strip():
        return ConversionOutcome(markdown=markdown, backend=BACKEND_GLMOCR)
    raise RuntimeError("GLM-OCR did not extract any text from the PDF.")


class _PdfOcrProbeEngine:
    """Count PDF elements that require OCR without calling a provider."""

    def __init__(self) -> None:
        self.calls = 0

    def ocr_image(self, _image) -> str:
        self.calls += 1
        return ""


class _ConfiguredPdfOcrEngine:
    """Adapt the app's configured Tesseract runner to the PDF pipeline."""

    def __init__(self, options: ConversionOptions) -> None:
        self.options = options
        self.calls = 0

    def ocr_image(self, image) -> str:
        self.calls += 1
        return _run_tesseract_ocr(image, self.options)


def _convert_pdf_with_image_aware_pipeline(
    file_path: str,
    *,
    ocr_engine,
) -> str:
    """Preserve page order while OCRing only detected visual/page content."""
    try:
        from markitdown_pdf_images import convert_pdf
    except ImportError as exc:
        raise RuntimeError(
            "Mixed PDF OCR requires the `markitdown-pdf-images` package to be installed."
        ) from exc

    result = convert_pdf(
        file_path,
        preserve_images=False,
        ocr_enabled=True,
        ocr_engine=ocr_engine,
    )
    return str(getattr(result, "markdown", "") or "")


def _count_pdf_ocr_candidates(file_path: str) -> int:
    probe = _PdfOcrProbeEngine()
    _convert_pdf_with_image_aware_pipeline(file_path, ocr_engine=probe)
    return probe.calls


def _convert_pdf_with_selective_local_ocr(
    file_path: str,
    options: ConversionOptions,
) -> tuple[str, int]:
    engine = _ConfiguredPdfOcrEngine(options)
    markdown = _convert_pdf_with_image_aware_pipeline(
        file_path,
        ocr_engine=engine,
    )
    return markdown, engine.calls


def _convert_pdf_with_azure_tesseract_ocr(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    from markitdown import ResourceLimitExceeded

    native_error: Exception | None = None
    native_markdown = ""
    try:
        native_markdown = _convert_with_markitdown(file_path, options)
    except ResourceLimitExceeded:
        # A document budget is a hard stop, not a reason to send it to Azure.
        raise
    except Exception as exc:
        native_error = exc

    if options.normalized_docintel_endpoint:
        candidate_error: Exception | None = None
        try:
            ocr_candidates = _count_pdf_ocr_candidates(file_path)
        except Exception as exc:
            candidate_error = exc
        else:
            if ocr_candidates == 0 and native_error is None:
                return ConversionOutcome(
                    markdown=native_markdown,
                    backend=BACKEND_NATIVE,
                )

        docintel_error: Exception | None = None
        try:
            markdown = _convert_with_markitdown(
                file_path,
                options,
                use_docintel=True,
            )
            if markdown.strip():
                return ConversionOutcome(markdown=markdown, backend=BACKEND_AZURE)
        except ResourceLimitExceeded:
            raise
        except Exception as exc:
            docintel_error = exc

        local_error: Exception | None = None
        if candidate_error is not None:
            local_error = RuntimeError(
                "Selective PDF inspection failed: "
                f"{_summarize_error(candidate_error)}"
            )
        else:
            try:
                markdown, local_ocr_calls = _convert_pdf_with_selective_local_ocr(
                    file_path,
                    options,
                )
                if local_ocr_calls > 0:
                    # Empty OCR is valid for a genuinely blank page. Actual
                    # engine failures propagate through the pipeline.
                    return ConversionOutcome(
                        markdown=markdown,
                        backend=BACKEND_LOCAL,
                    )
                if native_error is None:
                    return ConversionOutcome(
                        markdown=native_markdown,
                        backend=BACKEND_NATIVE,
                    )
                if markdown.strip():
                    return ConversionOutcome(
                        markdown=markdown,
                        backend=BACKEND_LOCAL,
                    )
            except Exception as exc:
                local_error = exc

        return _raise_ocr_failure(
            "PDF",
            native_error=native_error,
            docintel_attempted=True,
            docintel_error=docintel_error,
            local_error=local_error,
        )

    engine = _ConfiguredPdfOcrEngine(options)
    try:
        markdown = _convert_pdf_with_image_aware_pipeline(
            file_path,
            ocr_engine=engine,
        )
    except Exception as pipeline_error:
        return _raise_ocr_failure(
            "PDF",
            native_error=native_error,
            local_error=pipeline_error,
        )

    if engine.calls > 0:
        # Blank-page OCR may legitimately be empty.
        return ConversionOutcome(markdown=markdown, backend=BACKEND_LOCAL)
    if native_error is None:
        return ConversionOutcome(markdown=native_markdown, backend=BACKEND_NATIVE)
    if markdown.strip():
        return ConversionOutcome(markdown=markdown, backend=BACKEND_LOCAL)

    return _raise_ocr_failure("PDF", native_error=native_error)


def _convert_with_markitdown(
    file_path: str,
    options: ConversionOptions,
    *,
    use_docintel: bool = False,
    markitdown_session: MarkItDownSession | None = None,
) -> str:
    session = markitdown_session or MarkItDownSession()
    md = session.get(options, use_docintel=use_docintel)
    if not use_docintel and Path(file_path).suffix.lower() == PDF_EXTENSION:
        from markitdown import PdfLimits, ResourceLimitExceeded

        # Allow larger local documents while keeping the upstream glyph and
        # output budgets. Leave cloud and archive conversions at their defaults.
        limits = PdfLimits(max_input_bytes=256 * 1024 * 1024)
        if Path(file_path).stat().st_size > limits.max_input_bytes:
            raise ResourceLimitExceeded("This PDF exceeds 256 MiB. Split it before converting.")
        result = md.convert(file_path, pdf_limits=limits)
    else:
        result = md.convert(file_path)
    return result.markdown or ""


def _convert_with_markitdown_for_session(
    file_path: str,
    options: ConversionOptions,
    *,
    use_docintel: bool = False,
    markitdown_session: MarkItDownSession | None = None,
) -> str:
    """Keep existing converter hooks compatible when no worker session is active."""
    if markitdown_session is None:
        return _convert_with_markitdown(
            file_path,
            options,
            use_docintel=use_docintel,
        )
    return _convert_with_markitdown(
        file_path,
        options,
        use_docintel=use_docintel,
        markitdown_session=markitdown_session,
    )


def _convert_with_glmocr(
    file_path: str,
    options: ConversionOptions,
) -> str:
    normalized_mode = options.normalized_glmocr_mode

    if normalized_mode == GLMOCR_MODE_OLLAMA:
        return _convert_with_glmocr_ollama(file_path, options)

    try:
        from glmocr.api import GlmOcr
    except ImportError as exc:
        raise RuntimeError(
            "GLM-OCR requires the `glmocr` package to be installed."
        ) from exc

    kwargs: dict[str, object] = {"model": "glm-ocr"}

    if normalized_mode == GLMOCR_MODE_MAAS:
        kwargs["mode"] = GLMOCR_MODE_MAAS
        if not _glmocr_api_key_available():
            raise RuntimeError(
                "GLM-OCR MaaS requires ZHIPU_API_KEY or GLMOCR_API_KEY to be set."
            )
    elif normalized_mode == GLMOCR_MODE_SDK_SERVER:
        kwargs["mode"] = GLMOCR_MODE_MAAS
        kwargs["api_url"] = options.normalized_glmocr_sdk_server_url
        kwargs["api_key"] = GLMOCR_SDK_SERVER_API_KEY

    with GlmOcr(**kwargs) as parser:
        result = parser.parse(file_path)

    if error := getattr(result, "_error", None):
        raise RuntimeError(str(error))

    markdown = str(getattr(result, "markdown_result", "") or "").strip()
    # The SDK returns cropped regions in memory and relative imgs/ references.
    # Keep those images with the Markdown without writing into the input folder.
    for filename, image in (getattr(result, "image_files", None) or {}).items():
        with BytesIO() as buffer:
            image.save(buffer, format="PNG")
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        markdown = markdown.replace(
            f"](imgs/{filename})", f"](data:image/png;base64,{encoded})"
        )
    if re.search(
        r"!\[Image \d+-\d+\]\(imgs/cropped_page\d+_idx\d+\.jpg\)"
        r"|!\[\]\(page=\d+,bbox=\[[^\]]*\]\)",
        markdown,
    ):
        raise RuntimeError("GLM-OCR returned an image reference without its image data.")
    return markdown


def _convert_with_glmocr_ollama(
    file_path: str,
    options: ConversionOptions,
) -> str:
    page_markdowns: list[str] = []

    for image in _iter_glmocr_ollama_images(file_path):
        try:
            markdown = _call_glmocr_ollama(image, options)
            if markdown.strip():
                page_markdowns.append(markdown.strip())
        finally:
            if hasattr(image, "close"):
                image.close()

    return "\n\n".join(page_markdowns).strip()


def _convert_image_with_http_ocr(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    markdown = _convert_with_http_ocr(file_path, options)
    if markdown.strip():
        return ConversionOutcome(markdown=markdown, backend=BACKEND_HTTP_OCR)
    raise RuntimeError("HTTP OCR did not extract any text from the image.")


def _convert_pdf_with_http_ocr(
    file_path: str,
    options: ConversionOptions,
) -> ConversionOutcome:
    markdown = _convert_with_http_ocr(file_path, options)
    if markdown.strip():
        return ConversionOutcome(markdown=markdown, backend=BACKEND_HTTP_OCR)
    raise RuntimeError("HTTP OCR did not extract any text from the PDF.")


def _convert_with_http_ocr(file_path: str, options: ConversionOptions) -> str:
    endpoint = options.normalized_http_ocr_endpoint
    if not endpoint:
        raise RuntimeError("Set an HTTP OCR endpoint in Settings first.")

    path = Path(file_path)
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    data: dict[str, str] = {}
    if options.normalized_http_ocr_model:
        data["model"] = options.normalized_http_ocr_model

    headers: dict[str, str] = {}
    api_key_env = options.normalized_http_ocr_api_key_env
    api_key = os.getenv(api_key_env, "").strip() if api_key_env else ""
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        with path.open("rb") as file_obj:
            response = requests.post(
                endpoint,
                data=data,
                files={"file": (path.name, file_obj, content_type)},
                headers=headers,
                timeout=options.normalized_http_ocr_timeout_seconds,
            )
    except requests.Timeout as exc:
        raise RuntimeError("HTTP OCR request timed out.") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"HTTP OCR request failed: {exc}") from exc

    if not response.ok:
        message = response.text.strip()
        raise RuntimeError(
            message or f"HTTP OCR request failed with status {response.status_code}."
        )

    return _extract_http_ocr_response_text(response)


def _extract_http_ocr_response_text(response: requests.Response) -> str:
    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type in {"text/html", "application/xhtml+xml"}:
        raise RuntimeError("HTTP OCR returned HTML. Check the endpoint and authentication.")
    if content_type != "application/json" and not content_type.endswith("+json"):
        return response.text.strip()

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("HTTP OCR returned an invalid JSON response.") from exc

    extracted = _find_text_in_http_ocr_payload(payload)
    if not extracted:
        raise RuntimeError("HTTP OCR returned no usable document text or complete set of pages.")
    return extracted.strip()


def _find_text_in_http_ocr_payload(payload: object, *, page_number: int | None = None) -> str | None:
    """Distinguish a blank page ("") from a response with no text field (None)."""
    if isinstance(payload, str):
        return payload if payload.strip() else ""
    if isinstance(payload, list):
        items = (_find_text_in_http_ocr_payload(item, page_number=page_number) for item in payload)
        return "\n\n".join(item for item in items if item) or None
    if not isinstance(payload, dict):
        return None
    if payload.get("error"):
        location = f"on page {page_number}" if page_number else "while processing the document"
        raise RuntimeError(f"HTTP OCR reported an error {location}.")

    # Prefer formatted document text, but still inspect nested results for
    # failed pages before accepting what may be a partial document.
    text = None
    for key in ("markdown", "text", "result", "content", "output"):
        if key in payload:
            value = _find_text_in_http_ocr_payload(payload[key], page_number=page_number)
            if not text and value is not None:
                text = value

    pages = payload.get("pages")
    if isinstance(pages, list):
        parts = [
            _find_text_in_http_ocr_payload(page, page_number=number)
            for number, page in enumerate(pages, 1)
        ]
        # A metadata-only page list is not a source of document text. An
        # aggregate elsewhere in the response may still be valid.
        if not text and None not in parts:
            return "\n\n".join(part for part in parts if part) or None
    return text


def _iter_glmocr_ollama_images(file_path: str):
    extension = Path(file_path).suffix.lower()

    if extension == PDF_EXTENSION:
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise RuntimeError(
                "GLM-OCR Ollama PDF conversion requires pypdfium2 to be installed."
            ) from exc

        pdf = pdfium.PdfDocument(file_path)
        try:
            for page_index in range(len(pdf)):
                page = pdf[page_index]
                bitmap = None
                try:
                    bitmap = page.render(scale=PDF_RENDER_SCALE)
                    yield bitmap.to_pil().convert("RGB")
                finally:
                    if bitmap is not None and hasattr(bitmap, "close"):
                        bitmap.close()
                    if hasattr(page, "close"):
                        page.close()
        finally:
            if hasattr(pdf, "close"):
                pdf.close()
        return

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "GLM-OCR Ollama image conversion requires Pillow to be installed."
        ) from exc

    with Image.open(file_path) as image:
        yield from _iter_document_image_frames(
            image,
            extension=extension,
        )


def _iter_document_image_frames(image, *, extension: str):
    from PIL import ImageOps, ImageSequence

    frames = ImageSequence.Iterator(image) if extension in TIFF_EXTENSIONS else (image,)
    for frame in frames:
        yield ImageOps.exif_transpose(frame).convert("RGB")


def _call_glmocr_ollama(image, options: ConversionOptions) -> str:
    request_url = _build_glmocr_ollama_url(options)
    payload = {
        "model": options.normalized_glmocr_ollama_model,
        "prompt": GLMOCR_OLLAMA_PROMPT,
        "images": [_encode_image_for_ollama(image)],
        "stream": False,
        "options": {
            "num_predict": GLMOCR_OLLAMA_MAX_TOKENS,
            "temperature": 0.01,
            "top_p": 0.00001,
            "top_k": 1,
            "repeat_penalty": 1.1,
        },
    }

    try:
        response = requests.post(
            request_url,
            json=payload,
            timeout=GLMOCR_OLLAMA_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        raise RuntimeError("GLM-OCR Ollama request timed out.") from exc
    except requests.RequestException as exc:
        raise RuntimeError(
            f"GLM-OCR Ollama request failed to reach Ollama at {request_url}: {exc}"
        ) from exc

    if not response.ok:
        message = response.text.strip()
        raise RuntimeError(
            message
            or f"GLM-OCR Ollama request failed with status {response.status_code}."
        )

    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError("GLM-OCR Ollama returned an invalid JSON response.") from exc

    if not isinstance(result, dict):
        raise RuntimeError("GLM-OCR Ollama returned an invalid JSON response.")
    if result.get("error"):
        raise RuntimeError(f"GLM-OCR Ollama error: {result['error']}")
    if result.get("done") is False or result.get("done_reason") == "length":
        raise RuntimeError("GLM-OCR Ollama returned incomplete text. Try a smaller page or image.")

    markdown = result.get("response")
    if not isinstance(markdown, str):
        raise RuntimeError("GLM-OCR Ollama response did not include output text.")

    return markdown


def _build_glmocr_ollama_url(options: ConversionOptions) -> str:
    host = options.normalized_glmocr_ollama_host.rstrip("/")
    if "://" in host:
        base_url = host
    elif ":" in host and not host.startswith("["):
        base_url = f"http://{host}"
    else:
        base_url = f"http://{host}:{options.normalized_glmocr_ollama_port}"
    return f"{base_url}{GLMOCR_OLLAMA_API_PATH}"


def _build_glmocr_ollama_tags_url(options: ConversionOptions) -> str:
    request_url = _build_glmocr_ollama_url(options)
    if request_url.endswith(GLMOCR_OLLAMA_API_PATH):
        return request_url[: -len(GLMOCR_OLLAMA_API_PATH)] + "/api/tags"
    return request_url.rstrip("/") + "/api/tags"


def _encode_image_for_ollama(image) -> str:
    if image.mode != "RGB":
        image = image.convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _map_pdf_assets(assets: list[object]) -> list[ConversionAsset]:
    mapped_assets: list[ConversionAsset] = []
    for asset in assets:
        source_path = getattr(asset, "path", None)
        mapped_assets.append(
            ConversionAsset(
                filename=str(getattr(asset, "filename", "")),
                source_path=str(Path(source_path).resolve()) if source_path else None,
                preview_markdown_path=str(getattr(asset, "markdown_path", "")),
                page_number=getattr(asset, "page_number", None),
                kind=str(getattr(asset, "kind", "")),
                ocr_text=getattr(asset, "ocr_text", None),
            )
        )
    return mapped_assets


def _convert_url_with_defuddle(url: str) -> str:
    request_url = _build_defuddle_request_url(url)

    try:
        response = requests.get(
            request_url,
            timeout=DEFUDDLE_REQUEST_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        raise RuntimeError(
            "Website conversion timed out while waiting for the Defuddle service."
        ) from exc
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Website conversion failed to reach the Defuddle service: {exc}"
        ) from exc

    if response.status_code == 429:
        raise DefuddleRateLimitError(
            "Defuddle rate limit reached. The free tier allows up to 1,000 requests per month per IP."
        )

    if not response.ok:
        message = response.text.strip()
        raise RuntimeError(message or "Defuddle failed to convert the URL.")

    return response.text.strip()


def _build_defuddle_request_url(url: str) -> str:
    encoded_url = quote(url.strip(), safe="")
    return f"{DEFUDDLE_API_BASE_URL}{encoded_url}"


def _convert_image_with_local_ocr(file_path: str, options: ConversionOptions) -> str:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Local OCR requires Pillow to be installed.") from exc

    page_texts: list[str] = []
    extension = Path(file_path).suffix.lower()
    with Image.open(file_path) as image:
        for prepared in _iter_document_image_frames(image, extension=extension):
            try:
                page_text = _run_tesseract_ocr(prepared, options)
                if page_text.strip():
                    page_texts.append(page_text.strip())
            finally:
                prepared.close()

    return "\n\n".join(page_texts).strip()


def _convert_pdf_with_local_ocr(file_path: str, options: ConversionOptions) -> str:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError(
            "Local PDF OCR requires pypdfium2 to be installed."
        ) from exc

    page_texts: list[str] = []
    pdf = pdfium.PdfDocument(file_path)
    try:
        for page_index in range(len(pdf)):
            page = pdf[page_index]
            bitmap = None
            try:
                bitmap = page.render(scale=PDF_RENDER_SCALE)
                page_text = _run_tesseract_ocr(bitmap.to_pil(), options)
                if page_text.strip():
                    page_texts.append(page_text.strip())
            finally:
                if bitmap is not None and hasattr(bitmap, "close"):
                    bitmap.close()
                if hasattr(page, "close"):
                    page.close()
    finally:
        if hasattr(pdf, "close"):
            pdf.close()

    return "\n\n".join(page_texts).strip()


def _run_tesseract_ocr(image, options: ConversionOptions) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("Local OCR requires pytesseract to be installed.") from exc

    if options.normalized_tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = options.normalized_tesseract_path
    else:
        pytesseract.pytesseract.tesseract_cmd = "tesseract"

    kwargs: dict[str, object] = {"timeout": LOCAL_OCR_TIMEOUT_SECONDS}
    if options.normalized_ocr_languages:
        kwargs["lang"] = options.normalized_ocr_languages
        if options.use_app_tessdata:
            if sys.platform == "win32":
                # pytesseract retains literal quotes in Windows config paths.
                # Pass a single argument directly, including any spaces.
                buffer = BytesIO()
                image.save(buffer, format="PNG")
                proc = subprocess.run(
                    [pytesseract.pytesseract.tesseract_cmd, "stdin", "stdout",
                     "--tessdata-dir", str(readers.pack_dir()), "-l", options.normalized_ocr_languages],
                    input=buffer.getvalue(), capture_output=True, timeout=LOCAL_OCR_TIMEOUT_SECONDS,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if proc.returncode:
                    raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip() or "Tesseract failed.")
                return proc.stdout.decode("utf-8").strip()
            kwargs["config"] = f'--tessdata-dir "{readers.pack_dir()}"'

    try:
        # Some macOS Tesseract builds cannot read pytesseract's /tmp paths.
        # Resolve the input locally without changing the process-wide tempdir.
        if sys.platform == "darwin" and Path(tempfile.gettempdir()).is_relative_to("/tmp"):
            with tempfile.TemporaryDirectory(prefix="markitdown-ocr-") as folder:
                source = Path(folder).resolve() / "page.png"
                image.save(source, format="PNG")
                return str(pytesseract.image_to_string(str(source), **kwargs)).strip()
        return str(pytesseract.image_to_string(image, **kwargs)).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError("Install Tesseract or set its executable path in Settings.") from exc
    except pytesseract.TesseractError as exc:
        if "Failed loading language" in str(exc) or "Error opening data file" in str(exc):
            languages = options.normalized_ocr_languages or "eng"
            raise RuntimeError(
                f"Tesseract could not load language data for {languages}. "
                "Check the installed language packs."
            ) from exc
        raise RuntimeError(f"Tesseract failed: {exc}") from exc


def __getattr__(name: str):
    """Keep the original worker import available to existing GUI callers."""
    if name == "ConversionWorker":
        from markitdowngui.ui_qml.conversion_worker import ConversionWorker
        return ConversionWorker
    raise AttributeError(name)
