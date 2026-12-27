import re
from pathlib import Path

from markitdowngui.utils.translations import get_translation, get_available_languages, TRANSLATIONS

def test_get_translation_english():
    """Test retrieving a standard English translation."""
    assert get_translation('en', 'app_title') == "MarkItDown GUI Wrapper"

def test_get_translation_chinese():
    """Test retrieving a standard Chinese translation."""
    assert get_translation('zh_CN', 'app_title') == "MarkItDown GUI 包装器"

def test_get_translation_fallback_to_english():
    """Test that it falls back to English if a key is missing in another language."""
    # Temporarily add a key that only exists in English
    TRANSLATIONS['en']['only_in_english'] = 'English Fallback'
    assert get_translation('zh_CN', 'only_in_english') == 'English Fallback'
    del TRANSLATIONS['en']['only_in_english'] # Clean up the temporary key

def test_get_translation_fallback_to_key():
    """Test that it falls back to the key itself if no translation is found."""
    assert get_translation('en', 'a_completely_nonexistent_key') == 'a_completely_nonexistent_key'

def test_get_translation_nonexistent_language():
    """Test that it falls back to English for a language that doesn't exist."""
    assert get_translation('de', 'app_title') == "MarkItDown GUI Wrapper"

def test_get_available_languages():
    """Test that it returns the correct dictionary of available languages."""
    langs = get_available_languages()
    assert 'en' in langs
    assert 'zh_CN' in langs
    assert langs['en'] == "&English"
    assert langs['zh_CN'] == "简体中文(&S)" 


def test_qml_translation_keys_exist_in_every_configured_language():
    qml_root = Path(__file__).resolve().parents[2] / "markitdowngui" / "qml"
    qml_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in qml_root.rglob("*.qml")
    )
    keys = set(re.findall(r'root\.tr\("([^"]+)"\)', qml_text))

    for language in TRANSLATIONS:
        assert keys <= TRANSLATIONS[language].keys()


def test_batch_url_translations_have_locale_and_placeholder_parity():
    required_keys = {
        "qml_add_urls",
        "qml_add_urls_description",
        "qml_add_urls_to_queue_action",
        "qml_batch_urls_input",
        "qml_batch_urls_input_description",
        "qml_batch_urls_instruction",
        "qml_batch_urls_placeholder",
        "qml_cancel",
        "qml_import_txt",
        "qml_import_txt_description",
        "qml_import_url_list",
        "qml_multiple_urls",
        "qml_multiple_urls_description",
        "qml_text_files_filter",
        "qml_url_import_decode_error",
        "qml_url_import_empty",
        "qml_url_import_invalid_lines",
        "qml_url_import_overflow",
        "qml_url_import_read_error",
        "qml_url_import_summary",
        "qml_url_import_txt_only",
    }
    placeholder_pattern = re.compile(r"\{[^}]+\}")

    for language, values in TRANSLATIONS.items():
        assert required_keys <= values.keys(), language
        for key in required_keys:
            assert set(placeholder_pattern.findall(values[key])) == set(
                placeholder_pattern.findall(TRANSLATIONS["en"][key])
            ), (language, key)

