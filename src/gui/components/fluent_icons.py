"""Centralized FluentSystemIcons glyph definitions.

Every Fluent icon glyph used by the UI is defined here in a single place. The
decimal codepoints are taken from FluentSystemIcons-Regular.json; the bundled
FluentSystemIcons-Regular.ttf maps these codepoints to icon glyphs.

To add a new icon, look up ``ic_fluent_<name>_24_regular`` in
FluentSystemIcons-Regular.json, take its decimal codepoint and add an entry:
``"<semantic name>": chr(<codepoint>),``

Information About FluentSystemIcons-Regular.ttf:
Version At the Time of Commit: 1.1.338
Archived Font:
https://github.com/microsoft/fluentui-system-icons/blob/fb047fb395f45ccf1129f8eaee672c9dfa99152e/fonts/FluentSystemIcons-Regular.ttf
Archived JSON:
https://github.com/microsoft/fluentui-system-icons/blob/fb047fb395f45ccf1129f8eaee672c9dfa99152e/fonts/FluentSystemIcons-Regular.json

FluentSystemIcons-Regular.ttf Download:
https://github.com/microsoft/fluentui-system-icons/blob/main/fonts/FluentSystemIcons-Regular.ttf
More Character Mappings for FluentSystemIcons-Regular.ttf:
https://github.com/microsoft/fluentui-system-icons/blob/main/fonts/FluentSystemIcons-Regular.json
"""

from typing import Final

FLUENT_ICONS: Final = {
    # ===== Icon Button =====
    "administrator": chr(63680), # ic_fluent_window_shield_24_regular
    "help": chr(63038),          # ic_fluent_question_circle_24_regular
    "open": chr(62851),          # ic_fluent_open_24_regular
    "power": chr(62991),         # ic_fluent_power_24_regular
    "privacy": chr(63167),       # ic_fluent_shield_24_regular
    "refresh": chr(61758),       # ic_fluent_arrow_clockwise_24_regular
    "website": chr(62555),       # ic_fluent_globe_24_regular

    # ===== Navigation =====
    "about": chr(62628),         # ic_fluent_info_24_regular
    "home": chr(62593),          # ic_fluent_home_24_regular
    "installer": chr(61777),     # ic_fluent_arrow_download_24_regular
    "maintenance": chr(61954),   # ic_fluent_broom_24_regular
    "settings": chr(63146),      # ic_fluent_settings_24_regular
    "toolbox": chr(63535),       # ic_fluent_toolbox_24_regular
    "uninstaller": chr(62285),   # ic_fluent_delete_24_regular
    "utilities": chr(63681),     # ic_fluent_wrench_24_regular
}
