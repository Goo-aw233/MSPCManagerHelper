import fnmatch
import shutil
import subprocess
import tempfile
import time
import tkinter.filedialog
import tkinter.messagebox
from pathlib import Path

import win32api
import win32con

from core import (
    AppResources,
    AppSettings,
    PathResolver,
    WindowsUtilities
)


class UninstallViaDISMForAllUsers:
    PACKAGE_NAME_STABLE = "Microsoft.MicrosoftPCManager"
    PACKAGE_NAME_LEGACY = "Microsoft.PCManager"

    def __init__(self, logger, app_translator, log_callback, image_type="online_image", selected_cleanup_options=None,
                 run_on_ui_thread=None):
        self.logger = logger
        self.app_translator = app_translator
        self.log_callback = log_callback
        self.image_type = image_type
        self.selected_cleanup_options = selected_cleanup_options if selected_cleanup_options else {}
        self.nsudo_path = AppResources.nsudo_path()
        self.run_on_ui_thread = run_on_ui_thread

    def _log(self, message):
        if self.log_callback:
            self.log_callback(message)

    def _confirm_cleanup_after_failure(self):
        # If the messagebox cannot be invoked, use safe cleanup by default.
        if self.run_on_ui_thread is None:
            self.logger.warning("Uninstall incomplete, cleanup restricted to safe items.")
            return False

        return self.run_on_ui_thread(
            lambda: tkinter.messagebox.askyesnocancel(
                self.app_translator.translate("modules.uninstaller.confirm_safe_cleanup_title"),
                self.app_translator.translate("modules.uninstaller.confirm_safe_cleanup_message")
            )
        )

    @staticmethod
    def _format_error_output(app_translator, stdout_text, stderr_text, use_localized=True, returncode=None):
        stdout_label = app_translator.translate(
            "common.stdout") if use_localized else "Stdout"
        stderr_label = app_translator.translate(
            "common.stderr") if use_localized else "Stderr"
        return_code_label = app_translator.translate(
            "common.return_code") if use_localized else "Return Code"
        parts = []
        if returncode is not None:
            parts.append(f"{return_code_label}: {returncode}")
        if stdout_text:
            parts.append(f"{stdout_label}:\n{stdout_text}")
        if stderr_text:
            if parts:
                parts.append("---")
            parts.append(f"{stderr_label}:\n{stderr_text}")
        return "\n".join(parts)

    def execute(self):
        dism_success = self._uninstall_via_dism()

        # Offline images remove provisioned packages only.
        if self.image_type == "offline_image":
            return

        if self.image_type == "online_image":
            powershell_success = self._uninstall_via_powershell()

            self.logger.debug(f"Selected Options for Additional Cleanup: {self.selected_cleanup_options}")
            use_ownership = AppSettings.is_take_ownership_enabled()
            if use_ownership:
                self.logger.debug(f"NSudo Path: {self.nsudo_path}")

            safe_clean = False
            if not (dism_success and powershell_success):
                self.logger.warning("Uninstall incomplete, advanced cleanup may damage the registered package.")
                decision = self._confirm_cleanup_after_failure()
                if decision is None:
                    self.logger.info("Cleanup canceled by user.")
                    return
                safe_clean = not decision

            for option, enabled in self.selected_cleanup_options.items():
                if not enabled:
                    continue

                if option == "basic_config_cache_dirs":
                    if use_ownership:
                        self._basic_config_cache_dirs_with_ownership()
                    else:
                        self._basic_config_cache_dirs()
                elif option == "basic_registries":
                    if use_ownership:
                        self._basic_registries_with_ownership()
                    else:
                        self._basic_registries()
                elif option == "basic_cache_files":
                    if use_ownership:
                        self._basic_cache_files_with_ownership()
                    else:
                        self._basic_cache_files()
                elif option == "advanced_app_package_data":
                    if safe_clean:
                        self.logger.info("Application Package Data Cleanup Skipped: Package May Still Be Registered")
                        continue
                    self._advanced_app_package_data()
                elif option == "advanced_registries":
                    if use_ownership:
                        self._advanced_registries_with_ownership(safe_clean=safe_clean)
                    else:
                        self._advanced_registries(safe_clean=safe_clean)

    def _uninstall_via_dism(self) -> bool:
        # Determine Image Type
        if self.image_type == "offline_image":
            image_path = tkinter.filedialog.askdirectory(
                title=self.app_translator.translate("modules.common.select_offline_image_dir")
            )
            if not image_path:
                self._log(self.app_translator.translate("pages.common.canceled_operation"))
                self.logger.info("The operation was canceled by the user.")
                return False
            image_status = f"/Image:{image_path}"
        else:
            image_status = "/Online"

        # Query Provisioned Packages
        self._log(self.app_translator.translate("modules.uninstaller.querying_dism_provisioned_packages"))
        self.logger.info(f"Querying Provisioned Packages via DISM ({image_status})")

        try:
            result = subprocess.run(
                [str(WindowsUtilities.dism()), image_status, "/Get-ProvisionedAppxPackages"],
                check=False,
                shell=False,
                encoding="oem",
                errors="replace",
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            self._log(
                self.app_translator.translate("modules.uninstaller.query_dism_provisioned_packages_error").format(
                    error=str(e))
            )
            self.logger.error(f"An Error Occurred While Querying Provisioned Packages via DISM ({image_status}): {e}")
            return False

        if result.returncode != 0:
            error_output = self._format_error_output(
                self.app_translator, result.stdout, result.stderr, returncode=result.returncode
            )
            self._log(
                self.app_translator.translate("modules.uninstaller.query_dism_provisioned_packages_error").format(
                    error=error_output)
            )
            self.logger.error(
                f"An Error Occurred While Querying Provisioned Packages via DISM ({image_status}):\n"
                + self._format_error_output(self.app_translator, result.stdout, result.stderr, use_localized=False,
                                            returncode=result.returncode)
            )
            return False

        # Parse the output to find packages related to Microsoft PC Manager.
        package_names = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("PackageName :"):
                pkg_name = line[len("PackageName :"):].strip()
                if self.PACKAGE_NAME_STABLE in pkg_name or self.PACKAGE_NAME_LEGACY in pkg_name:
                    package_names.append(pkg_name)

        if not package_names:
            self._log(
                self.app_translator.translate("modules.uninstaller.no_matching_packages_found")
            )
            self.logger.info("No matching provisioned packages found for Microsoft PC Manager.")
            return True

        # Remove Identified Packages
        self._log(self.app_translator.translate("modules.uninstaller.removing_dism_provisioned_packages"))
        removed_packages = []
        errors = []

        for pkg_name in package_names:
            self.logger.info(f"Removing Provisioned Package via DISM ({image_status}): {pkg_name}")

            try:
                remove_result = subprocess.run(
                    [str(WindowsUtilities.dism()), image_status, "/Remove-ProvisionedAppxPackage", f"/PackageName:{pkg_name}"],
                    check=False,
                    shell=False,
                    encoding="oem",
                    errors="replace",
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
            except Exception as e:
                errors.append((pkg_name, str(e)))
                self.logger.error(
                    f"An Error Occurred While Removing Provisioned Package via DISM ({image_status}): {pkg_name}\n{e}")
                continue

            if remove_result.returncode == 0 and not remove_result.stderr.strip():
                removed_packages.append(pkg_name)
                self.logger.info(f"Provisioned Package Removed Successfully: {pkg_name}")
            else:
                error_output = self._format_error_output(
                    self.app_translator, remove_result.stdout, remove_result.stderr, returncode=remove_result.returncode
                )
                errors.append((pkg_name, error_output))
                self.logger.error(
                    f"An Error Occurred While Removing Provisioned Package via DISM ({image_status}): {pkg_name}\n"
                    + self._format_error_output(self.app_translator, remove_result.stdout, remove_result.stderr,
                                                use_localized=False, returncode=remove_result.returncode)
                )

        if removed_packages:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_dism_provisioned_packages_successfully")
            )
            self._log(
                self.app_translator.translate("modules.uninstaller.removed_package_names").format(
                    paths="  - " + "\n  - ".join(removed_packages)
                )
            )

        for pkg_name, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_dism_provisioned_packages_error").format(
                    error=error
                )
            )

        return not errors

    def _uninstall_via_powershell(self) -> bool:
        self._log(self.app_translator.translate("modules.uninstaller.uninstalling_via_windows_powershell"))
        self.logger.info("Uninstalling via Windows PowerShell")

        base_command = (
            r"Get-AppxPackage -AllUsers | "
            r"Where-Object { $_.Name -match '^Microsoft\.(MicrosoftPCManager|PCManager)$' } | "
            r"ForEach-Object { $_.PackageFullName; Remove-AppxPackage -Package $_.PackageFullName -AllUsers }"
        )

        success = True

        for use_all_users in [True, False]:
            command = base_command if use_all_users else (
                r"Get-AppxPackage | "
                r"Where-Object { $_.Name -match '^Microsoft\.(MicrosoftPCManager|PCManager)$' } | "
                r"ForEach-Object { $_.PackageFullName; Remove-AppxPackage -Package $_.PackageFullName }"
            )

            try:
                result = subprocess.run(
                    [str(WindowsUtilities.powershell()), "-NoProfile", "-Command", command],
                    check=False,
                    shell=False,
                    encoding="oem",
                    errors="replace",
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
            except Exception as e:
                self._log(
                    self.app_translator.translate("modules.uninstaller.uninstall_via_windows_powershell_error").format(
                        error=str(e))
                )
                self.logger.error(f"An Error Occurred While Uninstalling via Windows PowerShell: {e}")
                success = False
                continue

            # Parse package names from stdout (one PackageFullName per line).
            package_names = [
                line.strip() for line in result.stdout.splitlines()
                if line.strip()
            ]

            if result.returncode == 0 and not result.stderr.strip():
                self._log(
                    self.app_translator.translate("modules.uninstaller.uninstall_via_windows_powershell_successfully")
                )
                self.logger.info("Uninstalled via Windows PowerShell successfully.")

                if package_names:
                    self._log(
                        self.app_translator.translate("modules.uninstaller.removed_package_names").format(
                            paths="  - " + "\n  - ".join(package_names)
                        )
                    )
                    for pkg_name in package_names:
                        self.logger.info(f"Package Removed Successfully: {pkg_name}")
            else:
                error_output = self._format_error_output(
                    self.app_translator, result.stdout, result.stderr, returncode=result.returncode
                )
                self._log(
                    self.app_translator.translate("modules.uninstaller.uninstall_via_windows_powershell_error").format(
                        error=error_output)
                )
                self.logger.error(
                    "An Error Occurred While Uninstalling via Windows PowerShell:\n"
                    + self._format_error_output(self.app_translator, result.stdout, result.stderr, use_localized=False,
                                                returncode=result.returncode)
                )
                success = False

        return success

    @staticmethod
    def _get_config_cache_dir_paths():
        local_app_data = PathResolver.local_app_data()
        program_data = PathResolver.program_data()
        system_root = PathResolver.system_root()
        temp_dir = Path(tempfile.gettempdir())

        return [
            local_app_data / "Packages" / "Microsoft.MicrosoftPCManager_8wekyb3d8bbwe",
            local_app_data / "Packages" / "Microsoft.PCManager_8wekyb3d8bbwe",
            local_app_data / "PC Manager Store",
            local_app_data / "PCManager",
            local_app_data / "Windows Master Store",
            program_data / "Windows Master Setup",
            program_data / "Windows Master Store",
            system_root / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Packages" / "Microsoft.MicrosoftPCManager_8wekyb3d8bbwe",
            system_root / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Packages" / "Microsoft.PCManager_8wekyb3d8bbwe",
            system_root / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Windows Master",
            system_root / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Windows Master Store",
            temp_dir / "Windows Master Store",
            temp_dir / "WM Scan Test",
        ]

    def _basic_config_cache_dirs(self):
        removed_paths = []
        errors = []

        for dir_path in self._get_config_cache_dir_paths():
            if not dir_path.exists():
                self.logger.debug(f"Config/Cache Directory Does Not Exist, Skipped: {dir_path}")
                continue

            try:
                shutil.rmtree(dir_path)
                removed_paths.append(str(dir_path))
                self.logger.info(f"Config/Cache Directory Removed Successfully: {dir_path}")
            except Exception as e:
                errors.append((str(dir_path), str(e)))
                self.logger.error(f"An Error Occurred While Removing Config/Cache Directory: {dir_path}\n{e}")

        if removed_paths:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_config_cache_dir_successfully").format(
                    paths="  - " + "\n  - ".join(removed_paths)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_config_cache_dir_error").format(
                    path=path, error=error
                )
            )

    def _basic_config_cache_dirs_with_ownership(self):
        removed_paths = []
        errors = []

        for dir_path in self._get_config_cache_dir_paths():
            if not dir_path.exists():
                self.logger.debug(f"Config/Cache Directory Does Not Exist, Skipped: {dir_path}")
                continue

            try:
                remove_cmd = [
                    self.nsudo_path,
                    "-U:T",
                    "-P:E",
                    "-ShowWindowMode:Hide",
                    "-UseCurrentConsole",
                    str(WindowsUtilities.cmd()),
                    "/C",
                    "RMDIR",
                    "/S",
                    "/Q",
                    str(dir_path)
                ]
                result = subprocess.run(
                    remove_cmd,
                    shell=False,
                    encoding="oem",
                    errors="replace",
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )

                if result.returncode != 0:
                    raise Exception(f"NSudo Return Code: {result.returncode}")

                # Retry existence check to avoid race condition after RMDIR.
                still_exists = True
                for _ in range(3):
                    if not dir_path.exists():
                        still_exists = False
                        break
                    time.sleep(0.3)

                if still_exists:
                    if result.stderr:
                        self._log(
                            self.app_translator.translate("common.stderr") + ":\n" + result.stderr
                        )
                        self.logger.error(f"===== Stderr: =====\n{result.stderr}")
                    raise Exception("Directory still exists after removal attempt.")

                removed_paths.append(str(dir_path))
                self.logger.info(f"Config/Cache Directory Removed Successfully: {dir_path}")
            except Exception as e:
                errors.append((str(dir_path), str(e)))
                self.logger.error(f"An Error Occurred While Removing Config/Cache Directory: {dir_path}\n{e}")

        if removed_paths:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_config_cache_dir_successfully").format(
                    paths="  - " + "\n  - ".join(removed_paths)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_config_cache_dir_error").format(
                    path=path, error=error
                )
            )

    @staticmethod
    def _get_basic_registry_paths():
        return [
            r"SOFTWARE\WOW6432Node\MSPCManager Store",
        ]

    def _basic_registries(self):
        removed_keys = []
        errors = []

        for key_path in self._get_basic_registry_paths():
            try:
                # Check if key exists first.
                key = win32api.RegOpenKeyEx(win32con.HKEY_LOCAL_MACHINE, key_path, 0, win32con.KEY_READ)
                win32api.RegCloseKey(key)
            except win32api.error:
                self.logger.debug(f"Registry Key Does Not Exist, Skipped: {key_path}")
                continue

            try:
                win32api.RegDeleteTree(win32con.HKEY_LOCAL_MACHINE, key_path)
                removed_keys.append(key_path)
                self.logger.info(f"Registry Key Removed Successfully: {key_path}")
            except Exception as e:
                errors.append((key_path, str(e)))
                self.logger.error(f"An Error Occurred While Removing Registry Key: {key_path}\n{e}")

        if removed_keys:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_registries_successfully").format(
                    paths="  - " + "\n  - ".join(removed_keys)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_registries_error").format(
                    path=path, error=error
                )
            )

    def _basic_registries_with_ownership(self):
        removed_keys = []
        errors = []

        for key_path in self._get_basic_registry_paths():
            full_key_path = fr"HKEY_LOCAL_MACHINE\{key_path}"

            try:
                del_cmd = [
                    self.nsudo_path,
                    "-U:T",
                    "-P:E",
                    "-ShowWindowMode:Hide",
                    "-UseCurrentConsole",
                    str(WindowsUtilities.reg()),
                    "delete",
                    full_key_path,
                    "/f"
                ]
                result = subprocess.run(
                    del_cmd,
                    check=False,
                    shell=False,
                    encoding="oem",
                    errors="replace",
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )

                if result.returncode != 0:
                    raise Exception(f"NSudo Return Code: {result.returncode}")

                if result.stderr:
                    raise Exception(f"reg.exe Error: {result.stderr.strip()}")

                removed_keys.append(key_path)
                self.logger.info(f"Registry Key Removed Successfully: {key_path}")
            except Exception as e:
                errors.append((key_path, str(e)))
                self.logger.error(f"An Error Occurred While Removing Registry Key: {key_path}\n{e}")

        if removed_keys:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_registries_successfully").format(
                    paths="  - " + "\n  - ".join(removed_keys)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_registries_error").format(
                    path=path, error=error
                )
            )

    @staticmethod
    def _get_basic_cache_file_specs():
        local_app_data = PathResolver.local_app_data()
        system_root = PathResolver.system_root()

        usage_logs_patterns = [
            "*BGADefMgr*.log",
            "*Microsoft.WIC.PCWndManager.Plugin*.log",
            "*MSPCManager*.log",
            "*MSPCWndManager*.log",
            "*PCMAutoRun*.log",
            "*PCMCheckSum*.log",
        ]
        prefetch_patterns = [
            "*BGADEFMGR*.pf",
            "*CREATEDUMP*.pf",
            "*MICROSOFT.WIC.PCWNDMANAGER*.pf",
            "*MSPCMANAGER*.pf",
            "*MSPCWNDMANAGER*.pf",
            "*PCMAUTORUN*.pf",
            "*PCMCHECKSUM*.pf",
        ]

        return [
            (
                local_app_data / "Microsoft" / "CLR_v4.0" / "UsageLogs",
                usage_logs_patterns
            ),
            (
                system_root / "Prefetch",
                prefetch_patterns
            ),
            (
                system_root / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Microsoft" / "CLR_v4.0" / "UsageLogs",
                usage_logs_patterns
            ),
        ]

    def _basic_cache_files(self):
        removed_files = []
        errors = []

        for dir_path, patterns in self._get_basic_cache_file_specs():
            if not dir_path.exists():
                self.logger.debug(f"Directory Does Not Exist, Skipped: {dir_path}")
                continue

            for pattern in patterns:
                for file_path in dir_path.glob(pattern):
                    try:
                        file_path.unlink()
                        removed_files.append(str(file_path))
                        self.logger.info(f"Cache File Removed Successfully: {file_path}")
                    except Exception as e:
                        errors.append((str(file_path), str(e)))
                        self.logger.error(f"An Error Occurred While Removing Cache File: {file_path}\n{e}")

        if removed_files:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_cache_files_successfully").format(
                    paths="  - " + "\n  - ".join(removed_files)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_cache_files_error").format(
                    path=path, error=error
                )
            )

    def _basic_cache_files_with_ownership(self):
        removed_files = []
        errors = []

        for dir_path, patterns in self._get_basic_cache_file_specs():
            if not dir_path.exists():
                self.logger.debug(f"Directory Does Not Exist, Skipped: {dir_path}")
                continue

            for pattern in patterns:
                for file_path in dir_path.glob(pattern):
                    try:
                        del_cmd = [
                            self.nsudo_path,
                            "-U:T",
                            "-P:E",
                            "-ShowWindowMode:Hide",
                            "-UseCurrentConsole",
                            str(WindowsUtilities.cmd()),
                            "/C",
                            "DEL",
                            "/F",
                            "/Q",
                            str(file_path)
                        ]
                        result = subprocess.run(
                            del_cmd,
                            shell=False,
                            encoding="oem",
                            errors="replace",
                            capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW
                        )

                        if result.returncode != 0:
                            raise Exception(f"NSudo Return Code: {result.returncode}")

                        # Retry existence check to avoid race condition after DEL.
                        still_exists = True
                        for _ in range(3):
                            if not file_path.exists():
                                still_exists = False
                                break
                            time.sleep(0.3)

                        if still_exists:
                            if result.stderr:
                                self._log(
                                    self.app_translator.translate("common.stderr") + ":\n" + result.stderr
                                )
                                self.logger.error(f"===== Stderr: =====\n{result.stderr}")
                            raise Exception("File still exists after removal attempt.")

                        removed_files.append(str(file_path))
                        self.logger.info(f"Cache File Removed Successfully: {file_path}")
                    except Exception as e:
                        errors.append((str(file_path), str(e)))
                        self.logger.error(f"An Error Occurred While Removing Cache File: {file_path}\n{e}")

        if removed_files:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_cache_files_successfully").format(
                    paths="  - " + "\n  - ".join(removed_files)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_basic_cache_files_error").format(
                    path=path, error=error
                )
            )

    @staticmethod
    def _get_advanced_app_package_data_specs():
        local_app_data = PathResolver.local_app_data()
        program_data = PathResolver.program_data()
        program_files = PathResolver.program_files()

        return [
            # (parent_path, glob_pattern)
            # Directories
            (local_app_data / "Packages" / "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe" / "LocalCache", "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            (local_app_data / "Packages" / "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe" / "LocalCache", "MSPCManager_*_8wekyb3d8bbwe"),
            (local_app_data / "Packages" / "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe" / "LocalCache", "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            (program_data / "Microsoft" / "Windows" / "AppRepository" / "Packages", "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            (program_data / "Microsoft" / "Windows" / "AppRepository" / "Packages", "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            (program_data / "Microsoft" / "Windows" / "WindowsApps", "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            (program_data / "Microsoft" / "Windows" / "WindowsApps", "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            (program_data / "Packages", "Microsoft.MicrosoftPCManager_8wekyb3d8bbwe"),
            (program_data / "Packages", "Microsoft.PCManager_8wekyb3d8bbwe"),
            (program_files / "WindowsApps", "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            (program_files / "WindowsApps", "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            # Files
            (program_data / "Microsoft" / "Windows" / "AppRepository", "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe.xml"),
            (program_data / "Microsoft" / "Windows" / "AppRepository", "Microsoft.PCManager_*_8wekyb3d8bbwe.xml"),
            # Files with Wildcard Subfolder
            (local_app_data / "Packages" / "Microsoft.Windows.Search_cw5n1h2txyewy" / "LocalState" / "AppIconCache", "*/Microsoft_MicrosoftPCManager_8wekyb3d8bbwe!App"),
            (local_app_data / "Packages" / "Microsoft.Windows.Search_cw5n1h2txyewy" / "LocalState" / "AppIconCache", "*/Microsoft_PCManager_8wekyb3d8bbwe!App"),
        ]

    def _advanced_app_package_data(self):
        removed_items = []
        errors = []

        for parent_path, pattern in self._get_advanced_app_package_data_specs():
            if not parent_path.exists():
                self.logger.debug(f"Parent Directory Does Not Exist, Skipped: {parent_path}")
                continue

            for item_path in parent_path.glob(pattern):
                try:
                    if item_path.is_dir():
                        remove_cmd = [
                            self.nsudo_path,
                            "-U:T",
                            "-P:E",
                            "-ShowWindowMode:Hide",
                            "-UseCurrentConsole",
                            str(WindowsUtilities.cmd()),
                            "/C",
                            "RMDIR",
                            "/S",
                            "/Q",
                            str(item_path)
                        ]
                    else:
                        remove_cmd = [
                            self.nsudo_path,
                            "-U:T",
                            "-P:E",
                            "-ShowWindowMode:Hide",
                            "-UseCurrentConsole",
                            str(WindowsUtilities.cmd()),
                            "/C",
                            "DEL",
                            "/F",
                            "/Q",
                            str(item_path)
                        ]

                    result = subprocess.run(
                        remove_cmd,
                        shell=False,
                        encoding="oem",
                        errors="replace",
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )

                    if result.returncode != 0:
                        raise Exception(f"NSudo Return Code: {result.returncode}")

                    # Retry existence check to avoid race condition after RMDIR/DEL.
                    still_exists = True
                    for _ in range(3):
                        if not item_path.exists():
                            still_exists = False
                            break
                        time.sleep(0.3)

                    if still_exists:
                        if result.stderr:
                            self._log(
                                self.app_translator.translate("common.stderr") + ":\n" + result.stderr
                            )
                            self.logger.error(f"===== Stderr: =====\n{result.stderr}")
                        raise Exception("Item still exists after removal attempt.")

                    removed_items.append(str(item_path))
                    self.logger.info(f"Application Package Data Removed Successfully: {item_path}")
                except Exception as e:
                    errors.append((str(item_path), str(e)))
                    self.logger.error(f"An Error Occurred While Removing Application Package Data: {item_path}\n{e}")

        if removed_items:
            self._log(
                self.app_translator.translate(
                    "modules.uninstaller.remove_advanced_app_package_data_successfully").format(
                    paths="  - " + "\n  - ".join(removed_items)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_advanced_app_package_data_error").format(
                    path=path, error=error
                )
            )

    @staticmethod
    def _get_hive_name(hive):
        mapping = {
            win32con.HKEY_CURRENT_USER: "HKEY_CURRENT_USER",
            win32con.HKEY_LOCAL_MACHINE: "HKEY_LOCAL_MACHINE",
        }
        return mapping.get(hive, "")

    @staticmethod
    def _get_advanced_registry_specs():
        return [
            # Use ``_*_`` instead of ``_*__`` to match ``_<arch>__`` and ``_neutral_``.

            # (type, root, key_path, pattern)
            # type="value": Delete values whose name matches pattern.

            # Program Compatibility Assistant Store (PCA)
            ("value", win32con.HKEY_CURRENT_USER,
             r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Compatibility Assistant\Store",
             r"C:\Program Files\WindowsApps\Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe\PCManager\MSPCManager.exe"),
            ("value", win32con.HKEY_CURRENT_USER,
             r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Compatibility Assistant\Store",
             r"C:\Program Files\WindowsApps\Microsoft.PCManager_*_8wekyb3d8bbwe\PCManager\MSPCManager.exe"),

            # type="key": Delete subkeys whose name matches pattern.

            # AppContainer Capability Authorization
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\SecurityManager\CapAuthz\ApplicationsEx",
             "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\SecurityManager\CapAuthz\ApplicationsEx",
             "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            # AppModel Package Repository
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\PackageRepository\Packages",
             "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\PackageRepository\Packages",
             "Microsoft.PCManager_*_8wekyb3d8bbwe"),
            # AppX All-User Store
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\Appx\AppxAllUserStore\Applications",
             "Microsoft.MicrosoftPCManager_*_8wekyb3d8bbwe"),
            ("key", win32con.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\Appx\AppxAllUserStore\Applications",
             "Microsoft.PCManager_*_8wekyb3d8bbwe"),
        ]

    def _advanced_registries(self, safe_clean=False):
        specs = self._get_advanced_registry_specs()
        if safe_clean:
            specs = [spec for spec in specs if spec[1] == win32con.HKEY_CURRENT_USER]

        removed_items, errors = self._advanced_registries_in_process(specs)
        self._log_advanced_registry_result(removed_items, errors)

    def _advanced_registries_in_process(self, specs):
        removed_items = []
        errors = []

        for spec_type, root, key_path, pattern in specs:
            # Deleting a registry value requires KEY_SET_VALUE,
            # and a read-only handle will directly trigger Access Denied.
            access = win32con.KEY_READ | (win32con.KEY_SET_VALUE if spec_type == "value" else 0)

            try:
                key = win32api.RegOpenKeyEx(root, key_path, 0, access)
            except win32api.error:
                self.logger.debug(f"Registry Key Does Not Exist, Skipped: {key_path}")
                continue

            try:
                if spec_type == "value":
                    index = 0
                    while True:
                        try:
                            value_name, _, _ = win32api.RegEnumValue(key, index)
                        except win32api.error as e:
                            # 259 is for reporting errors such as the end of enumeration or insufficient permissions.
                            if e.winerror != 259:
                                raise
                            break

                        if fnmatch.fnmatch(value_name, pattern):
                            try:
                                win32api.RegDeleteValue(key, value_name)
                                removed_items.append(f"{key_path} ({value_name})")
                                self.logger.info(f"Registry Value Removed Successfully: {value_name}")
                                # After deletion, subsequent values will move forward, and the index remains unchanged.
                                continue
                            except win32api.error as e:
                                errors.append((f"{key_path} ({value_name})", str(e)))
                                self.logger.error(f"An Error Occurred While Removing Registry Value: {value_name}\n{e}")
                        index += 1
                else:  # "key"
                    index = 0
                    while True:
                        try:
                            subkey_name = win32api.RegEnumKey(key, index)
                        except win32api.error as e:
                            # 259 is for reporting errors such as the end of enumeration or insufficient permissions.
                            if e.winerror != 259:
                                raise
                            break

                        if not fnmatch.fnmatch(subkey_name, pattern):
                            index += 1
                            continue

                        full_subkey = fr"{key_path}\{subkey_name}"
                        # RegDeleteTree deletes through the root handle,
                        # first releasing the parent key to avoid dangling handles.
                        win32api.RegCloseKey(key)
                        removed = False
                        try:
                            win32api.RegDeleteTree(root, full_subkey)
                            removed_items.append(full_subkey)
                            self.logger.info(f"Registry Subkey Removed Successfully: {full_subkey}")
                            removed = True
                        except Exception as e:
                            errors.append((full_subkey, str(e)))
                            self.logger.error(f"An Error Occurred While Removing Registry Subkey: {full_subkey}\n{e}")
                        key = win32api.RegOpenKeyEx(root, key_path, 0, access)
                        # After successful deletion, move the subkey forward and rescan from the beginning;
                        # if it fails, skip this item to avoid repeatedly retrying the same key.
                        index = 0 if removed else index + 1
            except Exception as e:
                errors.append((key_path, str(e)))
                self.logger.error(f"An Error Occurred While Removing Advanced Registry: {key_path}\n{e}")
            finally:
                try:
                    win32api.RegCloseKey(key)
                except win32api.error:
                    pass

        return removed_items, errors

    def _log_advanced_registry_result(self, removed_items, errors):
        if removed_items:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_advanced_registries_successfully").format(
                    paths="  - " + "\n  - ".join(removed_items)
                )
            )

        for path, error in errors:
            self._log(
                self.app_translator.translate("modules.uninstaller.remove_advanced_registries_error").format(
                    path=path, error=error
                )
            )

    def _advanced_registries_with_ownership(self, safe_clean=False):
        removed_items = []
        errors = []

        specs = self._get_advanced_registry_specs()
        if safe_clean:
            specs = [spec for spec in specs if spec[1] == win32con.HKEY_CURRENT_USER]

        # NSudo runs as TrustedInstaller, HKCU will point to its own hive,
        # and user-level items can only be handled within the process.
        user_specs = [spec for spec in specs if spec[1] != win32con.HKEY_LOCAL_MACHINE]
        if user_specs:
            user_removed, user_errors = self._advanced_registries_in_process(user_specs)
            removed_items.extend(user_removed)
            errors.extend(user_errors)

        for spec_type, root, key_path, pattern in specs:
            if root != win32con.HKEY_LOCAL_MACHINE:
                continue

            hive_name = self._get_hive_name(root)
            full_path = fr"{hive_name}\{key_path}"

            try:
                key = win32api.RegOpenKeyEx(root, key_path, 0, win32con.KEY_READ)
            except win32api.error:
                self.logger.debug(f"Registry Key Does Not Exist, Skipped: {key_path}")
                continue

            try:
                if spec_type == "value":
                    index = 0
                    while True:
                        try:
                            value_name, _, _ = win32api.RegEnumValue(key, index)
                        except win32api.error as e:
                            # 259 is for reporting errors such as the end of enumeration or insufficient permissions.
                            if e.winerror != 259:
                                raise
                            break

                        if fnmatch.fnmatch(value_name, pattern):
                            del_cmd = [
                                self.nsudo_path,
                                "-U:T",
                                "-P:E",
                                "-ShowWindowMode:Hide",
                                "-UseCurrentConsole",
                                str(WindowsUtilities.reg()),
                                "delete",
                                full_path,
                                "/v",
                                value_name,
                                "/f"
                            ]
                            result = subprocess.run(
                                del_cmd,
                                check=False,
                                shell=False,
                                encoding="oem",
                                errors="replace",
                                capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW
                            )
                            if result.returncode != 0:
                                raise Exception(f"NSudo Return Code: {result.returncode}")
                            if result.stderr:
                                raise Exception(f"reg.exe Error: {result.stderr.strip()}")
                            removed_items.append(f"{key_path} ({value_name})")
                            self.logger.info(f"Registry Value Removed Successfully: {value_name}")
                            index = 0
                            continue
                        index += 1
                else:  # "key"
                    index = 0
                    while True:
                        try:
                            subkey_name = win32api.RegEnumKey(key, index)
                        except win32api.error as e:
                            # 259 is for reporting errors such as the end of enumeration or insufficient permissions.
                            if e.winerror != 259:
                                raise
                            break

                        if fnmatch.fnmatch(subkey_name, pattern):
                            subkey_full_path = fr"{full_path}\{subkey_name}"
                            del_cmd = [
                                self.nsudo_path,
                                "-U:T",
                                "-P:E",
                                "-ShowWindowMode:Hide",
                                "-UseCurrentConsole",
                                str(WindowsUtilities.reg()),
                                "delete",
                                subkey_full_path,
                                "/f"
                            ]
                            result = subprocess.run(
                                del_cmd,
                                check=False,
                                shell=False,
                                encoding="oem",
                                errors="replace",
                                capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW
                            )
                            if result.returncode != 0:
                                raise Exception(f"NSudo Return Code: {result.returncode}")
                            if result.stderr:
                                raise Exception(f"reg.exe Error: {result.stderr.strip()}")
                            removed_items.append(fr"{key_path}\{subkey_name}")
                            self.logger.info(f"Registry Subkey Removed Successfully: {subkey_name}")
                            win32api.RegCloseKey(key)
                            key = win32api.RegOpenKeyEx(root, key_path, 0, win32con.KEY_READ)
                            index = 0
                            continue
                        index += 1
            except Exception as e:
                errors.append((key_path, str(e)))
                self.logger.error(f"An Error Occurred While Removing Advanced Registry: {key_path}\n{e}")
            finally:
                try:
                    win32api.RegCloseKey(key)
                except win32api.error:
                    pass

        self._log_advanced_registry_result(removed_items, errors)
