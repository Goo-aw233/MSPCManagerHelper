import os
import sys
import time
from pathlib import Path
from tkinter import messagebox

import customtkinter

from core import (
    AdvancedStartup,
    AppLogger,
    AppMetadata,
    AppResources,
    AppSettings,
    AppTranslator,
    OptionalChecks,
    PrerequisiteChecks,
    ResourceLocator,
    SetFontFamily
)
from gui.components import (
    CTkNavButton,
    FLUENT_ICONS,
    task_coordinator
)
from gui.pages import (
    AboutPage,
    HomePage,
    InstallerPage,
    MaintenancePage,
    SettingsPage,
    ToolboxPage,
    UninstallerPage,
    UtilitiesPage
)


class MainWindow(customtkinter.CTk):
    def __init__(self):
        start_global_init_time = time.perf_counter()
        super().__init__()

        self.logger = AppLogger.get_logger()
        self.font_family = None
        self.home_page = None
        self.maintenance_page = None
        self.installer_page = None
        self.uninstaller_page = None
        self.utilities_page = None
        self.toolbox_page = None
        self.settings_page = None
        self.about_page = None
        self.current_page_name = None
        self._refresh_ui_job = None
        self._refresh_ui_pending = False
        self._refresh_ui_running = False

        app_launch_message = f"{AppMetadata.APP_NAME} {AppMetadata.APP_VERSION}"
        if AdvancedStartup.is_devmode():
            app_launch_message += " (in Developer Mode)"
        elif AdvancedStartup.is_debugmode():
            app_launch_message += " (in Debug Mode)"
        app_launch_message += " Launched"
        self.logger.info(app_launch_message)
        self.logger.info(f"Launched From: {Path(sys.argv[0]).resolve()}")
        self.logger.info(f"Runtime Arguments: {AdvancedStartup.get_runtime_arguments()}")
        self.logger.info(f"Current Working Directory: {os.getcwd()}")
        self.logger.info(f"Log File Path: {AppLogger.get_log_file_path()}")
        self.logger.info(f"Runtime: {ResourceLocator.describe_runtime()}")
        self.logger.info(f"CPython JIT Available: {sys._jit.is_available()}, Enabled: {sys._jit.is_enabled()}")
        self.logger.info(f"Python Version: {sys.version}")

        self.logger.info("========================= Initializing Base GUI =========================")
        self._set_language()
        self._configure_window()
        bypass_checks = AdvancedStartup.is_bypass_checks()
        PrerequisiteChecks.set_suppressed(bypass_checks)
        OptionalChecks.set_suppressed(bypass_checks)
        if bypass_checks:
            self.logger.info("Startup system checks has been bypassed.")
        self._internal_prerequisite_system_checks()
        self._internal_optional_system_checks()
        self._configure_ui()
        self.logger.info("========================= Base GUI Initialized =========================")

        end_global_init_time = time.perf_counter()
        elapsed_global_init_time = end_global_init_time - start_global_init_time
        self.logger.debug(f"MainWindow Initialization Completed in: {elapsed_global_init_time:.5f} s")

    def _configure_window(self):
        start_time = time.perf_counter()

        app_title = f"{AppMetadata.APP_NAME} {AppMetadata.APP_VERSION}"
        if AdvancedStartup.is_bypass_checks():
            app_title += " [Bypass Checks]"
        elif AdvancedStartup.is_administrator():
            app_title += " [Administrator]"
        if AdvancedStartup.is_devmode():
            app_title += " [Developer Mode]"
        elif AdvancedStartup.is_debugmode():
            app_title += " [Debug Mode]"
        self.title(app_title)

        icon_path = AppResources.app_icon()
        if icon_path:
            self.iconbitmap(icon_path)
            self.logger.info(f"Window Icon: {icon_path}")

        self._set_window_geometry()

        # Set the window close protocol to call the request_exit method, which handles cleanup and exit logic.
        self.protocol("WM_DELETE_WINDOW", self.request_exit)

        # Set font family.
        language = getattr(self, "language", "").lower()
        # Determine whether to follow system font through AppSettings.
        follow_system_font = AppSettings.is_follow_system_font_enabled()
        self.font_family = SetFontFamily.apply_font_setting(follow_system_font=follow_system_font, language=language)
        self.logger.info(f"Follow Font Setting: {follow_system_font}")

        elapsed = time.perf_counter() - start_time
        self.logger.debug(f"Window Configuration Completed in: {elapsed:.5f} s")

    def _set_language(self):
        start_time = time.perf_counter()

        raw_locale = AdvancedStartup.get_specified_locale_argument()
        specified_locale = AdvancedStartup.specify_locale()
        if raw_locale and not specified_locale:
            self.logger.warning(f"Unsupported locale specified: {raw_locale}. Falling back to auto detection.")
        elif specified_locale:
            self.logger.info(f"Specified Locale: {specified_locale}")
        self.language = specified_locale or AppTranslator.detect_system_language()
        self.app_translator = AppTranslator(self.language)
        # Synchronize the language to PrerequisiteChecks class.
        PrerequisiteChecks.app_translator = self.app_translator
        self.logger.info(f"App Language: {self.language}")

        elapsed = time.perf_counter() - start_time
        self.logger.debug(f"Language Setting Completed in: {elapsed:.5f} s")

    def _internal_prerequisite_system_checks(self):
        start_time = time.perf_counter()

        found_prerequisite_issue = False

        if not PrerequisiteChecks.check_if_windows_nt():
            found_prerequisite_issue = True
            self.logger.error("Operating system is not Windows NT-based.")
            messagebox.showerror(
                self.app_translator.translate("common.error"),
                self.app_translator.translate("core.not_windows_nt_based_os_message")
            )
            sys.exit(1)

        if PrerequisiteChecks.check_admin_approval_mode():
            found_prerequisite_issue = True
            self.logger.warning("Admin Approval Mode is enabled.")
            messagebox.showwarning(
                self.app_translator.translate("common.warning"),
                self.app_translator.translate("core.administrator_protection_enabled_message")
            )

        if PrerequisiteChecks.check_windows_server_levels():
            found_prerequisite_issue = True
            self.logger.warning("Windows Server installation type is Core.")
            messagebox.showwarning(
                self.app_translator.translate("common.warning"),
                self.app_translator.translate("core.windows_server_core_message")
            )

        if not AdvancedStartup.is_administrator():
            found_prerequisite_issue = True
            self.logger.warning("App is not running as administrator.")
            if not AdvancedStartup.is_bypass_checks():
                try:
                    from win11toast import notify

                    notify(
                        self.app_translator.translate("core.administrator_required_title"),
                        self.app_translator.translate("core.administrator_required_message"),
                        app_id=AppMetadata.APP_AUMID,
                        tag="administrator_required_toast"
                    )
                except Exception as e:
                    self.logger.warning(f"Failed to Show Administrator-required Toast Notification: {e}")

        if not PrerequisiteChecks.check_if_long_paths_enabled():
            found_prerequisite_issue = True
            self.logger.warning("Long paths are not enabled.")

        if not found_prerequisite_issue:
            self.logger.info("No prerequisite system requirement issues were found.")
        
        elapsed = time.perf_counter() - start_time
        self.logger.debug(f"Prerequisite System Checks Completed in: {elapsed:.5f} s")

    def _internal_optional_system_checks(self):
        start_time = time.perf_counter()

        found_optional_issue = False

        if OptionalChecks.check_narrator_status():
            found_optional_issue = True
            self.logger.warning("Narrator is currently running.")
            messagebox.showinfo(
                self.app_translator.translate("common.info"),
                self.app_translator.translate("core.narrator_enabled_message")
            )

        if not OptionalChecks.check_windows_utilities_availability():
            found_optional_issue = True
            self.logger.warning("Some Windows utilities are unavailable.")
            messagebox.showwarning(
                self.app_translator.translate("common.warning"),
                self.app_translator.translate("core.some_windows_utilities_unavailable_message").format(
                    log_file_path=AppLogger.get_log_file_path()
                )
            )

        OptionalChecks.check_windows_utilities_version()

        if not found_optional_issue:
            self.logger.info("No optional system requirement issues were found.")

        elapsed = time.perf_counter() - start_time
        self.logger.debug(f"Optional System Checks Completed in: {elapsed:.5f} s")

    def _set_window_geometry(self):
        # Use a target size that feels native, but ensure it fits within 85% of the screen for smaller displays.
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()

        target_width = 1100
        target_height = 750

        width = min(target_width, int(screen_width * 0.85))
        height = min(target_height, int(screen_height * 0.85))

        x = (screen_width - width) // 2
        y = (screen_height - height) // 2

        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(800, 600)
        self.logger.info(f"Window Geometry Set to: {width} x {height} (x + {x}, y + {y}), Scaling Factor: {self._get_window_scaling()}")

    def _create_nav_button(self, icon_char, text_key, command, row):
        button = CTkNavButton(
            self.navigation_frame,
            icon_char=icon_char,
            text=self.app_translator.translate(text_key),
            command=command,
            font_family=self.font_family
        )
        button.grid(row=row, column=0, sticky="ew", pady=(0, 4))    # Actually displays 6 - 8 physical pixels.
        return button

    def _configure_ui(self):
        start_time = time.perf_counter()

        # Register FluentSystemIcons
        SetFontFamily.register_fluent_icons_font()

        # Configure Grid Layout (1x2)
        t1 = time.perf_counter()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.logger.debug(f"Grid Layout Configuration Completed in: {time.perf_counter() - t1:.5f} s")

        # Create Navigation Frame
        t2 = time.perf_counter()
        self.navigation_frame = customtkinter.CTkFrame(self, corner_radius=0)
        self.navigation_frame.grid(row=0, column=0, sticky="nsew")
        self.navigation_frame.grid_rowconfigure(7, weight=1)
        self.logger.debug(f"Navigation Frame Creation Completed in: {time.perf_counter() - t2:.5f} s")

        # Create Navigation Frame Label
        t3 = time.perf_counter()
        self.navigation_frame_label = customtkinter.CTkLabel(
            self.navigation_frame,
            text=f"{AppMetadata.APP_NAME}",
            font=customtkinter.CTkFont(family=self.font_family, size=18, weight="bold")
        )
        self.navigation_frame_label.grid(row=0, column=0, padx=20, pady=20)
        self.logger.debug(f"Navigation Frame Label Creation Completed in: {time.perf_counter() - t3:.5f} s")

        # Create Navigation Buttons
        t4 = time.perf_counter()
        nav_button_specs = [
            ("home_button", FLUENT_ICONS["home"], "pages.navigation.home", self.home_button_event, 1),
            ("maintenance_button", FLUENT_ICONS["maintenance"], "pages.navigation.maintenance", self.maintenance_button_event, 2),
            ("installer_button", FLUENT_ICONS["installer"], "pages.navigation.installer", self.installer_button_event, 3),
            ("uninstaller_button", FLUENT_ICONS["uninstaller"], "pages.navigation.uninstaller", self.uninstaller_button_event, 4),
            ("utilities_button", FLUENT_ICONS["utilities"], "pages.navigation.utilities", self.utilities_button_event, 5),
            ("toolbox_button", FLUENT_ICONS["toolbox"], "pages.navigation.toolbox", self.toolbox_button_event, 6),
            # Leave a row to place the following buttons at the bottom.
            ("settings_button", FLUENT_ICONS["settings"], "pages.navigation.settings", self.settings_button_event, 8),
            ("about_button", FLUENT_ICONS["about"], "pages.navigation.about", self.about_button_event, 9),
        ]
        for attr_name, icon_char, text_key, command, row in nav_button_specs:
            setattr(self, attr_name, self._create_nav_button(icon_char, text_key, command, row))
        self.logger.debug(f"Navigation Buttons Creation Completed in: {time.perf_counter() - t4:.5f} s")

        # Create Main Frame
        t5 = time.perf_counter()
        self.main_frame = customtkinter.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew")
        self.logger.debug(f"Main Frame Creation Completed in: {time.perf_counter() - t5:.5f} s")

        # Create Page Instances
        t6 = time.perf_counter()

        t_home = time.perf_counter()
        self.home_page = HomePage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"Home Page Creation Completed in: {time.perf_counter() - t_home:.5f} s")

        t_maintenance = time.perf_counter()
        self.maintenance_page = MaintenancePage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"Maintenance Page Creation Completed in: {time.perf_counter() - t_maintenance:.5f} s")

        t_installer = time.perf_counter()
        self.installer_page = InstallerPage(
            self.main_frame, self.app_translator, self.font_family,
            on_mspcm_version_changed=self._refresh_home_mspcm_version_info)
        self.logger.debug(f"Installer Page Creation Completed in: {time.perf_counter() - t_installer:.5f} s")

        t_uninstaller = time.perf_counter()
        self.uninstaller_page = UninstallerPage(
            self.main_frame, self.app_translator, self.font_family,
            on_mspcm_version_changed=self._refresh_home_mspcm_version_info)
        self.logger.debug(f"Uninstaller Page Creation Completed in: {time.perf_counter() - t_uninstaller:.5f} s")

        t_utilities = time.perf_counter()
        self.utilities_page = UtilitiesPage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"Utilities Page Creation Completed in: {time.perf_counter() - t_utilities:.5f} s")

        t_toolbox = time.perf_counter()
        self.toolbox_page = ToolboxPage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"Toolbox Page Creation Completed in: {time.perf_counter() - t_toolbox:.5f} s")

        t_settings = time.perf_counter()
        self.settings_page = SettingsPage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"Settings Page Creation Completed in: {time.perf_counter() - t_settings:.5f} s")

        t_about = time.perf_counter()
        self.about_page = AboutPage(self.main_frame, self.app_translator, self.font_family)
        self.logger.debug(f"About Page Creation Completed in: {time.perf_counter() - t_about:.5f} s")

        self.logger.debug(f"Page Instances Creation Completed in: {time.perf_counter() - t6:.5f} s")

        # Select Default Frame
        t7 = time.perf_counter()
        self.select_frame_by_page_name("home")
        self.logger.debug(f"Default Frame Selection Completed in: {time.perf_counter() - t7:.5f} s")

        elapsed = time.perf_counter() - start_time
        self.logger.debug(f"UI Configuration Completed in: {elapsed:.5f} s")

    def select_frame_by_page_name(self, page_name):
        # Update current page name for refresh_ui reference.
        self.current_page_name = page_name

        # Set button color for selected button.
        self.home_button.configure(fg_color=("gray75", "gray25") if page_name == "home" else "transparent")
        self.maintenance_button.configure(fg_color=("gray75", "gray25") if page_name == "maintenance" else "transparent")
        self.installer_button.configure(fg_color=("gray75", "gray25") if page_name == "installer" else "transparent")
        self.uninstaller_button.configure(fg_color=("gray75", "gray25") if page_name == "uninstaller" else "transparent")
        self.utilities_button.configure(fg_color=("gray75", "gray25") if page_name == "utilities" else "transparent")
        self.toolbox_button.configure(fg_color=("gray75", "gray25") if page_name == "toolbox" else "transparent")
        self.settings_button.configure(fg_color=("gray75", "gray25") if page_name == "settings" else "transparent")
        self.about_button.configure(fg_color=("gray75", "gray25") if page_name == "about" else "transparent")

        # Hide All Pages
        self.home_page.pack_forget()
        self.maintenance_page.pack_forget()
        self.installer_page.pack_forget()
        self.uninstaller_page.pack_forget()
        self.utilities_page.pack_forget()
        self.toolbox_page.pack_forget()
        self.settings_page.pack_forget()
        self.about_page.pack_forget()

        # Show Selected Frame
        if page_name == "home":
            self.home_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "maintenance":
            self.maintenance_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "installer":
            self.installer_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "uninstaller":
            self.uninstaller_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "utilities":
            self.utilities_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "toolbox":
            self.toolbox_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "settings":
            self.settings_page.pack(fill="both", expand=True, padx=10, pady=10)
        elif page_name == "about":
            self.about_page.pack(fill="both", expand=True, padx=10, pady=10)

    def home_button_event(self):
        self.select_frame_by_page_name("home")

    def maintenance_button_event(self):
        self.select_frame_by_page_name("maintenance")

    def installer_button_event(self):
        self.select_frame_by_page_name("installer")

    def uninstaller_button_event(self):
        self.select_frame_by_page_name("uninstaller")

    def utilities_button_event(self):
        self.select_frame_by_page_name("utilities")

    def toolbox_button_event(self):
        self.select_frame_by_page_name("toolbox")

    def settings_button_event(self):
        self.select_frame_by_page_name("settings")

    def about_button_event(self):
        self.select_frame_by_page_name("about")

    def _refresh_home_mspcm_version_info(self):
        """Refresh the Home page's Microsoft PC Manager version display."""
        if self.home_page is not None and self.home_page.winfo_exists():
            self.home_page.refresh_mspcm_version_info()

    def request_exit(self):
        if not task_coordinator.is_busy():
            self.destroy()
            return

        operation_name = task_coordinator.current_operation()
        self.logger.warning(
            f"Exit requested while operation '{operation_name}' is still running.")
        force_exit = messagebox.askyesno(
            self.app_translator.translate("common.warning"),
            self.app_translator.translate("core.forced_exit_confirmation_message").format(
                operation_name=operation_name),
            icon="warning",
            default="no"
        )
        if not force_exit:
            self.logger.info("Exit canceled; the running operation continues.")
            return
        self.logger.warning("Forcing exit; exit cleanup will be skipped.")
        self.destroy()

    def refresh_ui(self):
        # If a refresh is already running, set a pending flag and return.
        # The pending flag will ensure that another refresh runs immediately after the current one finishes.
        if self._refresh_ui_running:
            self._refresh_ui_pending = True
            return

        # If a refresh job is already scheduled but hasn't started running yet, cancel it to avoid redundant refreshes.
        if self._refresh_ui_job is not None:
            try:
                self.after_cancel(self._refresh_ui_job)
            except Exception:
                pass
            self._refresh_ui_job = None

        self._refresh_ui_job = self.after(50, self._run_refresh_ui)

    def _run_refresh_ui(self):
        self._refresh_ui_job = None
        self._refresh_ui_running = True
        try:
            self._refresh_ui_impl()
        finally:
            # Reset the running flag and check if another refresh was requested while we were running.
            self._refresh_ui_running = False
            # Run it immediately if a refresh was requested.
            if self._refresh_ui_pending:
                self._refresh_ui_pending = False
                self.refresh_ui()

    def _refresh_ui_impl(self):
        self.logger.info("========================= Refreshing UI =========================")
        start_refresh_ui_time = time.perf_counter()

        # Font Family
        language = getattr(self, "language", "").lower()
        follow_system_font = AppSettings.is_follow_system_font_enabled()
        self.font_family = SetFontFamily.apply_font_setting(follow_system_font=follow_system_font, language=language)

        # Nav Label
        self.navigation_frame_label.configure(font=customtkinter.CTkFont(family=self.font_family, size=18, weight="bold"))

        # Nav Buttons
        button_font = customtkinter.CTkFont(family=self.font_family)
        nav_buttons = [
            (self.home_button, "pages.navigation.home"),
            (self.maintenance_button, "pages.navigation.maintenance"),
            (self.installer_button, "pages.navigation.installer"),
            (self.uninstaller_button, "pages.navigation.uninstaller"),
            (self.utilities_button, "pages.navigation.utilities"),
            (self.toolbox_button, "pages.navigation.toolbox"),
            (self.settings_button, "pages.navigation.settings"),
            (self.about_button, "pages.navigation.about"),
        ]
        for btn, key in nav_buttons:
            btn.configure(font=button_font, text=self.app_translator.translate(key))

        # Recreate Pages
        current_page_name = self.current_page_name or "home"
        
        page_map: dict[str, customtkinter.CTkFrame | None] = {
            "home": self.home_page,
            "maintenance": self.maintenance_page,
            "installer": self.installer_page,
            "uninstaller": self.uninstaller_page,
            "utilities": self.utilities_page,
            "toolbox": self.toolbox_page,
            "settings": self.settings_page,
            "about": self.about_page,
        }

        for page in page_map.values():
            if page is not None and page.winfo_exists():
                page.destroy()

        # Create Page Instances
        self.home_page = HomePage(self.main_frame, self.app_translator, self.font_family)
        self.maintenance_page = MaintenancePage(self.main_frame, self.app_translator, self.font_family)
        self.installer_page = InstallerPage(
            self.main_frame, self.app_translator, self.font_family,
            on_mspcm_version_changed=self._refresh_home_mspcm_version_info)
        self.uninstaller_page = UninstallerPage(
            self.main_frame, self.app_translator, self.font_family,
            on_mspcm_version_changed=self._refresh_home_mspcm_version_info)
        self.utilities_page = UtilitiesPage(self.main_frame, self.app_translator, self.font_family)
        self.toolbox_page = ToolboxPage(self.main_frame, self.app_translator, self.font_family)
        self.settings_page = SettingsPage(self.main_frame, self.app_translator, self.font_family)
        self.about_page = AboutPage(self.main_frame, self.app_translator, self.font_family)

        # Show Selected Frame
        self.select_frame_by_page_name(current_page_name)

        end_refresh_ui_time = time.perf_counter()
        elapsed_refresh_ui_time = end_refresh_ui_time - start_refresh_ui_time
        self.logger.debug(f"MainWindow Refresh UI Completed in: {elapsed_refresh_ui_time:.5f} s")
        self.logger.info("========================= UI Refresh Completed =========================")
