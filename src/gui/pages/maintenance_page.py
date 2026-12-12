import tkinter
import tkinter.filedialog

import customtkinter
from CTkToolTip import CTkToolTip

from gui.components import (
    BaseWidgets,
    ScrollableFrame
)
from modules.maintenance import (
    CollectEdgeUpdateLogs,
    CollectMSPCMLogs
)
from .base_page_frame import BaseFuncPageFrame


class MaintenancePage(BaseFuncPageFrame, BaseWidgets):
    def __init__(self, parent, app_translator, font_family):
        super().__init__(
            parent=parent,
            app_translator=app_translator,
            font_family=font_family,
            page_title_key="pages.navigation.maintenance",
            events_textbox_wrap="none"
        )

        # Build UI Sections
        self._create_log_collection_section()

        # Operation cards protected by the global operation lock.
        self._operation_cards = [
            (self.collect_mspcm_logs_card, self._refresh_collect_mspcm_logs_state),
            (self.collect_edgeupdate_logs_card, self._refresh_collect_edgeupdate_logs_state),
        ]
        self._register_operation_cards()

    def _create_log_collection_section(self):
        # === Log Collection Section ===
        self._create_section_label(self.app_translator.translate("pages.maintenance.log_collection"))

        # --- Collect MSPCM Logs ---
        collect_mspcm_logs_frame = self._create_group_frame()
        collect_mspcm_logs_frame.pack_configure(pady=(0, 5)) # Add a 9-Pixel Spacing Below
        self.collect_mspcm_logs_card = self._create_actions_card(
            parent=collect_mspcm_logs_frame,
            title=self.app_translator.translate("pages.maintenance.collect_mspcm_logs"),
            description=self.app_translator.translate("pages.maintenance.collect_mspcm_logs_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_collect_mspcm_logs
        )

        self._create_separator(collect_mspcm_logs_frame)

        # - Collect MSPCM Logs Options -
        self.collect_mspcm_logs_options_frame = ScrollableFrame(
            collect_mspcm_logs_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=42
        )
        self.collect_mspcm_logs_options_frame.pack(fill="x", padx=10, pady=5)

        self.procdump_from_var = tkinter.StringVar(value="online_download")

        # ProcDump from Radio Buttons (in a sub-frame)
        self.procdump_source_frame = customtkinter.CTkFrame(
            self.collect_mspcm_logs_options_frame,
            fg_color="transparent"
        )
        self.procdump_source_frame.grid(row=0, column=0, sticky="w", padx=(10, 0), pady=5)

        # Online Download
        self.procdump_online_radiobutton = customtkinter.CTkRadioButton(
            self.procdump_source_frame,
            text=self.app_translator.translate("pages.maintenance.online_download"),
            variable=self.procdump_from_var,
            value="online_download",
            command=self._refresh_collect_mspcm_logs_state,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.procdump_online_radiobutton.pack(side="left", padx=(0, 5))
        CTkToolTip(self.procdump_online_radiobutton,
                   self.app_translator.translate("pages.maintenance.online_download_procdump_tooltip"),
                   font=(self.font_family, 12))

        # Local
        self.procdump_local_radiobutton = customtkinter.CTkRadioButton(
            self.procdump_source_frame,
            text=self.app_translator.translate("pages.maintenance.local_file"),
            variable=self.procdump_from_var,
            value="local_file",
            command=self._refresh_collect_mspcm_logs_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.procdump_local_radiobutton.pack(side="left")
        
        # Local ProcDump Path Entry
        self.local_procdump_path_entry = customtkinter.CTkEntry(
            self.collect_mspcm_logs_options_frame,
            placeholder_text=self.app_translator.translate("pages.maintenance.local_file_placeholder"),
            font=customtkinter.CTkFont(family=self.font_family),
            width=650
        )
        self.local_procdump_path_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=5, columnspan=2)
        self.local_procdump_path_entry.bind("<KeyRelease>", lambda _: self._refresh_collect_mspcm_logs_state())
        self._attach_content_menu(self.local_procdump_path_entry, self._refresh_collect_mspcm_logs_state)

        # Local ProcDump Path Select Button
        self.local_procdump_path_select_button = customtkinter.CTkButton(
            self.collect_mspcm_logs_options_frame,
            text=self.app_translator.translate("pages.common.browse"),
            font=customtkinter.CTkFont(family=self.font_family),
            command=self._select_local_procdump_path
        )
        self.local_procdump_path_select_button.grid(row=0, column=3, sticky="w", padx=(0, 10), pady=5)

        # Apply Initial State
        self._refresh_collect_mspcm_logs_state()

        # --- Collect EdgeUpdate Logs ---
        collect_edgeupdate_logs_frame = self._create_group_frame()
        self.collect_edgeupdate_logs_card = self._create_actions_card(
            parent=collect_edgeupdate_logs_frame,
            title=self.app_translator.translate("pages.maintenance.collect_edgeupdate_logs"),
            description=self.app_translator.translate("pages.maintenance.collect_edgeupdate_logs_desc"),
            widget_constructor=customtkinter.CTkButton,
            text=self.app_translator.translate("pages.common.execute"),
            command=self._run_collect_edgeupdate_logs
        )

        self._create_separator(collect_edgeupdate_logs_frame)

        # - Collect EdgeUpdate Logs Options -
        self.edgeupdate_options_frame = ScrollableFrame(
            collect_edgeupdate_logs_frame,
            orientation="horizontal",
            fg_color="transparent",
            height=77
        )
        self.edgeupdate_options_frame.pack(fill="x", padx=10, pady=5)

        self.edgeupdate_select_all_var = tkinter.BooleanVar(value=True)
        self.edgeupdate_log_files_var = tkinter.BooleanVar(value=True)
        self.edgeupdate_compress_directory_var = tkinter.BooleanVar(value=True)
        self.edgeupdate_clear_directory_var = tkinter.BooleanVar(value=False)
        self.edgeupdate_compress_options_select_all_var = tkinter.BooleanVar(value=False)

        # Select All
        self.edgeupdate_compress_options_select_all_checkbox = customtkinter.CTkCheckBox(
            self.edgeupdate_options_frame,
            text=self.app_translator.translate("pages.common.select_all"),
            variable=self.edgeupdate_compress_options_select_all_var,
            command=self._on_edgeupdate_compress_options_select_all_changed,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.edgeupdate_compress_options_select_all_checkbox.grid(row=0, column=0, sticky="w", padx=10, pady=5)

        # Compress Directory
        self.edgeupdate_compress_directory_checkbox = customtkinter.CTkCheckBox(
            self.edgeupdate_options_frame,
            text=self.app_translator.translate("pages.maintenance.compress_directory"),
            variable=self.edgeupdate_compress_directory_var,
            command=self._refresh_edgeupdate_compress_options_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.edgeupdate_compress_directory_checkbox.grid(row=0, column=1, sticky="w", padx=10, pady=5)
        CTkToolTip(self.edgeupdate_compress_directory_checkbox,
                   self.app_translator.translate("pages.maintenance.compress_directory_tooltip"),
                   font=(self.font_family, 12))

        # Clear Directory
        self.edgeupdate_clear_directory_checkbox = customtkinter.CTkCheckBox(
            self.edgeupdate_options_frame,
            text=self.app_translator.translate("pages.maintenance.clear_directory"),
            variable=self.edgeupdate_clear_directory_var,
            command=self._refresh_edgeupdate_compress_options_state,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.edgeupdate_clear_directory_checkbox.grid(row=0, column=2, sticky="w", padx=10, pady=5)
        CTkToolTip(self.edgeupdate_clear_directory_checkbox,
                   self.app_translator.translate("pages.maintenance.clear_directory_tooltip"),
                   font=(self.font_family, 12))

        # Select All
        self.edgeupdate_select_all_checkbox = customtkinter.CTkCheckBox(
            self.edgeupdate_options_frame,
            text=self.app_translator.translate("pages.common.select_all"),
            variable=self.edgeupdate_select_all_var,
            command=self._on_edgeupdate_select_all_changed,
            font=customtkinter.CTkFont(family=self.font_family, weight="bold")
        )
        self.edgeupdate_select_all_checkbox.grid(row=1, column=0, sticky="w", padx=10, pady=5)

        # Log Files
        self.edgeupdate_log_files_checkbox = customtkinter.CTkCheckBox(
            self.edgeupdate_options_frame,
            text=self.app_translator.translate("pages.maintenance.log_files"),
            variable=self.edgeupdate_log_files_var,
            command=self._on_edgeupdate_log_files_changed,
            font=customtkinter.CTkFont(family=self.font_family)
        )
        self.edgeupdate_log_files_checkbox.grid(row=1, column=1, sticky="w", padx=10, pady=5)
        self.edgeupdate_log_files_checkbox.select()
        CTkToolTip(self.edgeupdate_log_files_checkbox,
                   self.app_translator.translate("pages.maintenance.log_files_tooltip"),
                   font=(self.font_family, 12))

        # Apply Initial State
        self._refresh_collect_edgeupdate_logs_state()
        self._refresh_edgeupdate_compress_options_state()
        # === End of Log Collection Section ===


    # ~~~ Features Functions ~~~
    # ~ Collect MSPCM Logs ~
    def _refresh_collect_mspcm_logs_options_state(self):
        self._set_entry_group_state(self.procdump_from_var.get() == "local_file",
                                    self.local_procdump_path_entry,
                                    self.local_procdump_path_select_button)

    def _refresh_collect_mspcm_logs_card_state(self):
        if self.procdump_from_var.get() == "local_file" and not self.local_procdump_path_entry.get().strip():
            self._set_card_state(self.collect_mspcm_logs_card, "disabled")
            return
        self._set_card_state(self.collect_mspcm_logs_card, "normal")

    def _refresh_collect_mspcm_logs_state(self):
        self._refresh_collect_mspcm_logs_options_state()
        self._refresh_collect_mspcm_logs_card_state()

    def _select_local_procdump_path(self):
        file_path = tkinter.filedialog.askopenfilename(
            title=self.app_translator.translate("pages.maintenance.collect_mspcm_logs"),
            filetypes=[("ProcDump", "*.exe")]
        )
        if file_path:
            self._set_entry_text(self.local_procdump_path_entry, file_path)
        self._refresh_collect_mspcm_logs_state()

    def _run_collect_mspcm_logs(self):
        worker = CollectMSPCMLogs(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            procdump_source=self.procdump_from_var.get(),
            local_procdump_path=self.local_procdump_path_entry.get(),
        )

        self._run_operation(
            worker.execute,
            "pages.maintenance.collect_mspcm_logs",
            on_completion=lambda: self._refresh_collect_mspcm_logs_state()
        )
    # ~ End of Collect MSPCM Logs ~

    # ~ Collect EdgeUpdate Logs ~
    def _refresh_collect_edgeupdate_logs_state(self):
        if not self.edgeupdate_log_files_var.get():
            self._set_card_state(self.collect_edgeupdate_logs_card, "disabled")
            return
        self._set_card_state(self.collect_edgeupdate_logs_card, "normal")

    def _refresh_edgeupdate_compress_options_state(self):
        compress_enabled = self.edgeupdate_compress_directory_var.get()
        if not compress_enabled:
            self.edgeupdate_clear_directory_var.set(False)
        self.edgeupdate_clear_directory_checkbox.configure(
            state="normal" if compress_enabled else "disabled"
        )
        self.edgeupdate_compress_options_select_all_var.set(
            compress_enabled and self.edgeupdate_clear_directory_var.get()
        )

    def _on_edgeupdate_compress_options_select_all_changed(self):
        selected = self.edgeupdate_compress_options_select_all_var.get()
        self.edgeupdate_compress_directory_var.set(selected)
        self.edgeupdate_clear_directory_var.set(selected)
        self._refresh_edgeupdate_compress_options_state()

    def _on_edgeupdate_select_all_changed(self):
        self.edgeupdate_log_files_var.set(self.edgeupdate_select_all_var.get())
        self._refresh_collect_edgeupdate_logs_state()

    def _on_edgeupdate_log_files_changed(self):
        self.edgeupdate_select_all_var.set(self.edgeupdate_log_files_var.get())
        self._refresh_collect_edgeupdate_logs_state()

    def _run_collect_edgeupdate_logs(self):
        worker = CollectEdgeUpdateLogs(
            logger=self.logger,
            app_translator=self.app_translator,
            log_callback=self.events_textbox.log_to_events,
            compress_directory=self.edgeupdate_compress_directory_var.get(),
            clear_directory=self.edgeupdate_clear_directory_var.get(),
        )

        self._run_operation(
            worker.execute,
            "pages.maintenance.collect_edgeupdate_logs",
            on_completion=lambda: self._refresh_collect_edgeupdate_logs_state()
        )
    # ~ End of Collect EdgeUpdate Logs ~
