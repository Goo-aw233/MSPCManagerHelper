from tkinter import messagebox

import customtkinter

from core import (
    AppMetadata,
    ResourceLocator,
    get_localization_translators
)
from gui.components import (
    AboutPageWidgets,
    CTkIconButton,
    FLUENT_ICONS
)
from gui.components.widgets import ContentMenu
from handlers.shared import (
    URILauncher,
    ViewTextFile
)
from .base_page_frame import BaseInfoPageFrame


class AboutPage(BaseInfoPageFrame, AboutPageWidgets):
    def __init__(self, parent, app_translator, font_family):
        super().__init__(
            parent=parent,
            app_translator=app_translator,
            font_family=font_family,
            page_title_key="pages.navigation.about"
        )

        # Build UI Sections
        self._create_app_information_section()
        self._create_term_of_use_section()
        self._create_privacy_policy_section()
        self._create_get_help_section()

    def _create_app_information_section(self):
        # === App Information Section ===
        self._create_section_label(self.app_translator.translate("pages.about.app_info"))

        self.app_info_group = self._create_group_frame()

        # --- App Base Info ---
        self._create_info_card(
            self.app_info_group,
            title=AppMetadata.APP_NAME,
            description=AppMetadata.APP_VERSION
        )

        self._create_separator(self.app_info_group)

        # --- Contributors ---
        contributors_container = customtkinter.CTkFrame(self.app_info_group, fg_color="transparent")
        contributors_container.pack(fill="x", padx=10, pady=8)

        # Text Column
        contributors_text_frame = customtkinter.CTkFrame(contributors_container, fg_color="transparent")
        contributors_text_frame.pack(side="left", fill="both", expand=True, padx=5)

        customtkinter.CTkLabel(
            contributors_text_frame,
            text=self.app_translator.translate("pages.about.contributors"),
            font=customtkinter.CTkFont(family=self.font_family, size=14),
            anchor="w"
        ).pack(fill="x")

        contributors_list_frame = customtkinter.CTkFrame(contributors_text_frame, fg_color="transparent")
        contributors_list_frame.pack(fill="x", anchor="w")

        for name, contributor_url in AppMetadata.APP_CONTRIBUTORS.items():
            link = customtkinter.CTkLabel(
                contributors_list_frame,
                text=name,
                font=customtkinter.CTkFont(family=self.font_family, size=12),
                text_color=("#1f6aa5", "#3a7ebf"),
                cursor="hand2"
            )
            link.pack(side="left", padx=(0, 10))
            link.bind("<Button-1>", lambda e, u=contributor_url, n=name: URILauncher.launch_url(
                url=u,
                contributor_url=u,
                target_name=f"{n}'s Profile",
                messagebox_error_message="handlers.open_contributor_url_error",
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator
                )
            )

        # --- Separator ---
        self._create_separator(self.app_info_group)

        # --- Translators ---
        translators_list = get_localization_translators(self.app_translator)
        if translators_list:
            translators_container = customtkinter.CTkFrame(self.app_info_group, fg_color="transparent")
            translators_container.pack(fill="x", padx=10, pady=8)

            # Text Column
            translators_text_frame = customtkinter.CTkFrame(translators_container, fg_color="transparent")
            translators_text_frame.pack(side="left", fill="both", expand=True, padx=5)

            customtkinter.CTkLabel(
                translators_text_frame,
                text=self.app_translator.translate("pages.about.translators"),
                font=customtkinter.CTkFont(family=self.font_family, size=14),
                anchor="w"
            ).pack(fill="x")

            translators_list_frame = customtkinter.CTkFrame(translators_text_frame, fg_color="transparent")
            translators_list_frame.pack(fill="x", anchor="w")

            for username, display_name in translators_list:
                github_profile_url = f"https://github.com/{username}"
                link = customtkinter.CTkLabel(
                    translators_list_frame,
                    text=display_name,
                    font=customtkinter.CTkFont(family=self.font_family, size=12),
                    text_color=("#1f6aa5", "#3a7ebf"),
                    cursor="hand2"
                )
                link.pack(side="left", padx=(0, 10))
                link.bind("<Button-1>", lambda e, u=github_profile_url, n=display_name: URILauncher.launch_url(
                    url=u,
                    contributor_url=u,
                    target_name=f"{n}'s GitHub Profile",
                    messagebox_error_message="handlers.open_contributor_url_error",
                    logger=self.logger,
                    log_file_path=self.log_file_path,
                    app_translator=self.app_translator
                    )
                )
        else:
             self._create_info_card(
                self.app_info_group,
                title=self.app_translator.translate("pages.about.translators"),
                description=None
            )

        # --- Separator ---
        self._create_separator(self.app_info_group)

        # --- License ---
        self._create_info_card(
            self.app_info_group,
            title=self.app_translator.translate("pages.about.license"),
            description=AppMetadata.APP_LICENSE_URL,
            description_command=lambda: URILauncher.launch_url(
                url=AppMetadata.APP_LICENSE_URL,
                target_name=f"License",
                messagebox_error_message="handlers.open_license_error",
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator,
                license_url=AppMetadata.APP_LICENSE_URL
            )
        )

        # --- Separator ---
        self._create_separator(self.app_info_group)

        # --- Repository ---
        self._create_info_card(
             self.app_info_group,
             title=self.app_translator.translate("pages.about.repository"),
             description=AppMetadata.APP_GITHUB_REPOSITORY_URL,
             description_command=lambda: URILauncher.launch_url(
                url=AppMetadata.APP_GITHUB_REPOSITORY_URL,
                target_name=f"GitHub Repository",
                messagebox_error_message="handlers.open_github_repository_error",
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator,
                github_repository_url=AppMetadata.APP_GITHUB_REPOSITORY_URL
            )
        )

        # --- Third-Party Notices ---
        # Bundle: packaged into assets/license.
        # Source: ThirdPartyNotices.txt at repository root, THIRD_PARTY_NOTICES.txt under docs/.
        third_party_notice_paths = []
        for filename, source_dirs in (
            ("ThirdPartyNotices.txt", ()),
            ("THIRD_PARTY_NOTICES.txt", ("docs",)),
        ):
            # Bundle: <root>/assets/license/<filename>
            path = ResourceLocator.locate_asset("license", filename)
            # Source: <root>/<source_dirs>/<filename> (probed via the resource candidate roots)
            if path is None:
                path = ResourceLocator.locate_root_file(*source_dirs, filename)
            if path is not None:
                third_party_notice_paths.append(path)

        if third_party_notice_paths:
            # --- Separator ---
            self._create_separator(self.app_info_group)

            # --- Third-Party Notices ---
            notices_container = customtkinter.CTkFrame(self.app_info_group, fg_color="transparent")
            notices_container.pack(fill="x", padx=10, pady=8)

            # Text Column
            notices_text_frame = customtkinter.CTkFrame(notices_container, fg_color="transparent")
            notices_text_frame.pack(side="left", fill="both", expand=True, padx=5)

            customtkinter.CTkLabel(
                notices_text_frame,
                text=self.app_translator.translate("pages.about.third_party_notices"),
                font=customtkinter.CTkFont(family=self.font_family, size=14),
                anchor="w"
            ).pack(fill="x")

            notices_list_frame = customtkinter.CTkFrame(notices_text_frame, fg_color="transparent")
            notices_list_frame.pack(fill="x", anchor="w")

            for notice_path in third_party_notice_paths:
                link = customtkinter.CTkLabel(
                    notices_list_frame,
                    text=notice_path.name,
                    font=customtkinter.CTkFont(family=self.font_family, size=12),
                    text_color=("#1f6aa5", "#3a7ebf"),
                    cursor="hand2"
                )
                link.pack(side="left", padx=(0, 10))
                link.bind(
                    "<Button-1>",
                    lambda e, p=notice_path: ViewTextFile.open_text_file(
                        logger=self.logger,
                        text_file_path=str(p),
                        app_translator=self.app_translator
                    )
                )

        # --- Separator ---
        self._create_separator(self.app_info_group)

        # --- View Log File ---
        self._create_info_card(
            self.app_info_group,
            title=self.app_translator.translate("pages.about.view_log_file"),
            description=self.log_file_path,
            description_command=lambda: ViewTextFile.open_text_file(
                logger=self.logger,
                text_file_path=self.log_file_path,
                app_translator=self.app_translator
            )
        )
        # === End of App Information Section ===

    def _create_term_of_use_section(self):
        # === Term of Use Section ===
        self._create_section_label(self.app_translator.translate("pages.about.term_of_use"))

        # Term of Use Card
        self.term_of_use_card = customtkinter.CTkFrame(
            self.scroll_frame,
            corner_radius=4,
            border_width=1,
            border_color=("gray80", "gray30")
        )
        self.term_of_use_card.pack(fill="x", padx=20, pady=10)

        # Card Header
        self.term_of_use_title_label = customtkinter.CTkLabel(
            self.term_of_use_card,
            text=self.app_translator.translate("pages.about.term_of_use_content.title"),
            font=customtkinter.CTkFont(family=self.font_family, size=16, weight="bold")
        )
        self.term_of_use_title_label.pack(anchor="w", padx=16, pady=(16, 8))

        # Card Content
        self.term_of_use_content_textbox = customtkinter.CTkTextbox(
            self.term_of_use_card,
            font=customtkinter.CTkFont(family=self.font_family, size=12),
            fg_color="transparent",
            wrap="word",
            height=130
        )
        self.term_of_use_content_textbox.pack(fill="x", padx=16, pady=(0, 16))

        term_of_use_content = (
            f"{self.app_translator.translate('pages.about.term_of_use_content.preface')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.modification_date')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.1_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.1_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.2_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.2_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.3_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.3_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.4_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.4_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.5_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.5_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.6_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.6_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.7_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.7_body')}\n\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.8_title')}\n"
            f"{self.app_translator.translate('pages.about.term_of_use_content.8_body')}"
        )
        self.term_of_use_content_textbox.insert("0.0", term_of_use_content)
        self.term_of_use_content_textbox.configure(state="disabled")

        self.term_of_use_content_menu = ContentMenu(
            parent=self.term_of_use_content_textbox,
            target_widget=self.term_of_use_content_textbox,
            app_translator=self.app_translator,
            font_family=self.font_family,
            actions=[ContentMenu.COPY, None, ContentMenu.SELECT_ALL]
        )
        self.term_of_use_content_menu.bind_to()
        # === End of Term of Use Section ===

    def _create_privacy_policy_section(self):
        # === Privacy Policy Section ===
        self._create_section_label(self.app_translator.translate("pages.about.privacy_policy"))

        # Privacy Policy Card
        self.privacy_policy_card = customtkinter.CTkFrame(
            self.scroll_frame,
            corner_radius=4,
            border_width=1,
            border_color=("gray80", "gray30")
        )
        self.privacy_policy_card.pack(fill="x", padx=20, pady=10)

        # Card Header
        self.privacy_policy_title_label = customtkinter.CTkLabel(
            self.privacy_policy_card,
            text=self.app_translator.translate("pages.about.privacy_policy_content.title"),
            font=customtkinter.CTkFont(family=self.font_family, size=16, weight="bold")
        )
        self.privacy_policy_title_label.pack(anchor="w", padx=16, pady=(16, 8))

        # Card Content
        self.privacy_policy_content_textbox = customtkinter.CTkTextbox(
            self.privacy_policy_card,
            font=customtkinter.CTkFont(family=self.font_family, size=12),
            fg_color="transparent",
            wrap="word",
            height=130
        )
        self.privacy_policy_content_textbox.pack(fill="x", padx=16, pady=(0, 16))

        privacy_policy_content = (
            f"{self.app_translator.translate('pages.about.privacy_policy_content.modification_date')}\n\n"
            f"{self.app_translator.translate('pages.about.privacy_policy_content.1')}\n\n"
            f"{self.app_translator.translate('pages.about.privacy_policy_content.2')}"
        )
        self.privacy_policy_content_textbox.insert("0.0", privacy_policy_content)
        self.privacy_policy_content_textbox.configure(state="disabled")

        self.privacy_policy_content_menu = ContentMenu(
            parent=self.privacy_policy_content_textbox,
            target_widget=self.privacy_policy_content_textbox,
            app_translator=self.app_translator,
            font_family=self.font_family,
            actions=[ContentMenu.COPY, None, ContentMenu.SELECT_ALL]
        )
        self.privacy_policy_content_menu.bind_to()
        # === End of Privacy Policy Section ===

    def _create_get_help_section(self):
        # === Get Help Section ===
        self._create_section_label(self.app_translator.translate("pages.about.get_help"))

        self.get_help_group = self._create_group_frame()

        # --- Get Help ---
        self.official_website_button = self._create_info_card(
            self.get_help_group,
            title=self.app_translator.translate("pages.about.get_help"),
            description=self.app_translator.translate("pages.about.get_help_description"),
            widget_constructor=CTkIconButton,
            text=self.app_translator.translate("pages.about.get_help"),
            icon_char=FLUENT_ICONS["help"],
            icon_size=16,
            command=lambda: (
                messagebox.showinfo(
                    title=self.app_translator.translate("common.info"),
                    message=self.app_translator.translate("pages.about.get_help_message")
                ),
                URILauncher.launch_url(
                    url=AppMetadata.MICROSOFT_PC_MANAGER_URL,
                    official_website_url=AppMetadata.MICROSOFT_PC_MANAGER_URL,
                    target_name="Official Website",
                    messagebox_error_message="handlers.open_official_website_error",
                    logger=self.logger,
                    log_file_path=self.log_file_path,
                    app_translator=self.app_translator
                )
            )
        )

        # --- Separator ---
        self._create_separator(self.get_help_group)

        # --- Official Website ---
        self.official_website_button = self._create_info_card(
            self.get_help_group,
            title=self.app_translator.translate("pages.about.official_website"),
            description=self.app_translator.translate("pages.about.official_website_description"),
            widget_constructor=CTkIconButton,
            text=self.app_translator.translate("pages.about.official_website"),
            icon_char=FLUENT_ICONS["website"],
            icon_size=16,
            command=lambda: URILauncher.launch_url(
                url=AppMetadata.MICROSOFT_PC_MANAGER_URL,
                official_website_url=AppMetadata.MICROSOFT_PC_MANAGER_URL,
                target_name="Official Website",
                messagebox_error_message="handlers.open_official_website_error",
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator
            )
        )
        # === End of Get Help Section ===
