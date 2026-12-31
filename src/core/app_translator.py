import ctypes
import json
import re

from .app_resources import ResourceLocator


class AppTranslator:
    """Resolve the UI locale and load the matching translation JSON.

    Prefer ``GetUserPreferredUILanguages`` to read the user's preferred display
    language list and pick the first supported entry. If the list cannot be read,
    convert the LANGID returned by ``GetUserDefaultUILanguage`` to a locale
    name. Fall back to en-US if no supported language is found. ``resolve_locale()``
    accepts both BCP 47 and POSIX-style language codes, normalizing case and
    separators and mapping the supported Chinese Hans/Hant script and region
    subtags.

    To add a language, add its canonical BCP 47 code to ``SUPPORTED_LOCALES``,
    add ``assets/locales/<tag>.json`` using ``en-US.json`` as the template, and
    extend ``resolve_locale()``. Also add the language to the language list in
    ``SettingsPage`` and to the ``metadata.i18n.locales`` field in every language
    file, then add the corresponding font entry to ``SetFontFamily``.

    GetUserPreferredUILanguages:
    https://learn.microsoft.com/windows/win32/api/winnls/nf-winnls-getuserpreferreduilanguages

    GetUserDefaultUILanguage:
    https://learn.microsoft.com/windows/win32/api/winnls/nf-winnls-getuserdefaultuilanguage
    """

    DEFAULT_LOCALE = "en-US"
    SUPPORTED_LOCALES = ("en-US", "zh-CN", "zh-TW")

    # Request language names instead of hexadecimal language identifiers.
    _MUI_LANGUAGE_NAME = 0x8
    _LOCALE_NAME_MAX_LENGTH = 85

    def __init__(self, locale_name):
        self.locale = self.resolve_locale(locale_name) or self.DEFAULT_LOCALE
        self.translations = self.load_translations()

    def load_translations(self):
        file_path = ResourceLocator.locate_asset("locales", f"{self.locale}.json")
        if file_path is None:
            # If the current language cannot be found under any
            # packaging method, fall back to the default language.
            file_path = ResourceLocator.locate_asset("locales", f"{self.DEFAULT_LOCALE}.json")
        if file_path is None:
            # When the key is missing, only the original key is displayed.
            return {}
        with file_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def translate(self, key):
        # Basic Validation
        if not key:
            return key
        # Non-string keys are returned as-is.
        if not isinstance(key, str):
            return key

        # Hierarchical Lookup
        current = self.translations
        for segment in key.split("."):
            if not isinstance(current, dict) or segment not in current:
                return key
            current = current.get(segment)

        return current if current is not None else key

    @staticmethod
    def resolve_locale(locale_name: object) -> str | None:
        if not isinstance(locale_name, str):
            return None

        # POSIX names may append an encoding or modifier that is not part of the language tag.
        language_tag = re.split(r"[.@]", locale_name.strip(), maxsplit=1)[0]
        if not language_tag or language_tag.upper() in {"C", "POSIX"}:
            return None

        subtags = language_tag.replace("_", "-").casefold().split("-")
        if subtags[0] == "en":
            return "en-US"
        if subtags[0] != "zh":
            return None

        for part in subtags[1:]:
            # Extension and private-use singletons end the script/region section
            # to keep their two-letter keys from being read as regions.
            if len(part) == 1:
                break
            if part in {"chs", "hans"}:
                return "zh-CN"
            if part in {"cht", "hant", "hk", "mo", "tw"}:
                return "zh-TW"
        return "zh-CN"

    @staticmethod
    def _get_windows_preferred_ui_languages() -> list[str]:
        try:
            kernel32 = ctypes.windll.kernel32
            count = ctypes.c_ulong(0)
            size = ctypes.c_ulong(0)
            if not kernel32.GetUserPreferredUILanguages(
                AppTranslator._MUI_LANGUAGE_NAME,
                ctypes.byref(count),
                None,
                ctypes.byref(size),
            ) or not size.value:
                return []
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.GetUserPreferredUILanguages(
                AppTranslator._MUI_LANGUAGE_NAME,
                ctypes.byref(count),
                buffer,
                ctypes.byref(size),
            ):
                return []
            languages = ctypes.wstring_at(buffer, size.value).split("\0")
            return [tag for tag in languages if tag]
        except (AttributeError, OSError):
            return []

    @staticmethod
    def _get_windows_default_ui_language() -> str | None:
        try:
            kernel32 = ctypes.windll.kernel32
            langid = kernel32.GetUserDefaultUILanguage()
            buffer = ctypes.create_unicode_buffer(AppTranslator._LOCALE_NAME_MAX_LENGTH)
            # SORT_DEFAULT is zero, making a LANGID a valid LCID directly.
            if not kernel32.LCIDToLocaleName(langid, buffer, len(buffer), 0):
                return None
            return buffer.value or None
        except (AttributeError, OSError):
            return None

    @staticmethod
    def detect_system_language() -> str:
        preferred_languages = AppTranslator._get_windows_preferred_ui_languages()
        if preferred_languages:
            for locale_name in preferred_languages:
                resolved_locale = AppTranslator.resolve_locale(locale_name)
                if resolved_locale:
                    return resolved_locale
            return AppTranslator.DEFAULT_LOCALE

        default_ui_language = AppTranslator.resolve_locale(
            AppTranslator._get_windows_default_ui_language()
        )
        return default_ui_language or AppTranslator.DEFAULT_LOCALE

    @staticmethod
    def get_supported_locales() -> list[str]:
        return sorted(AppTranslator.SUPPORTED_LOCALES)

    @staticmethod
    def is_supported_locale(locale_name: object) -> bool:
        return AppTranslator.resolve_locale(locale_name) is not None
