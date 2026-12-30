import tkinter
import tkinter.filedialog

import customtkinter
from CTkToolTip import CTkToolTip

from core import (
    AdvancedStartup,
    OptionalChecks
)
from gui.components import (
    BaseWidgets,
    ScrollableFrame
)
from modules.installer import (
    InstallMicrosoftEdgeWebView2Runtime,
    InstallViaDISM,
    InstallViaMicrosoftStore,
    InstallViaPowerShellForCurrentUser,
    ReinstallViaPowerShell
)
from .base_page_frame import BaseFuncPageFrame


class InstallerPage(BaseFuncPageFrame, BaseWidgets):
    def __init__(self, parent, app_translator, font_family, on_mspcm_version_changed=None):
        super().__init__(
            parent=parent,
            app_translator=app_translator,
            font_family=font_family,
            page_title_key="pages.navigation.installer",
            events_textbox_wrap="none",
            on_mspcm_version_changed=on_mspcm_version_changed
        )

        # Build UI Sections
        self._create_online_install_section()
        self._create_offline_install_section()

        # Operation cards protected by the global operation lock.
        self._operation_cards = [
            (self.install_via_msstore_card, self._refresh_install_via_msstore_state),
            (self.install_webview2_card, self._refresh_install_webview2_state),
            (self.install_via_dism_card, self._refresh_install_via_dism_state),
            (self.install_via_powershell_current_user_card, self._refresh_install_via_powershell_state),
            (self.reinstall_via_powershell_card, self._refresh_reinstall_via_powershell_state),
        ]
        self._register_operation_cards()

    def _create_online_install_section(self):
        # === Online Install Section ===
        self._create_section_label(self.app_translator.translate("pages.installer.online_install"))

        # --- Install via Microsoft Store ---
        install_via_msstore_frame = self._create_group_frame()
        install_via_msstore_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.install_via_msstore_card = self._create_actions_card(
            parent=install_via_msstore_frame,
            title=self.app_translator.translate("pages.installer.install_via_msstore"),
            description=self.app_translator.translate("pages.installer.install_via_msstore_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_install_via_msstore
        )

        self._create_separator(install_via_msstore_frame)

        # - Open Options -
        self.open_msstore_options_frame = ScrollableFrame(
            install_via_msstore_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.open_msstore_options_frame.pack(fill="x", padx=10, pady=5)

        self.open_msstore_var = tkinter.StringVar(value="open_msstore")

        # Open Microsoft Store
        self.open_msstore_radiobutton = customtkinter.CTkRadioButton(
            self.open_msstore_options_frame,
            text=self.app_translator.translate("pages.installer.open_msstore"),
            variable=self.open_msstore_var,
            value="open_msstore",
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.open_msstore_radiobutton.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # Open Microsoft Store Web Page
        self.open_msstore_web_radiobutton = customtkinter.CTkRadioButton(
            self.open_msstore_options_frame,
            text=self.app_translator.translate("pages.installer.open_msstore_web"),
            variable=self.open_msstore_var,
            value="open_msstore_web",
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.open_msstore_web_radiobutton.grid(row=0, column=1, sticky="w", padx=10, pady=5)

        # Download Online Installer
        self.download_online_installer_radiobutton = customtkinter.CTkRadioButton(
            self.open_msstore_options_frame,
            text=self.app_translator.translate("pages.installer.download_online_installer"),
            variable=self.open_msstore_var,
            value="download_online_installer",
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.download_online_installer_radiobutton.grid(row=0, column=2, sticky="w", padx=10, pady=5)

        # Apply Initial State
        self._refresh_install_via_msstore_state()

        # --- Install Microsoft EdgeWebView2 Runtime ---
        install_webview2_frame = self._create_group_frame()
        install_webview2_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.install_webview2_card = self._create_actions_card(
            parent=install_webview2_frame,
            title=self.app_translator.translate("pages.installer.install_webview2"),
            description=self.app_translator.translate("pages.installer.install_webview2_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_install_webview2
        )

        self._create_separator(install_webview2_frame)

        # - Install Microsoft EdgeWebView2 Runtime Options -
        self.install_webview2_options_frame = ScrollableFrame(
            install_webview2_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.install_webview2_options_frame.pack(fill="x", padx=10, pady=5)

        self.install_webview2_installer_var = tkinter.StringVar(value="online_install")

        # via EdgeUpdate
        self.via_edgeupdate_radiobutton = customtkinter.CTkRadioButton(
            self.install_webview2_options_frame,
            text=self.app_translator.translate("pages.installer.via_edgeupdate"),
            variable=self.install_webview2_installer_var,
            value="via_edgeupdate",
            command=self._refresh_install_webview2_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.via_edgeupdate_radiobutton.grid(row=0, column=0, sticky="w", padx=10, pady=5)
        CTkToolTip(self.via_edgeupdate_radiobutton,
                   self.app_translator.translate("pages.installer.via_edgeupdate_tooltip"),
                   font=(self.font_family, 12))

        # Online Installer
        self.online_installer_radiobutton = customtkinter.CTkRadioButton(
            self.install_webview2_options_frame,
            text=self.app_translator.translate("pages.installer.online_installer"),
            variable=self.install_webview2_installer_var,
            value="online_install",
            command=self._refresh_install_webview2_state,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.online_installer_radiobutton.grid(row=0, column=1, sticky="w", padx=10, pady=5)

        # Offline Installer
        self.offline_installer_radiobutton = customtkinter.CTkRadioButton(
            self.install_webview2_options_frame,
            text=self.app_translator.translate("pages.installer.offline_installer"),
            variable=self.install_webview2_installer_var,
            value="offline_install",
            command=self._refresh_install_webview2_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.offline_installer_radiobutton.grid(row=0, column=2, sticky="w", padx=10, pady=5)

        # Silent Install
        self.silent_install_var = tkinter.BooleanVar(value=False)
        self.silent_install_checkbox = customtkinter.CTkCheckBox(
            self.install_webview2_options_frame,
            text=self.app_translator.translate("pages.installer.silent_install"),
            variable=self.silent_install_var,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.silent_install_checkbox.grid(row=0, column=3, sticky="w", padx=10, pady=5)

        # Apply Initial WebView2 Installer State
        self._refresh_install_webview2_state()
        # === End of Online Install Section ===

    def _create_offline_install_section(self):
        # === Offline Install Section ===
        self._create_section_label(self.app_translator.translate("pages.installer.offline_install"))

        # --- Install via DISM ---
        install_via_dism_frame = self._create_group_frame()
        install_via_dism_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.install_via_dism_card = self._create_actions_card(
            parent=install_via_dism_frame,
            title=self.app_translator.translate("pages.installer.install_via_dism"),
            description=self.app_translator.translate("pages.installer.install_via_dism_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_install_via_dism
        )

        self._create_separator(install_via_dism_frame)

        # - Install via DISM Options -
        self.install_via_dism_options_frame = ScrollableFrame(
            install_via_dism_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=147
        )
        self.install_via_dism_options_frame.pack(fill="x", padx=10, pady=5)

        self.install_image_var = tkinter.StringVar(value="online_image")

        # Image Type Radio Buttons (in a sub-frame)
        self.image_type_frame = customtkinter.CTkFrame(
            self.install_via_dism_options_frame,
            fg_color="transparent"
        )
        self.image_type_frame.grid(row=0, column=0, sticky="w", padx=(10, 0), pady=5)

        # Online Image
        self.online_image_radiobutton = customtkinter.CTkRadioButton(
            self.image_type_frame,
            text=self.app_translator.translate("pages.common.online_image"),
            variable=self.install_image_var,
            value="online_image",
            command=self._refresh_install_via_dism_state,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.online_image_radiobutton.pack(side="left", padx=(0, 5))

        # Offline Image
        self.offline_image_radiobutton = customtkinter.CTkRadioButton(
            self.image_type_frame,
            text=self.app_translator.translate("pages.common.offline_image"),
            variable=self.install_image_var,
            value="offline_image",
            command=self._refresh_install_via_dism_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.offline_image_radiobutton.pack(side="left")
        CTkToolTip(self.offline_image_radiobutton,
                   self.app_translator.translate("pages.common.offline_image_tooltip"),
                   font=(self.font_family, 12))
        
        # Offline Image Path Entry
        self.offline_image_path_entry = customtkinter.CTkEntry(
            self.install_via_dism_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.offline_image_path_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.offline_image_path_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        self.offline_image_path_entry.bind("<KeyRelease>", lambda _: self._refresh_install_via_dism_state())
        self._attach_content_menu(self.offline_image_path_entry, self._refresh_install_via_dism_state)

        # Offline Image Path Select Button
        self.offline_image_path_select_button = customtkinter.CTkButton(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_offline_image_path
        )
        self.offline_image_path_select_button.grid(row=0, column=3, sticky="w", padx=(0, 10), pady=5)

        # Application Package
        self.app_package_var = tkinter.BooleanVar(value=True)
        self.app_package_checkbox = customtkinter.CTkCheckBox(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.installer.app_package"),
            variable=self.app_package_var,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold"),
            command=self._refresh_install_via_dism_state
        )
        self.app_package_checkbox.grid(row=1, column=0, sticky="w", padx=(10, 0), pady=5)

        # Application Package Path Entry
        self.app_package_path_entry = customtkinter.CTkEntry(
            self.install_via_dism_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.app_package_path_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.app_package_path_entry.grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        self.app_package_path_entry.bind("<KeyRelease>", lambda _: self._refresh_install_via_dism_state())
        self._attach_content_menu(self.app_package_path_entry, self._refresh_install_via_dism_state)

        # Application Package Path Select Button
        self.app_package_path_select_button = customtkinter.CTkButton(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_app_package_path
        )
        self.app_package_path_select_button.grid(row=1, column=3, sticky="w", padx=(0, 10), pady=5)

        # License
        self.license_checkbox = customtkinter.CTkCheckBox(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.installer.license"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_install_via_dism_state
        )
        self.license_checkbox.grid(row=2, column=0, sticky="w", padx=(10, 0), pady=5)

        # License Path Entry
        self.license_path_entry = customtkinter.CTkEntry(
            self.install_via_dism_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.license_path_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.license_path_entry.grid(row=2, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        self._attach_content_menu(self.license_path_entry)

        # License Path Select Button
        self.license_path_select_button = customtkinter.CTkButton(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_license_path
        )
        self.license_path_select_button.grid(row=2, column=3, sticky="w", padx=(0, 10), pady=5)

        # Dependencies
        self.dependencies_checkbox = customtkinter.CTkCheckBox(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.installer.dependencies"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_install_via_dism_state
        )
        self.dependencies_checkbox.grid(row=3, column=0, sticky="w", padx=(10, 0), pady=5)

        # Dependencies Paths Entry
        self.dependencies_paths_entry = customtkinter.CTkEntry(
            self.install_via_dism_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.dependencies_paths_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.dependencies_paths_entry.grid(row=3, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        CTkToolTip(self.dependencies_paths_entry,
                   self.app_translator.translate("pages.installer.dependencies_paths_tooltip"),
                   font=(self.font_family, 12))
        self._attach_content_menu(self.dependencies_paths_entry)

        # Dependencies Paths Select Button
        self.dependencies_paths_select_button = customtkinter.CTkButton(
            self.install_via_dism_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_dependencies_paths
        )
        self.dependencies_paths_select_button.grid(row=3, column=3, sticky="w", padx=(0, 10), pady=5)

        # Apply Initial Toggle States
        self._refresh_install_via_dism_state()

        # --- Install via Windows PowerShell for Current User ---
        install_via_powershell_current_user_frame = self._create_group_frame()
        install_via_powershell_current_user_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.install_via_powershell_current_user_card = self._create_actions_card(
            parent=install_via_powershell_current_user_frame,
            title=self.app_translator.translate("pages.installer.install_via_powershell_current_user"),
            description=self.app_translator.translate("pages.installer.install_via_powershell_current_user_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_install_via_powershell
        )

        self._create_separator(install_via_powershell_current_user_frame)

        # - Install via Windows PowerShell Options -
        self.install_via_powershell_current_user_options_frame = ScrollableFrame(
            install_via_powershell_current_user_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=112
        )
        self.install_via_powershell_current_user_options_frame.pack(fill="x", padx=10, pady=5)

        # Force Quit
        self.powershell_force_quit_var = tkinter.BooleanVar(value=False)
        self.powershell_force_quit_checkbox = customtkinter.CTkCheckBox(
            self.install_via_powershell_current_user_options_frame,
            text=self.app_translator.translate("pages.installer.force_quit"),
            variable=self.powershell_force_quit_var,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.powershell_force_quit_checkbox.grid(row=0, column=0, sticky="w", padx=10, pady=5)
        CTkToolTip(self.powershell_force_quit_checkbox,
                   self.app_translator.translate("pages.installer.force_quit_tooltip"),
                   font=(self.font_family, 12))

        # Application Package
        self.powershell_app_package_var = tkinter.BooleanVar(value=True)
        self.powershell_app_package_checkbox = customtkinter.CTkCheckBox(
            self.install_via_powershell_current_user_options_frame,
            text=self.app_translator.translate("pages.installer.app_package"),
            variable=self.powershell_app_package_var,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold"),
            command=self._refresh_install_via_powershell_state
        )
        self.powershell_app_package_checkbox.grid(row=1, column=0, sticky="w", padx=(10, 0), pady=5)

        # Application Package Path Entry
        self.powershell_app_package_path_entry = customtkinter.CTkEntry(
            self.install_via_powershell_current_user_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.app_package_path_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.powershell_app_package_path_entry.grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        self.powershell_app_package_path_entry.bind(
            "<KeyRelease>", lambda _: self._refresh_install_via_powershell_state()
        )
        self._attach_content_menu(self.powershell_app_package_path_entry,
                                  self._refresh_install_via_powershell_state)

        # Application Package Path Select Button
        self.powershell_app_package_path_select_button = customtkinter.CTkButton(
            self.install_via_powershell_current_user_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_powershell_app_package_path
        )
        self.powershell_app_package_path_select_button.grid(row=1, column=3, sticky="w", padx=(0, 10), pady=5)

        # Dependencies
        self.powershell_dependencies_checkbox = customtkinter.CTkCheckBox(
            self.install_via_powershell_current_user_options_frame,
            text=self.app_translator.translate("pages.installer.dependencies"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_install_via_powershell_state
        )
        self.powershell_dependencies_checkbox.grid(row=2, column=0, sticky="w", padx=(10, 0), pady=5)

        # Dependencies Paths Entry
        self.powershell_dependencies_paths_entry = customtkinter.CTkEntry(
            self.install_via_powershell_current_user_options_frame,
            placeholder_text=self.app_translator.translate("pages.installer.dependencies_paths_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.powershell_dependencies_paths_entry.grid(row=2, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        CTkToolTip(self.powershell_dependencies_paths_entry,
                   self.app_translator.translate("pages.installer.dependencies_paths_tooltip"),
                   font=(self.font_family, 12))
        self._attach_content_menu(self.powershell_dependencies_paths_entry)

        # Dependencies Paths Select Button
        self.powershell_dependencies_paths_select_button = customtkinter.CTkButton(
            self.install_via_powershell_current_user_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_powershell_dependencies_paths
        )
        self.powershell_dependencies_paths_select_button.grid(row=2, column=3, sticky="w", padx=(0, 10), pady=5)

        # Apply Initial Toggle States
        self._refresh_install_via_powershell_state()

        # --- Reinstall via Windows PowerShell ---
        reinstall_via_powershell_frame = self._create_group_frame()
        reinstall_via_powershell_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.reinstall_via_powershell_card = self._create_actions_card(
            parent=reinstall_via_powershell_frame,
            title=self.app_translator.translate("pages.installer.reinstall_via_powershell"),
            description=self.app_translator.translate("pages.installer.reinstall_via_powershell_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_reinstall_via_powershell
        )

        self._create_separator(reinstall_via_powershell_frame)

        # - Reinstall via Windows PowerShell Options -
        self.reinstall_via_powershell_options_frame = ScrollableFrame(
            reinstall_via_powershell_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.reinstall_via_powershell_options_frame.pack(fill="x", padx=10, pady=5)

        self.reinstall_user_scope_var = tkinter.StringVar(value="current_user")

        # All Users
        self.reinstall_all_users_radiobutton = customtkinter.CTkRadioButton(
            self.reinstall_via_powershell_options_frame,
            text=self.app_translator.translate("pages.installer.all_users"),
            variable=self.reinstall_user_scope_var,
            value="all_users",
            command=self._toggle_reinstall_user_scope_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.reinstall_all_users_radiobutton.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # Current User
        self.reinstall_current_user_radiobutton = customtkinter.CTkRadioButton(
            self.reinstall_via_powershell_options_frame,
            text=self.app_translator.translate("pages.installer.current_user"),
            variable=self.reinstall_user_scope_var,
            value="current_user",
            command=self._toggle_reinstall_user_scope_state,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.reinstall_current_user_radiobutton.grid(row=0, column=1, sticky="w", padx=10, pady=5)

        self.reinstall_action_var = tkinter.StringVar(value="reset")

        # Reinstall
        self.reinstall_reinstall_radiobutton = customtkinter.CTkRadioButton(
            self.reinstall_via_powershell_options_frame,
            text=self.app_translator.translate("pages.installer.reinstall"),
            variable=self.reinstall_action_var,
            value="reinstall",
            command=self._toggle_reinstall_force_quit_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.reinstall_reinstall_radiobutton.grid(row=0, column=2, sticky="w", padx=10, pady=5)

        # Force Quit
        self.reinstall_force_quit_var = tkinter.BooleanVar(value=False)
        self.reinstall_force_quit_checkbox = customtkinter.CTkCheckBox(
            self.reinstall_via_powershell_options_frame,
            text=self.app_translator.translate("pages.installer.force_quit"),
            variable=self.reinstall_force_quit_var,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.reinstall_force_quit_checkbox.grid(row=0, column=3, sticky="w", padx=10, pady=5)
        CTkToolTip(self.reinstall_force_quit_checkbox,
                   self.app_translator.translate("pages.installer.force_quit_tooltip"),
                   font=(self.font_family, 12))

        # Reset
        self.reinstall_reset_radiobutton = customtkinter.CTkRadioButton(
            self.reinstall_via_powershell_options_frame,
            text=self.app_translator.translate("pages.installer.reset"),
            variable=self.reinstall_action_var,
            value="reset",
            command=self._toggle_reinstall_force_quit_state,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.reinstall_reset_radiobutton.grid(row=0, column=4, sticky="w", padx=10, pady=5)

        # Apply Initial Toggle States
        self._refresh_reinstall_via_powershell_state()
        # === End of Offline Install Section ===


    # ~~~ Features Functions ~~~
    # ~ Install via Microsoft Store ~
    def _refresh_install_via_msstore_state(self):
        # Microsoft Store installation is always available.
        self._set_card_state(self.install_via_msstore_card, "normal")

    def _run_install_via_msstore(self):
        worker = InstallViaMicrosoftStore(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            open_method=self.open_msstore_var.get(),
            run_on_ui_thread=self._run_on_ui_thread
        )

        self._run_operation(
            worker.execute,
            "pages.installer.install_via_msstore",
            on_completion=lambda: self._refresh_install_via_msstore_state()
        )
    # ~ End of Install via Microsoft Store ~

    # ~ Install Microsoft EdgeWebView2 Runtime ~
    def _refresh_install_webview2_state(self):
        is_via_edgeupdate = self.install_webview2_installer_var.get() == "via_edgeupdate"
        edgeupdate_available = InstallMicrosoftEdgeWebView2Runtime.is_edgeupdate_available()
        self.via_edgeupdate_radiobutton.configure(
            state="normal" if edgeupdate_available else "disabled"
        )

        # Silent Install is not applicable when installing via EdgeUpdate.
        if is_via_edgeupdate:
            self.silent_install_var.set(False)
            self.silent_install_checkbox.configure(state="disabled")
        else:
            self.silent_install_checkbox.configure(state="normal")

        if is_via_edgeupdate and not edgeupdate_available:
            self.logger.warning(
                "MicrosoftEdgeUpdate.exe is not available. "
                "Disabling 'Install via EdgeUpdate' option.")
            self._set_card_state(self.install_webview2_card, "disabled")
            return
        self._set_card_state(self.install_webview2_card, "normal")

    def _run_install_webview2(self):
        worker = InstallMicrosoftEdgeWebView2Runtime(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            installer_type=self.install_webview2_installer_var.get(),
            silent_install=self.silent_install_var.get()
        )

        self._run_operation(
            worker.execute,
            "pages.installer.install_webview2",
            on_completion=lambda: self._refresh_install_webview2_state()
        )
    # ~ End of Install Microsoft EdgeWebView2 Runtime ~

    # ~ Install via DISM ~
    def _select_offline_image_path(self):
        folder_path = tkinter.filedialog.askdirectory(
            title=self.app_translator.translate("pages.installer.select_offline_image_path")
        )
        if folder_path:
            self._set_entry_text(self.offline_image_path_entry, folder_path)
        self._refresh_install_via_dism_state()

    def _select_app_package_path(self):
        file_path = tkinter.filedialog.askopenfilename(
            title=self.app_translator.translate("pages.installer.select_app_package_path"),
            filetypes=[
                (self.app_translator.translate("pages.installer.app_package"),
                 "*.appx;*.appxbundle;*.msix;*.msixbundle"),
                (self.app_translator.translate("pages.common.all_files"), "*.*")
            ]
        )
        if file_path:
            self._set_entry_text(self.app_package_path_entry, file_path)
        self._refresh_install_via_dism_state()

    def _select_license_path(self):
        file_path = tkinter.filedialog.askopenfilename(
            title=self.app_translator.translate("pages.installer.select_license_path"),
            filetypes=[
                (self.app_translator.translate("pages.installer.license"), "*.xml"),
                (self.app_translator.translate("pages.common.all_files"), "*.*")
            ]
        )
        if file_path:
            self._set_entry_text(self.license_path_entry, file_path)
        self._refresh_install_via_dism_state()

    def _select_dependencies_paths(self):
        file_paths = tkinter.filedialog.askopenfilenames(
            title=self.app_translator.translate("pages.installer.select_dependencies_paths"),
            filetypes=[
                (self.app_translator.translate("pages.installer.dependencies"), "*.appx;*.msix"),
                (self.app_translator.translate("pages.common.all_files"), "*.*")
            ]
        )
        if file_paths:
            self._set_entry_text(self.dependencies_paths_entry, " | ".join(file_paths))
        self._refresh_install_via_dism_state()

    def _refresh_install_via_dism_options_state(self):
        self._set_entry_group_state(self.install_image_var.get() == "offline_image",
                                    self.offline_image_path_entry,
                                    self.offline_image_path_select_button)
        self._set_entry_group_state(self.app_package_var.get(),
                                    self.app_package_path_entry,
                                    self.app_package_path_select_button)
        self._set_entry_group_state(bool(self.license_checkbox.get()),
                                    self.license_path_entry,
                                    self.license_path_select_button)
        self._set_entry_group_state(bool(self.dependencies_checkbox.get()),
                                    self.dependencies_paths_entry,
                                    self.dependencies_paths_select_button)

    def _refresh_install_via_dism_card_state(self):
        if not AdvancedStartup.is_administrator():
            self._set_card_state(self.install_via_dism_card, "disabled")
            return
        if not OptionalChecks.check_windows_utilities_availability(target_utility=["Dism.exe"],
                                                                   suppress_complete_log=True):
            self.logger.warning("Dism.exe is not available. Disabling 'Install via DISM' option.")
            self._set_card_state(self.install_via_dism_card, "disabled")
            return
        if self.install_image_var.get() == "offline_image" and not self.offline_image_path_entry.get().strip():
            self._set_card_state(self.install_via_dism_card, "disabled")
            return
        if not self.app_package_var.get() or not self.app_package_path_entry.get().strip():
            self._set_card_state(self.install_via_dism_card, "disabled")
            return
        self._set_card_state(self.install_via_dism_card, "normal")

    def _refresh_install_via_dism_state(self):
        self._refresh_install_via_dism_options_state()
        self._refresh_install_via_dism_card_state()
    
    def _run_install_via_dism(self):
        worker = InstallViaDISM(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            image_type=self.install_image_var.get(),
            offline_image_path=self.offline_image_path_entry.get() if self.install_image_var.get() == "offline_image" else "",
            app_package_path=self.app_package_path_entry.get(),
            license_path=self.license_path_entry.get() if self.license_checkbox.get() else "",
            dependencies_paths=self.dependencies_paths_entry.get() if self.dependencies_checkbox.get() else ""
        )

        self._run_operation(
            worker.execute,
            "pages.installer.install_via_dism",
            on_completion=lambda: self._refresh_install_via_dism_state()
        )
    # ~ End of Install via DISM ~

    # ~ Install via Windows PowerShell for Current User ~
    def _select_powershell_app_package_path(self):
        file_path = tkinter.filedialog.askopenfilename(
            title=self.app_translator.translate("pages.installer.select_app_package_path"),
            filetypes=[
                (self.app_translator.translate("pages.installer.app_package"),
                 "*.appx;*.appxbundle;*.msix;*.msixbundle"),
                (self.app_translator.translate("pages.common.all_files"), "*.*")
            ]
        )
        if file_path:
            self._set_entry_text(self.powershell_app_package_path_entry, file_path)
        self._refresh_install_via_powershell_state()

    def _select_powershell_dependencies_paths(self):
        file_paths = tkinter.filedialog.askopenfilenames(
            title=self.app_translator.translate("pages.installer.select_dependencies_paths"),
            filetypes=[
                (self.app_translator.translate("pages.installer.dependencies"), "*.appx;*.msix"),
                (self.app_translator.translate("pages.common.all_files"), "*.*")
            ]
        )
        if file_paths:
            self._set_entry_text(self.powershell_dependencies_paths_entry, " | ".join(file_paths))
        self._refresh_install_via_powershell_state()

    def _refresh_install_via_powershell_state(self):
        # Options
        self._set_entry_group_state(self.powershell_app_package_var.get(),
                                    self.powershell_app_package_path_entry,
                                    self.powershell_app_package_path_select_button)
        self._set_entry_group_state(bool(self.powershell_dependencies_checkbox.get()),
                                    self.powershell_dependencies_paths_entry,
                                    self.powershell_dependencies_paths_select_button)

        # Card
        if not AdvancedStartup.is_administrator():
            self._set_card_state(self.install_via_powershell_current_user_card, "disabled")
            return
        if not OptionalChecks.check_windows_utilities_availability(target_utility=["powershell.exe"],
                                                                   suppress_complete_log=True):
            self.logger.warning(
                "powershell.exe is not available. Disabling 'Install via Windows PowerShell (Current User)' option.")
            self._set_card_state(self.install_via_powershell_current_user_card, "disabled")
            return
        if (not self.powershell_app_package_var.get()
                or not self.powershell_app_package_path_entry.get().strip()):
            self._set_card_state(self.install_via_powershell_current_user_card, "disabled")
            return
        self._set_card_state(self.install_via_powershell_current_user_card, "normal")

    def _run_install_via_powershell(self):
        worker = InstallViaPowerShellForCurrentUser(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            force_quit=self.powershell_force_quit_var.get(),
            app_package_path=self.powershell_app_package_path_entry.get(),
            dependencies_paths=self.powershell_dependencies_paths_entry.get()
            if self.powershell_dependencies_checkbox.get() else ""
        )

        self._run_operation(
            worker.execute,
            "pages.installer.install_via_powershell_current_user",
            on_completion=lambda: self._refresh_install_via_powershell_state()
        )
    # ~ End of Install via Windows PowerShell for Current User ~

    # ~ Reinstall via Windows PowerShell ~
    def _toggle_reinstall_user_scope_state(self):
        if self.reinstall_user_scope_var.get() == "all_users":
            self.reinstall_action_var.set("reinstall")
        self._refresh_reinstall_via_powershell_state()

    def _toggle_reinstall_force_quit_state(self):
        self._refresh_reinstall_via_powershell_state()

    def _refresh_reinstall_via_powershell_state(self):
        is_all_users = self.reinstall_user_scope_var.get() == "all_users"
        is_reinstall = self.reinstall_action_var.get() == "reinstall"

        # Options
        self.reinstall_reset_radiobutton.configure(
            state="disabled" if is_all_users else "normal")
        if is_reinstall:
            self.reinstall_force_quit_checkbox.configure(state="normal")
        else:
            self.reinstall_force_quit_var.set(False)
            self.reinstall_force_quit_checkbox.configure(state="disabled")

        # Card
        if not OptionalChecks.check_windows_utilities_availability(target_utility=["powershell.exe"],
                                                                   suppress_complete_log=True):
            self.logger.warning(
                "powershell.exe is not available. Disabling 'Reinstall via Windows PowerShell' option.")
            self._set_card_state(self.reinstall_via_powershell_card, "disabled")
            return
        if is_all_users and not AdvancedStartup.is_administrator():
            self.logger.warning(
                "Administrator privileges are required for the 'All Users' scope. "
                "Disabling 'Reinstall via Windows PowerShell' option.")
            self._set_card_state(self.reinstall_via_powershell_card, "disabled")
            return
        self._set_card_state(self.reinstall_via_powershell_card, "normal")

    def _run_reinstall_via_powershell(self):
        worker = ReinstallViaPowerShell(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            action=self.reinstall_action_var.get(),
            user_scope=self.reinstall_user_scope_var.get(),
            force_quit=self.reinstall_force_quit_var.get()
        )

        self._run_operation(
            worker.execute,
            "pages.installer.reinstall_via_powershell",
            on_completion=lambda: self._refresh_reinstall_via_powershell_state()
        )
    # ~ End of Reinstall via Windows PowerShell ~

    # ~ Operation Completion Hook ~
    def _on_operation_completed(self):
        # Refresh the state of Microsoft PC Manager version display on the Home page.
        if self.on_mspcm_version_changed:
            self.on_mspcm_version_changed()
    # ~ End of Operation Completion Hook ~
