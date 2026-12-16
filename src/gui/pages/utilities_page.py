import hashlib
import queue
import threading
import time
import tkinter

import customtkinter
from CTkToolTip import CTkToolTip

from core import (
    AdvancedStartup,
    AppSettings,
    GetMSPCMVersion,
    OptionalChecks,
    PrerequisiteChecks
)
from gui.components import (
    BaseWidgets,
    ScrollableFrame,
    task_coordinator
)
from .base_page_frame import BaseFuncPageFrame
from modules.utilities import (
    ComputeFilesHashes,
    GetDependenciesVersion,
    OpenDeveloperSettings,
    OpenMSPCMDoc,
    RepairEdgeWebView2Installation,
    RestartServices,
    SwitchRegions,
    ViewInstalledSecurityProducts
)


def _normalized_hash_algo_name(algo_name):
    return algo_name.upper().replace("-", "").replace("_", "")


class UtilitiesPage(BaseFuncPageFrame, BaseWidgets):
    def __init__(self, parent, app_translator, font_family):
        super().__init__(
            parent=parent,
            app_translator=app_translator,
            font_family=font_family,
            page_title_key="pages.navigation.utilities",
            events_textbox_wrap="none"
        )

        # Create a Thread-Safe Queue for Microsoft PC Manager Version Results.
        self.result_queue = queue.Queue()
        self._queue_loop_job = None
        self._mspcm_version_thread = None
        self.logger.debug("Initialized result_queue for Microsoft PC Manager versions.")

        # Build UI Sections
        self._create_file_management_section()
        self._create_open_to_section()
        self._create_maintenance_management_section()

        # Operation cards protected by the global operation lock.
        self._operation_cards = [
            (self.compute_files_hashes_card, self._refresh_compute_hashes_card_state),
            # Opening a webpage is not protected by the global operation lock,
            # as it is not a long-running operation and does not produce output to events_textbox.
            (self.get_dependencies_versions_card, self._refresh_get_dependencies_card_state),
            (self.repair_edge_webview_2_installation_card, self._refresh_webview2_repair_state),
            (self.restart_services_card, self._refresh_restart_services_card_state),
            (self.switch_regions_card, self._refresh_switch_regions_card_state),
            (self.view_installed_security_products_card, self._refresh_view_security_products_state),
        ]
        self._register_operation_cards()

    def _create_file_management_section(self):
        # === File Management ===
        self._create_section_label(self.app_translator.translate("pages.utilities.file_management"))

        file_management_frame = self._create_group_frame()

        # --- Compute Files Hashes ---
        self.compute_files_hashes_card = self._create_actions_card(
            file_management_frame,
            title=self.app_translator.translate("pages.utilities.compute_files_hashes"),
            description=self.app_translator.translate("pages.utilities.compute_files_hashes_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_compute_hashes
        )

        self._create_separator(file_management_frame)

        self.hash_algos = {
            "md5": "MD5",
            "sha1": "SHA1",
            "sha224": "SHA224",
            "sha256": "SHA256",
            "sha384": "SHA384",
            "sha512": "SHA512",
            "sha3_224": "SHA3-224",
            "sha3_256": "SHA3-256",
            "sha3_384": "SHA3-384",
            "sha3_512": "SHA3-512",
            "shake_128": "SHAKE128",
            "shake_256": "SHAKE256",
            "blake2b": "BLAKE2b",
            "blake2s": "BLAKE2s"
        }
        self.hash_algo_tooltips = {
            "shake_128": "pages.utilities.shake_128_tooltip",
            "shake_256": "pages.utilities.shake_256_tooltip",
            "blake2b": "pages.utilities.blake2b_tooltip",
            "blake2s": "pages.utilities.blake2s_tooltip"
        }
        self.hash_algo_family_rows = (
            # MD5, SHA1, SHA2 Family
            ("md5", "sha1", "sha224", "sha256", "sha384", "sha512"),
            # SHA3 Family
            ("sha3_224", "sha3_256", "sha3_384", "sha3_512", "shake_128", "shake_256"),
            # BLAKE2 Family
            ("blake2b", "blake2s"),
        )

        hash_algo_rows = [
            [(hash_algo_key, self.hash_algos[hash_algo_key]) for hash_algo_key in family_row]
            for family_row in self.hash_algo_family_rows
        ]

        # Algorithms that are actually available in the current interpreter but not within
        # the family are listed on a separate line, with names unified in uppercase.
        listed_hash_algo_names = {
            _normalized_hash_algo_name(hash_algo_key)
            for family_row in self.hash_algo_family_rows
            for hash_algo_key in family_row
        }
        extra_hash_algos = []
        for hash_algo_key in sorted(hashlib.algorithms_available):
            normalized_name = _normalized_hash_algo_name(hash_algo_key)
            if normalized_name in listed_hash_algo_names:
                continue
            listed_hash_algo_names.add(normalized_name)
            extra_hash_algos.append((hash_algo_key, hash_algo_key.upper()))
        if extra_hash_algos:
            hash_algo_rows.append(extra_hash_algos)

        # Disable family algorithms unsupported by the backend, e.g. OpenSSL without MD5.
        # Match by normalized names because the same algorithm may be spelled differently.
        available_hash_algo_names = {
            _normalized_hash_algo_name(hash_algo_key)
            for hash_algo_key in hashlib.algorithms_available
        }

        # Pass the algorithm name into the module to avoid different naming conventions.
        self.hash_algo_display_names = {
            hash_algo_key: hash_algo_name
            for hash_algo_row in hash_algo_rows
            for hash_algo_key, hash_algo_name in hash_algo_row
        }

        # - Hash Algorithm Checkboxes -
        # Line height convention: first line 42, each additional line + 35 in height.
        self.hash_checkboxes_frame = ScrollableFrame(
            file_management_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42 + 35 * len(hash_algo_rows)
        )
        self.hash_checkboxes_frame.pack(fill="x", padx=10, pady=5)

        self.select_all_checkbox = customtkinter.CTkCheckBox(
            self.hash_checkboxes_frame,
            text=self.app_translator.translate("pages.common.select_all"),
            command=self._toggle_select_all,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.select_all_checkbox.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        self.uppercase_all_results = customtkinter.CTkCheckBox(
            self.hash_checkboxes_frame,
            text=self.app_translator.translate("pages.utilities.uppercase_all_results"),
            command=None,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.uppercase_all_results.grid(row=0, column=1, sticky="w", padx=10, pady=5)

        self.hash_checkbox_widgets = {}

        for row_index, hash_algo_row in enumerate(hash_algo_rows, start=1):
            for column_index, (algo_key, algo_name) in enumerate(hash_algo_row):
                cb = customtkinter.CTkCheckBox(
                    self.hash_checkboxes_frame,
                    text=algo_name,
                    command=self._refresh_compute_hashes_state,
                    font=customtkinter.CTkFont(family=self.font_family)
                )
                cb.grid(row=row_index, column=column_index, sticky="w", padx=10, pady=5)
                self.hash_checkbox_widgets[algo_key] = cb

                if _normalized_hash_algo_name(algo_key) not in available_hash_algo_names:
                    cb.configure(state="disabled")
                    self.logger.debug(
                        f"Hash algorithm '{algo_key}' is not in hashlib.algorithms_available. Disabling checkbox."
                    )

                if algo_key in self.hash_algo_tooltips:
                    CTkToolTip(cb, message=self.app_translator.translate(self.hash_algo_tooltips[algo_key]),
                               font=(self.font_family, 12))

        if not any(
                cb.cget("state") == "normal" for cb in self.hash_checkbox_widgets.values()
        ):
            self.select_all_checkbox.configure(state="disabled")
            self.logger.warning("No hash algorithms are available, disabled the Select All checkbox.")

        # Apply Initial State
        self._refresh_compute_hashes_state()
        # === End of File Management ===

    def _create_open_to_section(self):
        # === Open To ===
        self._create_section_label(self.app_translator.translate("pages.utilities.open_to"))

        open_to_frame = self._create_group_frame()

        # --- Open Developer Settings ---
        self.open_developer_settings_card = self._create_actions_card(
            open_to_frame,
            title=self.app_translator.translate("pages.utilities.open_developer_settings"),
            description=self.app_translator.translate("pages.utilities.open_developer_settings_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=lambda: OpenDeveloperSettings.open_developer_settings(
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator
            ),
            state="normal"
        )

        # --- Separator ---
        self._create_separator(open_to_frame)

        # --- Open Microsoft PC Manager Documentation ---
        self.open_mspcm_doc_card = self._create_actions_card(
            open_to_frame,
            title=self.app_translator.translate("pages.utilities.open_mspcm_doc"),
            description=self.app_translator.translate("pages.utilities.open_mspcm_doc_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=lambda: OpenMSPCMDoc.open_mspcm_doc(
                logger=self.logger,
                log_file_path=self.log_file_path,
                app_translator=self.app_translator
            ),
            state="normal"
        )
        # === End of Open To ===

    def _create_maintenance_management_section(self):
        # === Maintenance Management ===
        self._create_section_label(self.app_translator.translate("pages.utilities.maintenance_management"))

        # --- Get Dependencies Versions ---
        get_dependencies_versions_frame = self._create_group_frame()
        get_dependencies_versions_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.get_dependencies_versions_card = self._create_actions_card(
            get_dependencies_versions_frame,
            title=self.app_translator.translate("pages.utilities.get_dependencies_versions"),
            description=self.app_translator.translate("pages.utilities.get_dependencies_versions_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_get_dependencies_versions
        )

        self._create_separator(get_dependencies_versions_frame)

        # - Dependencies Types Checkboxes -
        self.dependencies_types_frame = ScrollableFrame(
            get_dependencies_versions_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.dependencies_types_frame.pack(fill="x", padx=10, pady=5)

        # System WebView2
        self.checkbox_system_webview2 = customtkinter.CTkCheckBox(
            self.dependencies_types_frame,
            text=self.app_translator.translate("pages.utilities.system_webview2"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_get_dependencies_card_state
        )
        self.checkbox_system_webview2.grid(row=0, column=0, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_system_webview2, message=fr"%SystemRoot%\System32\Microsoft-Edge-WebView",
                   font=(self.font_family, 12))

        # Global WebView2
        self.checkbox_global_webview2 = customtkinter.CTkCheckBox(
            self.dependencies_types_frame,
            text=self.app_translator.translate("pages.utilities.global_webview2"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_get_dependencies_card_state
        )
        self.checkbox_global_webview2.grid(row=0, column=1, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_global_webview2, message=fr"%ProgramFiles(x86)%\Microsoft\EdgeWebView",
                   font=(self.font_family, 12))

        # User WebView2
        self.checkbox_user_webview2 = customtkinter.CTkCheckBox(
            self.dependencies_types_frame,
            text=self.app_translator.translate("pages.utilities.user_webview2"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_get_dependencies_card_state
        )
        self.checkbox_user_webview2.grid(row=0, column=2, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_user_webview2, message=fr"%LocalAppData%\Microsoft\EdgeWebView",
                   font=(self.font_family, 12))

        # Windows App Runtime
        self.checkbox_windows_app_runtime = customtkinter.CTkCheckBox(
            self.dependencies_types_frame,
            text=self.app_translator.translate("pages.utilities.windows_app_runtime"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_get_dependencies_card_state
        )
        self.checkbox_windows_app_runtime.grid(row=0, column=3, sticky="w", padx=10, pady=5)

        # Checkbox Configuration
        if not OptionalChecks.check_windows_utilities_availability(target_utility=["powershell.exe"],
                                                                   suppress_complete_log=True):
            self.checkbox_windows_app_runtime.configure(state="disabled")
            self.logger.warning("powershell.exe is not available. Disabling 'Windows App Runtime Dependency Check' Checkbox.")

        # Apply Initial State
        self._refresh_get_dependencies_card_state()

        # --- Repair Microsoft Edge WebView2 Installation ---
        repair_edge_webview_2_installation_frame = self._create_group_frame()
        repair_edge_webview_2_installation_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.repair_edge_webview_2_installation_card = self._create_actions_card(
            repair_edge_webview_2_installation_frame,
            title=self.app_translator.translate("pages.utilities.repair_edge_webview_2_installation"),
            description=self.app_translator.translate("pages.utilities.repair_edge_webview_2_installation_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_repair_edge_webview2_installation
        )

        self._create_separator(repair_edge_webview_2_installation_frame)

        # - Microsoft Edge WebView2 Repair Options -
        self.webview2_repair_options_frame = ScrollableFrame(
            repair_edge_webview_2_installation_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=77
        )
        self.webview2_repair_options_frame.pack(fill="x", padx=10, pady=5)

        # Select All
        self.checkbox_webview2_select_all = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.common.select_all"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._on_webview2_select_all_change
        )
        self.checkbox_webview2_select_all.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # End Related Processes
        self.checkbox_end_related_processes = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.utilities.end_related_processes"),
            font=customtkinter.CTkFont(family=self.font_family, weight="bold"),
            command=self._refresh_webview2_repair_state
        )
        self.checkbox_end_related_processes.grid(row=0, column=1, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_end_related_processes,
                   message=self.app_translator.translate("pages.utilities.end_related_processes_tooltip"),
                   font=(self.font_family, 12))

        # Restore IFEO Registry
        self.checkbox_restore_ifeo_registry = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.utilities.restore_ifeo_registry"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_webview2_repair_state
        )
        self.checkbox_restore_ifeo_registry.grid(row=1, column=0, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_restore_ifeo_registry,
                   message=self.app_translator.translate("pages.utilities.restore_ifeo_registry_tooltip"),
                   font=(self.font_family, 12))

        # Remove EdgeUpdate Registry
        self.checkbox_remove_edgeupdate_registry = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.utilities.remove_edgeupdate_registry"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_webview2_repair_state
        )
        self.checkbox_remove_edgeupdate_registry.grid(row=1, column=1, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_remove_edgeupdate_registry,
                   message=r"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate",
                   font=(self.font_family, 12))

        # Remove WebView2 Directory
        self.checkbox_remove_webview2_dir = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.utilities.remove_webview2_dir"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_webview2_repair_state
        )
        self.checkbox_remove_webview2_dir.grid(row=1, column=2, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_remove_webview2_dir, message=fr"%ProgramFiles(x86)%\Microsoft\EdgeWebView",
                   font=(self.font_family, 12))

        # Remove Edge Components Directory
        self.checkbox_remove_edge_components_dir = customtkinter.CTkCheckBox(
            self.webview2_repair_options_frame,
            text=self.app_translator.translate("pages.utilities.remove_edge_components_dir"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_webview2_repair_state
        )
        self.checkbox_remove_edge_components_dir.grid(row=1, column=3, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_remove_edge_components_dir, message=fr"%ProgramFiles(x86)%\Microsoft",
                   font=(self.font_family, 12))

        # Apply Initial State
        self._init_webview2_repair_environment()
        self._refresh_webview2_repair_state()

        # --- Restart Services ---
        restart_services_frame = self._create_group_frame()
        restart_services_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.restart_services_card = self._create_actions_card(
            restart_services_frame,
            title=self.app_translator.translate("pages.utilities.restart_services"),
            description=self.app_translator.translate("pages.utilities.restart_services_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_restart_services
        )

        self._create_separator(restart_services_frame)

        # - Microsoft PC Manager Services Checkboxes -
        self.mspcm_services_checkboxes_frame = ScrollableFrame(
            restart_services_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.mspcm_services_checkboxes_frame.pack(fill="x", padx=10, pady=5)

        # PCManager Service Store
        self.checkbox_stable_version = customtkinter.CTkCheckBox(
            self.mspcm_services_checkboxes_frame,
            text=self.app_translator.translate("pages.utilities.stable_version"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_restart_services_card_state
        )
        self.checkbox_stable_version.grid(row=0, column=0, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_stable_version, message="Microsoft.MicrosoftPCManager_8wekyb3d8bbwe",
                   font=(self.font_family, 12))

        # PCManager Service
        self.checkbox_beta_version = customtkinter.CTkCheckBox(
            self.mspcm_services_checkboxes_frame,
            text=self.app_translator.translate("pages.utilities.beta_version"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_restart_services_card_state
        )
        self.checkbox_beta_version.grid(row=0, column=1, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_beta_version,
                   message=self.app_translator.translate("pages.utilities.beta_version_tooltip"),
                   font=(self.font_family, 12))

        # PC Manager Service
        self.checkbox_store_beta_version = customtkinter.CTkCheckBox(
            self.mspcm_services_checkboxes_frame,
            text=self.app_translator.translate("pages.utilities.store_beta_version"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_restart_services_card_state
        )
        self.checkbox_store_beta_version.grid(row=0, column=2, sticky="w", padx=10, pady=5)
        CTkToolTip(self.checkbox_store_beta_version, message="Microsoft.PCManager_8wekyb3d8bbwe",
                   font=(self.font_family, 12))

        # Checkbox Configuration (Async to Avoid Blocking UI Refresh)
        self.checkbox_stable_version.configure(state="disabled")
        self.checkbox_store_beta_version.configure(state="disabled")
        self.checkbox_beta_version.configure(state="disabled")
        self._load_mspcm_versions_async()
        
        # Apply Initial State
        self._refresh_restart_services_card_state()

        # --- Switch Regions ---
        switch_regions_frame = self._create_group_frame()
        switch_regions_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.switch_regions_card = self._create_actions_card(
            switch_regions_frame,
            title=self.app_translator.translate("pages.utilities.switch_regions"),
            description=self.app_translator.translate("pages.utilities.switch_regions_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_switch_regions
        )

        self._create_separator(switch_regions_frame)

        # - Microsoft PC Manager Version Radio Button -
        self.mspcm_version_radiobutton_frame = ScrollableFrame(switch_regions_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=77
        )
        self.mspcm_version_radiobutton_frame.pack(fill="x", padx=10, pady=5)

        self.mspcm_version_var = tkinter.StringVar(value="at_least_v3_14_0_0")

        # Each radiobutton occupies its own line independently. Their spacing cannot be adjusted
        # using the wide input box below and must be controlled individually at the layout level.
        self.mspcm_version_radiobutton_row = customtkinter.CTkFrame(
            self.mspcm_version_radiobutton_frame,
            fg_color="transparent"
        )
        self.mspcm_version_radiobutton_row.grid(row=0, column=0, columnspan=2, sticky="w")

        # ≥ 3.14.0.0
        self.radiobutton_at_least_v3_14_0_0 = customtkinter.CTkRadioButton(
            self.mspcm_version_radiobutton_row,
            text=self.app_translator.translate("pages.utilities.at_least_v3_14_0_0"),
            variable=self.mspcm_version_var,
            value="at_least_v3_14_0_0",
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_switch_regions_card_state
        )
        self.radiobutton_at_least_v3_14_0_0.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # < 3.14.0.0
        self.radiobutton_lower_than_v3_14_0_0 = customtkinter.CTkRadioButton(
            self.mspcm_version_radiobutton_row,
            text=self.app_translator.translate("pages.utilities.lower_than_v3_14_0_0"),
            variable=self.mspcm_version_var,
            value="lower_than_v3_14_0_0",
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_switch_regions_card_state
        )
        self.radiobutton_lower_than_v3_14_0_0.grid(row=0, column=1, sticky="w", padx=10, pady=5)

        # - Region Code Entry (< 3.14.0.0) -
        self.region_code_entry = customtkinter.CTkEntry(
            self.mspcm_version_radiobutton_frame,
            placeholder_text=self.app_translator.translate("pages.utilities.region_code_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.region_code_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=5)
        self.region_code_entry.bind("<KeyRelease>", lambda _: self._refresh_switch_regions_card_state())
        self._attach_content_menu(self.region_code_entry, self._refresh_switch_regions_card_state)

        # Due to the limitation of ScrollableFrame only expanding content vertically, the entry cannot directly
        # fill the visible width through sticky and needs its width to be controlled separately in the layout.
        self.mspcm_version_radiobutton_frame._parent_canvas.bind(
            "<Configure>",
            self._sync_region_code_entry_width,
            add="+"
        )

        # Apply Initial State
        self._refresh_switch_regions_card_state()

        # --- View Installed Security Products ---
        view_installed_security_products_frame = self._create_group_frame()
        self.view_installed_security_products_card = self._create_actions_card(
            view_installed_security_products_frame,
            title=self.app_translator.translate("pages.utilities.view_installed_security_products"),
            description=self.app_translator.translate("pages.utilities.view_installed_security_products_description"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_view_installed_security_products
        )

        self._create_separator(view_installed_security_products_frame)

        # - Security Products Types Checkboxes -
        self.security_products_types_frame = ScrollableFrame(
            view_installed_security_products_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=77
        )
        self.security_products_types_frame.pack(fill="x", padx=10, pady=5)

        # Output as Raw Data
        self.output_as_raw_data_checkbox = customtkinter.CTkCheckBox(
            self.security_products_types_frame,
            text=self.app_translator.translate("pages.utilities.output_as_raw_data"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._on_output_raw_data_checkbox_change
        )
        self.output_as_raw_data_checkbox.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # Antivirus
        self.checkbox_antivirus_product = customtkinter.CTkCheckBox(
            self.security_products_types_frame,
            text=self.app_translator.translate("pages.utilities.antivirus_product"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_view_security_products_state
        )
        self.checkbox_antivirus_product.grid(row=1, column=0, sticky="w", padx=10, pady=5)

        # Antispyware
        self.checkbox_antispyware_product = customtkinter.CTkCheckBox(
            self.security_products_types_frame,
            text=self.app_translator.translate("pages.utilities.antispyware_product"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_view_security_products_state
        )
        self.checkbox_antispyware_product.grid(row=1, column=1, sticky="w", padx=10, pady=5)

        # Firewall
        self.checkbox_firewall_product = customtkinter.CTkCheckBox(
            self.security_products_types_frame,
            text=self.app_translator.translate("pages.utilities.firewall_product"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._refresh_view_security_products_state
        )
        self.checkbox_firewall_product.grid(row=1, column=2, sticky="w", padx=10, pady=5)

        # Apply Initial State
        self._refresh_view_security_products_state()
        # === End of Maintenance Management ===


    # ~~~ Features Functions ~~~
    # ~ Compute Files Hashes ~
    def _refresh_compute_hashes_options_state(self):
        enabled_checkboxes = [
            cb for cb in self.hash_checkbox_widgets.values() if cb.cget("state") == "normal"
        ]
        if enabled_checkboxes and all(cb.get() == 1 for cb in enabled_checkboxes):
            self.select_all_checkbox.select()
        else:
            self.select_all_checkbox.deselect()

    def _refresh_compute_hashes_card_state(self):
        if any(
            cb.get() == 1 and cb.cget("state") == "normal"
            for cb in self.hash_checkbox_widgets.values()
        ):
            self._set_card_state(self.compute_files_hashes_card, "normal")
        else:
            self._set_card_state(self.compute_files_hashes_card, "disabled")

    def _refresh_compute_hashes_state(self):
        self._refresh_compute_hashes_options_state()
        self._refresh_compute_hashes_card_state()

    def _toggle_select_all(self):
        state = self.select_all_checkbox.get()
        for cb in self.hash_checkbox_widgets.values():
            if cb.cget("state") != "normal":
                continue
            cb.select() if state else cb.deselect()
        self._refresh_compute_hashes_state()

    def _run_compute_hashes(self):
        # The file selection dialog pops up before acquiring the global lock.
        # Disable the card first to avoid multiple dialogs being opened by repeated clicks.
        self.compute_files_hashes_card.configure(state="disabled")
        self.update_idletasks()

        worker = ComputeFilesHashes(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_algos=[
                k for k, v in self.hash_checkbox_widgets.items()
                if v.get() == 1 and v.cget("state") == "normal"
            ],
            algo_display_names=self.hash_algo_display_names,
            uppercase_results=self.uppercase_all_results.get() == 1
        )

        files = worker.select_files()
        if not files:
            self._refresh_compute_hashes_card_state()
            return

        self._run_operation(
            lambda: worker.execute(files),
            "pages.utilities.compute_files_hashes",
            on_completion=self._refresh_compute_hashes_card_state
        )
    # ~ End of Compute Files Hashes ~

    # ~ Get Dependencies Versions ~
    def _refresh_get_dependencies_card_state(self):
        if (
            self.checkbox_system_webview2.get() == 1 or
            self.checkbox_global_webview2.get() == 1 or
            self.checkbox_user_webview2.get() == 1 or
            self.checkbox_windows_app_runtime.get() == 1
        ):
            self._set_card_state(self.get_dependencies_versions_card, "normal")
        else:
            self._set_card_state(self.get_dependencies_versions_card, "disabled")

    def _run_get_dependencies_versions(self):
        selected_dependencies = []
        if self.checkbox_system_webview2.get() == 1:
            selected_dependencies.append("system_webview2")
        if self.checkbox_global_webview2.get() == 1:
            selected_dependencies.append("global_webview2")
        if self.checkbox_user_webview2.get() == 1:
            selected_dependencies.append("user_webview2")
        if self.checkbox_windows_app_runtime.get() == 1:
            selected_dependencies.append("windows_app_runtime")

        worker = GetDependenciesVersion(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_dependencies=selected_dependencies
        )

        self._run_operation(
            worker.execute,
            "pages.utilities.get_dependencies_versions",
            on_completion=self._refresh_get_dependencies_card_state
        )
    # ~ End of Get Dependencies Versions ~

    # ~ Repair Microsoft Edge WebView2 Installation ~
    def _refresh_webview2_select_all_state(self):
        targets = [
            self.checkbox_restore_ifeo_registry,
            self.checkbox_remove_edgeupdate_registry,
            self.checkbox_remove_webview2_dir,
            self.checkbox_remove_edge_components_dir
        ]
        enabled_targets = [cb for cb in targets if cb.cget("state") != "disabled"]

        if not enabled_targets:
            self.checkbox_webview2_select_all.deselect()
            return

        if all(cb.get() == 1 for cb in enabled_targets):
            self.checkbox_webview2_select_all.select()
        else:
            self.checkbox_webview2_select_all.deselect()

    def _init_webview2_repair_environment(self):
        is_admin = AdvancedStartup.is_administrator()
        take_ownership = AppSettings.is_take_ownership_enabled()

        reg_ok = (not take_ownership) or OptionalChecks.check_windows_utilities_availability(
            target_utility=["reg.exe"], suppress_complete_log=True)
        cmd_ps_ok = (not take_ownership) or OptionalChecks.check_windows_utilities_availability(
            target_utility=["cmd.exe", "powershell.exe"], suppress_complete_log=True)
        taskkill_ok = (not take_ownership) or OptionalChecks.check_windows_utilities_availability(
            target_utility=["taskkill.exe"], suppress_complete_log=True)

        if take_ownership and not reg_ok:
            self.logger.warning("reg.exe is not available. Disabling registry repair checkboxes.")
        if take_ownership and not cmd_ps_ok:
            self.logger.warning(
                "cmd.exe or powershell.exe is not available. Disabling WebView2 Directory Removal Checkbox.")
            self.logger.warning(
                "cmd.exe or powershell.exe is not available. Disabling Edge Components Directory Removal Checkbox.")
        if take_ownership and not taskkill_ok:
            self.logger.warning("taskkill.exe is not available. Disabling End Related Processes Checkbox.")

        self._webview2_repair_env = {
            "select_all": is_admin,
            "restore_ifeo": is_admin and reg_ok,
            "remove_edgeupdate": is_admin and reg_ok,
            "remove_webview2_dir": is_admin and cmd_ps_ok,
            "remove_edge_components": is_admin and cmd_ps_ok,
            "end_related_processes": is_admin and taskkill_ok,
        }

    @staticmethod
    def _set_webview2_repair_option_state(checkbox, available):
        if available:
            checkbox.configure(state="normal")
        else:
            checkbox.deselect()
            checkbox.configure(state="disabled")

    def _refresh_webview2_repair_options_state(self):
        env = self._webview2_repair_env

        remove_components = self.checkbox_remove_edge_components_dir.get() == 1
        remove_webview2_dir = self.checkbox_remove_webview2_dir.get() == 1

        # Removing the Edge components directory also covers the WebView2 directory,
        # so selecting "Remove WebView2 Directory" separately is not required.
        self._set_webview2_repair_option_state(
            self.checkbox_remove_webview2_dir,
            env["remove_webview2_dir"] and not remove_components)

        self._set_webview2_repair_option_state(self.checkbox_webview2_select_all, env["select_all"])
        self._set_webview2_repair_option_state(self.checkbox_restore_ifeo_registry, env["restore_ifeo"])
        self._set_webview2_repair_option_state(self.checkbox_remove_edgeupdate_registry, env["remove_edgeupdate"])
        self._set_webview2_repair_option_state(self.checkbox_remove_edge_components_dir, env["remove_edge_components"])

        # "End Related Processes" is only available when a directory removal
        # (WebView2 directory or Edge components directory) is selected.
        self._set_webview2_repair_option_state(
            self.checkbox_end_related_processes,
            env["end_related_processes"] and (remove_webview2_dir or remove_components))

        self._refresh_webview2_select_all_state()

    def _refresh_webview2_repair_card_state(self):
        if any(cb.get() == 1 for cb in (
                self.checkbox_restore_ifeo_registry,
                self.checkbox_remove_edgeupdate_registry,
                self.checkbox_remove_webview2_dir,
                self.checkbox_remove_edge_components_dir,
                self.checkbox_end_related_processes)):
            self._set_card_state(self.repair_edge_webview_2_installation_card, "normal")
        else:
            self._set_card_state(self.repair_edge_webview_2_installation_card, "disabled")

    def _refresh_webview2_repair_state(self):
        self._refresh_webview2_repair_options_state()
        self._refresh_webview2_repair_card_state()

    def _on_webview2_select_all_change(self):
        state = self.checkbox_webview2_select_all.get() == 1
        targets = [
            self.checkbox_restore_ifeo_registry,
            self.checkbox_remove_edgeupdate_registry,
            self.checkbox_remove_webview2_dir,
            self.checkbox_remove_edge_components_dir
        ]

        for cb in targets:
            if cb.cget("state") == "disabled":
                continue
            cb.select() if state else cb.deselect()

        self._refresh_webview2_repair_state()

    def _run_repair_edge_webview2_installation(self):
        selected_edge_webview2_repair_options = {
            "restore_ifeo_registry": self.checkbox_restore_ifeo_registry.get() == 1,
            "remove_edgeupdate_registry": self.checkbox_remove_edgeupdate_registry.get() == 1,
            "remove_webview2_dir": self.checkbox_remove_webview2_dir.get() == 1,
            "remove_edge_components_dir": self.checkbox_remove_edge_components_dir.get() == 1,
            "end_related_processes": self.checkbox_end_related_processes.get() == 1
        }

        worker = RepairEdgeWebView2Installation(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_edge_webview2_repair_options=selected_edge_webview2_repair_options,
            run_on_ui_thread=self._run_on_ui_thread
        )

        self._run_operation(
            worker.execute,
            "pages.utilities.repair_edge_webview_2_installation",
            on_completion=self._refresh_webview2_repair_state
        )
    # ~ End of Repair Microsoft Edge WebView2 Installation ~

    # ~ Restart Services ~
    def _load_mspcm_versions_async(self):
        self.logger.debug("UtilitiesPage start async Microsoft PC Manager versions fetch.")
        # Skip when a previous background fetch is still running.
        if self._mspcm_version_thread is not None and self._mspcm_version_thread.is_alive():
            return

        self._mspcm_version_thread = threading.Thread(
            target=self._fetch_mspcm_versions,
            name="fetch-mspcm-versions",
            daemon=True,
        )
        self._mspcm_version_thread.start()

        # Start the main-thread queue loop only once.
        if self._queue_loop_job is None:
            self._check_queue_loop()

    def _fetch_mspcm_versions(self):
        self.logger.debug("UtilitiesPage fetching Microsoft PC Manager versions in background thread.")
        start_fetch_mspcm_time = time.perf_counter()
        try:
            mspcm_version = GetMSPCMVersion.get_microsoft_pc_manager_version()
            mspcm_beta_version = GetMSPCMVersion.get_microsoft_pc_manager_beta_version()
            elapsed = time.perf_counter() - start_fetch_mspcm_time
            self.logger.debug(
                f"UtilitiesPage Fetch Microsoft PC Manager Versions Complete: Stable: {mspcm_version}, Beta: {mspcm_beta_version}"
            )
            self.logger.info(
                f"UtilitiesPage Fetch Microsoft PC Manager versions in: {elapsed:.5f} s"
            )
            self.result_queue.put((mspcm_version, mspcm_beta_version))
        except Exception as e:
            self.logger.error(f"UtilitiesPage Failed to Fetch Microsoft PC Manager Version: {e}")
            self.result_queue.put((None, None))

    def _apply_mspcm_versions(self, mspcm_version, mspcm_beta_version):
        self.logger.debug("UtilitiesPage apply Microsoft PC Manager versions to UI.")
        if not self.winfo_exists():
            return

        if mspcm_version:
            self.checkbox_stable_version.configure(state="normal")
            self.checkbox_store_beta_version.configure(state="normal")
        else:
            self.checkbox_stable_version.configure(state="disabled")
            self.checkbox_store_beta_version.configure(state="disabled")

        if mspcm_beta_version:
            self.checkbox_beta_version.configure(state="normal")
        else:
            self.checkbox_beta_version.configure(state="disabled")

    def _check_queue_loop(self):
        if not self.winfo_exists():
            return

        try:
            # Try to get data from the queue (non-blocking).
            while True:
                mspcm_version, mspcm_beta_version = self.result_queue.get_nowait()
                self._apply_mspcm_versions(mspcm_version, mspcm_beta_version)
        except queue.Empty:
            pass
        finally:
            # Every 100 ms, call itself to keep the loop running.
            if self.winfo_exists():
                self._queue_loop_job = self.after(100, self._check_queue_loop)

    def destroy(self):
        if self._queue_loop_job is not None:
            try:
                self.after_cancel(self._queue_loop_job)
            except Exception:
                pass
            self._queue_loop_job = None
        super().destroy()

    def _refresh_restart_services_card_state(self):
        if (
            self.checkbox_stable_version.get() == 1 or
            self.checkbox_beta_version.get() == 1 or
            self.checkbox_store_beta_version.get() == 1
        ):
            self._set_card_state(self.restart_services_card, "normal")
        else:
            self._set_card_state(self.restart_services_card, "disabled")

    def _run_restart_services(self):
        selected_services = {
            "stable_version": self.checkbox_stable_version.get() == 1,
            "beta_version": self.checkbox_beta_version.get() == 1,
            "store_beta_version": self.checkbox_store_beta_version.get() == 1
        }

        worker = RestartServices(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_services=selected_services
        )

        self._run_operation(
            lambda: worker.execute(),
            "pages.utilities.restart_services",
            on_completion=self._refresh_restart_services_card_state
        )
    # ~ End of Restart Services ~

    # ~ Switch Regions ~
    def _sync_region_code_entry_width(self, event):
        # Based on the available width of the container, deduct 10px padding on both sides
        # and convert according to the current scaling factor, ensuring that the fields remain
        # aligned at different scaling multiples, and retain a minimum width to prevent compression.
        scaling = customtkinter.ScalingTracker.get_widget_scaling(self.region_code_entry)
        width = max(120, int(event.width / scaling) - 20)
        if width != self.region_code_entry.cget("width"):
            self.region_code_entry.configure(width=width)

    def _refresh_switch_regions_card_state(self):
        value = self.mspcm_version_var.get()
        can_run = value == "lower_than_v3_14_0_0" and AdvancedStartup.is_administrator()

        if value == "at_least_v3_14_0_0":
            state = "normal"
        elif can_run and self.region_code_entry.get().strip():
            state = "normal"
        else:
            state = "disabled"
        self._set_card_state(self.switch_regions_card, state)

        # The region code entry stays editable for versions lower than 3.14.0.0,
        # but must not be usable while any operation is running.
        entry_enabled = can_run and not task_coordinator.is_busy()
        self._set_entry_group_state(entry_enabled, self.region_code_entry)

    def _run_switch_regions(self):
        region_code = self.region_code_entry.get().strip().upper()

        self._set_entry_group_state(False, self.region_code_entry)
        self.update_idletasks()

        worker = SwitchRegions(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_mspcm_version=self.mspcm_version_var.get(),
            region_code=region_code,
            run_on_ui_thread=self._run_on_ui_thread
        )

        self._run_operation(
            lambda: worker.execute(),
            "pages.utilities.switch_regions",
            on_completion=self._refresh_switch_regions_card_state
        )
    # ~ End of Switch Regions ~

    # ~ View Installed Security Products ~
    @staticmethod
    def _set_security_product_option_state(checkbox, available):
        if available:
            checkbox.configure(state="normal")
        else:
            checkbox.deselect()
            checkbox.configure(state="disabled")

    def _refresh_view_security_products_options_state(self):
        is_server = PrerequisiteChecks.check_windows_server_levels(check_type="is_windows_server")

        # Antispyware / Firewall are not available on Windows Server
        self._set_security_product_option_state(self.checkbox_antispyware_product, not is_server)
        self._set_security_product_option_state(self.checkbox_firewall_product, not is_server)

        any_selected = any(cb.get() == 1 for cb in (
            self.checkbox_antivirus_product,
            self.checkbox_antispyware_product,
            self.checkbox_firewall_product))

        # Raw data output is only available when at least one product is selected.
        self._set_security_product_option_state(self.output_as_raw_data_checkbox, any_selected)

        # On Windows Server, antivirus output requires raw data.
        if self.checkbox_antivirus_product.get() == 1 and is_server:
            self.output_as_raw_data_checkbox.select()

    def _refresh_view_security_products_card_state(self):
        if any(cb.get() == 1 for cb in (
                self.checkbox_antivirus_product,
                self.checkbox_antispyware_product,
                self.checkbox_firewall_product)):
            self._set_card_state(self.view_installed_security_products_card, "normal")
        else:
            self._set_card_state(self.view_installed_security_products_card, "disabled")

    def _refresh_view_security_products_state(self):
        self._refresh_view_security_products_options_state()
        self._refresh_view_security_products_card_state()

    def _on_output_raw_data_checkbox_change(self):
        if (
            self.output_as_raw_data_checkbox.get() == 0 and
            self.checkbox_antivirus_product.get() == 1 and
            PrerequisiteChecks.check_windows_server_levels(check_type="is_windows_server")
        ):
            self.checkbox_antivirus_product.deselect()
        self._refresh_view_security_products_state()

    def _run_view_installed_security_products(self):
        selected_products = []
        if self.checkbox_antivirus_product.get() == 1:
            selected_products.append("antivirus")
        if self.checkbox_antispyware_product.get() == 1:
            selected_products.append("antispyware")
        if self.checkbox_firewall_product.get() == 1:
            selected_products.append("firewall")

        worker = ViewInstalledSecurityProducts(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            selected_security_product=selected_products,
            output_as_raw_data=self.output_as_raw_data_checkbox.get() == 1
        )

        self._run_operation(
            lambda: worker.execute(),
            "pages.utilities.view_installed_security_products",
            on_completion=self._refresh_view_security_products_state
        )
    # ~ End of View Installed Security Products ~
