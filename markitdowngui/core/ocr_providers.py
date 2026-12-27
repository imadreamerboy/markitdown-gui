"""Shared reader IDs, legacy settings and UI descriptions. No Qt dependencies."""

from . import readers

OCR_PROVIDER_AZURE_TESSERACT = "azure_tesseract"
OCR_PROVIDER_GLMOCR = "glmocr"
OCR_PROVIDER_HTTP = "http"
OCR_PROVIDER_TESSERACT = "tesseract"
LOCAL_PROVIDERS = (*readers.LOCAL_READERS, OCR_PROVIDER_TESSERACT)
OCR_PROVIDER_NONE = "none"
OCR_PROVIDER_ALIASES = {
    **{reader: reader for reader in LOCAL_PROVIDERS},
    "azure": OCR_PROVIDER_AZURE_TESSERACT,
    "azure_tesseract": OCR_PROVIDER_AZURE_TESSERACT,
    "custom_http": OCR_PROVIDER_HTTP,
    "legacy": OCR_PROVIDER_AZURE_TESSERACT,
    "local": OCR_PROVIDER_AZURE_TESSERACT,
    "glmocr": OCR_PROVIDER_GLMOCR,
    "http": OCR_PROVIDER_HTTP,
    "http_ocr": OCR_PROVIDER_HTTP,
}
OCR_FALLBACK_PROVIDERS = {
    OCR_PROVIDER_NONE,
    OCR_PROVIDER_AZURE_TESSERACT,
    OCR_PROVIDER_HTTP,
}
GLMOCR_MODE_MAAS = "maas"
GLMOCR_MODE_OLLAMA = "ollama"
GLMOCR_MODE_SDK_SERVER = "sdk_server"
GLMOCR_MODE_SERVER = "server"
DEFAULT_GLMOCR_SDK_SERVER_URL = "http://127.0.0.1:5002/glmocr/parse"
DEFAULT_GLMOCR_OLLAMA_HOST = "127.0.0.1"
DEFAULT_GLMOCR_OLLAMA_PORT = 11434
DEFAULT_GLMOCR_OLLAMA_MODEL = "glm-ocr:latest"
DEFAULT_HTTP_OCR_API_KEY_ENV = "OCR_HTTP_API_KEY"
DEFAULT_HTTP_OCR_TIMEOUT_SECONDS = 300


def normalize_ocr_provider(value: str, default: str = OCR_PROVIDER_AZURE_TESSERACT) -> str:
    """Normalise saved and legacy OCR provider identifiers."""
    normalized = (value or "").strip().lower()
    return OCR_PROVIDER_ALIASES.get(normalized, default)


# Presentation order for the picker. Availability and explanatory text are
# derived from the current platform, install state and selected language in QML.
OCR_PROVIDER_LABELS = {
    readers.VISION: "Apple Vision",
    readers.DOCLING: "Granite Docling",
    OCR_PROVIDER_TESSERACT: "Tesseract",
    OCR_PROVIDER_AZURE_TESSERACT: "Azure + Tesseract",
    OCR_PROVIDER_GLMOCR: "GLM-OCR",
    OCR_PROVIDER_HTTP: "HTTP OCR",
}