def test_home_translation_keys_exist():
    """Ensure new Home UX translation keys exist in every configured language."""
    required_keys = [
        "home_empty_state_title",
        "home_queue_title_with_count",
        "home_back_to_queue_button",
        "home_start_over_button",
        "home_rendered_view_button",
        "home_raw_view_button",
        "home_copy_markdown_button",
        "home_save_markdown_button",
        "home_add_url_button",
        "home_url_placeholder",
        "home_url_invalid_title",
        "home_url_invalid_message",
        "home_preserve_pdf_images_label",
        "home_fast_pdf_conversion_label",
        "home_fast_pdf_conversion_detail",
        "home_preserve_pdf_images_tooltip",
        "home_preserve_pdf_images_note",
        "home_preserve_pdf_images_glmocr_note",
        "home_preserve_docx_images_label",
        "home_preserve_docx_images_tooltip",
        "home_preserve_images_note",
        "home_queue_ocr_label",
        "home_queue_ocr_tooltip",
        "home_preview_file_default",
        "home_preview_for_file",
        "home_save_mode_label",
        "home_save_mode_combined",
        "home_save_mode_separate",
        "remove_selected_action",
        "clear_list_action",
        "settings_ocr_group",
        "settings_save_to_source_folder_label",
        "settings_save_to_source_folder_tooltip",
        "settings_ocr_enable_label",
        "settings_ocr_provider_label",
        "settings_ocr_provider_azure_tesseract",
        "settings_ocr_provider_glmocr",
        "settings_glmocr_group",
        "settings_ocr_fallback_label",
        "settings_glmocr_mode_label",
        "settings_glmocr_mode_maas",
        "settings_glmocr_mode_ollama",
        "settings_glmocr_mode_sdk_server",
        "settings_glmocr_ollama_note",
        "settings_glmocr_ollama_host_label",
        "settings_glmocr_ollama_host_placeholder",
        "settings_glmocr_ollama_port_label",
        "settings_glmocr_ollama_model_label",
        "settings_glmocr_ollama_model_placeholder",
        "settings_glmocr_sdk_server_note",
        "settings_glmocr_sdk_server_url_label",
        "settings_glmocr_sdk_server_url_placeholder",
        "settings_azure_tesseract_ocr_group",
        "settings_docintel_label",
        "settings_test_azure_button",
        "settings_test_azure_in_progress",
        "settings_test_azure_tooltip",
        "settings_test_azure_success_title",
        "settings_test_azure_success_message",
        "settings_test_azure_failure_title",
        "settings_test_azure_failure_message",
        "settings_test_azure_auth_api_key",
        "settings_test_azure_auth_identity",
        "settings_ocr_language_label",
        "settings_tesseract_path_label",
        "settings_tesseract_dialog",
        "conversion_partial_failure_title",
        "conversion_partial_failure_message",
        "conversion_backend_summary",
        "conversion_backend_summary_item",
        "conversion_backend_azure",
        "conversion_backend_defuddle",
        "conversion_backend_glmocr",
        "conversion_backend_http_ocr",
        "conversion_backend_local",
        "conversion_backend_native",
        "conversion_backend_docx_images",
        "conversion_backend_pdf_images",
        "conversion_backend_pdf_inspector",
        "conversion_source_heading",
        "save_combined_complete_title",
        "save_combined_complete_message",
        "save_individual_complete_multi_dir_message",
        "help_open_glmocr",
        "help_open_glmocr_self_host",
        "help_open_glmocr_ollama",
        "help_open_defuddle_docs",
        "help_open_azure_ocr_pricing",
        "help_open_tesseract",
        "help_faq_title",
        "help_faq_defuddle_question",
        "help_faq_defuddle_answer",
        "help_faq_defuddle_limits_question",
        "help_faq_defuddle_limits_answer",
        "help_faq_tesseract_windows_question",
        "help_faq_tesseract_windows_answer",
        "help_faq_tesseract_macos_question",
        "help_faq_tesseract_macos_answer",
        "help_faq_tesseract_linux_question",
        "help_faq_tesseract_linux_answer",
        "help_faq_glmocr_local_hosting_question",
        "help_faq_glmocr_local_hosting_answer",
        "help_faq_glmocr_question",
        "help_faq_glmocr_answer",
        "help_faq_azure_question",
        "help_faq_azure_answer",
        "help_faq_local_fallback_question",
        "help_faq_local_fallback_answer",
    ]

    for lang in TRANSLATIONS:
        for key in required_keys:
            assert key in TRANSLATIONS[lang]


def test_workspace_strings_include_the_same_placeholders_in_every_language():
    keys = {key for key in TRANSLATIONS["en"] if key.startswith("workspace_")}
    assert keys
    for language, values in TRANSLATIONS.items():
        assert keys <= values.keys(), language
        for key in keys:
            assert values[key].strip(), (language, key)
            assert sorted(re.findall(r"\{[^}]+\}", values[key])) == sorted(
                re.findall(r"\{[^}]+\}", TRANSLATIONS["en"][key])
            ), (language, key)
