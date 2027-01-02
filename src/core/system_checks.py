import ctypes
import os
import platform
import re
import subprocess
import sys
import winreg
from ctypes import wintypes
from xml.etree import ElementTree

import pefile

from .app_logger import AppLogger
from .path_resolver import PathResolver, WindowsUtilities


class PrerequisiteChecks:
    app_translator = None
    _suppressed = False

    @staticmethod
    def set_suppressed(value):
        PrerequisiteChecks._suppressed = value

    @staticmethod
    def check_admin_approval_mode():
        if PrerequisiteChecks._suppressed:
            return False
        try:
            # Check Windows Current Build Number
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as version_key:
                current_build_number = int(winreg.QueryValueEx(version_key, "CurrentBuildNumber")[0])
                # Launched in 27718/27764, added in 26120.4520, removed after br_release.
                if current_build_number < 26100:
                    return False

            # Check Administrator Protection Status
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System") as policy_key:
                admin_approval_mode = int(winreg.QueryValueEx(policy_key, "TypeOfAdminApprovalMode")[0])
                # Enabled
                if admin_approval_mode == 2:
                    return True
                # Disabled
                else:
                    return False
        except (FileNotFoundError, OSError, ValueError):
            return False

    @staticmethod
    def check_if_long_paths_enabled():
        if PrerequisiteChecks._suppressed:
            return True
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
                long_paths_enabled = int(winreg.QueryValueEx(key, "LongPathsEnabled")[0])
                # Enabled
                if long_paths_enabled == 1:
                    return True
                # Disabled or Unknown
                else:
                    return False
        except (FileNotFoundError, ValueError, OSError):
            return False

    @staticmethod
    def check_if_windows_nt():
        if PrerequisiteChecks._suppressed:
            return True
        check_uname = [
            os.name == "nt",
            platform.system() == "Windows",
            platform.release() == "NT",
            sys.platform.startswith("win"),
            os.environ.get("OS") == "Windows_NT",
            hasattr(sys, "getwindowsversion")
        ]

        if any(check_uname):
            return True
        return False

    @staticmethod
    def check_os_architecture():
        machine = platform.machine()
        if machine == "ARM64":
            return "ARM64"
        elif machine == "AMD64":
            return "x64"
        return machine

    @staticmethod
    def check_windows_minimum_requirements():
        if PrerequisiteChecks._suppressed:
            return True
        try:
            # Check if Windows meets Microsoft PC Manager Minimum Requirements
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
                current_build_number = winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
                # Meet Requirements
                if int(current_build_number) >= 19042:
                    return True
                # Does Not Meet Requirements
                else:
                    return False
        except (FileNotFoundError, ValueError, OSError):
            return None

    @staticmethod
    def check_windows_server_levels(check_type="is_windows_server_core"):
        """
        SUPPORTS PARAMETERS:

        1. `is_windows_server_core`: Checks if the Windows Server installation type is Core. (Default)
        2. `is_windows_server`: Checks if the Windows installation is any type of Windows Server (including both Server Core and Desktop Experience).

        --------------------------------------------------

        USAGE EXAMPLE (Using `is_windows_server_core` Has the Same Effect as Not Providing the Parameter):

        if PrerequisiteChecks.check_windows_server_levels(check_type="is_windows_server"):
            return True # Windows Server
        """
        if PrerequisiteChecks._suppressed:
            return False
        try:
            # Check if InstallationType is Server or Server Core
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as installation_type_key:
                installation_type = winreg.QueryValueEx(installation_type_key, "InstallationType")[0]

                if check_type == "is_windows_server":
                    return "Server" in installation_type

                # Server Core
                if "Server Core" in installation_type:
                    return True
                # Not Server
                if installation_type != "Server":
                    return False

            # Check if ClientExperienceEnabled Exists
            # (Secondary Confirmation if Installation Type is Desktop Experience)
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                    r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Server") as client_experience_enabled_key:
                    winreg.QueryValueEx(client_experience_enabled_key, "ClientExperienceEnabled")
                    # Desktop Experience
                    return False
            # Server Core
            except FileNotFoundError:
                return True
        # Desktop Experience
        except (OSError, ValueError):
            return False

    @staticmethod
    def get_windows_installation_information():
        def read_reg_value(reg_key, value_name):
            try:
                value = winreg.QueryValueEx(reg_key, value_name)[0]
            except OSError as exc:
                AppLogger.get_logger().debug(
                    "Failed to Read Registry Value %s: %s",
                    value_name,
                    exc,
                )
                return None
            if value is None:
                return None
            value_text = str(value).strip()
            return value_text or None

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
                display_version = read_reg_value(key, "DisplayVersion")
                edition_id = read_reg_value(key, "EditionID")
                build_lab_ex = read_reg_value(key, "BuildLabEx")
                lcu_ver = read_reg_value(key, "LCUVer")
                major_version = read_reg_value(key, "CurrentMajorVersionNumber")
                minor_version = read_reg_value(key, "CurrentMinorVersionNumber")
                current_build = read_reg_value(key, "CurrentBuild")
                if current_build is None:
                    # Fallback to CurrentBuildNumber if CurrentBuild is not available.
                    current_build = read_reg_value(key, "CurrentBuildNumber")
                ubr = read_reg_value(key, "UBR")

                build_ver = None
                if current_build is not None:
                    if major_version is not None and minor_version is not None:
                        build_ver = f"{major_version}.{minor_version}.{current_build}"
                    else:
                        build_ver = current_build
                    if ubr is not None:
                        build_ver = f"{build_ver}.{ubr}"

        except OSError as exc:
            AppLogger.get_logger().warning(
                "Failed to Read Windows Installation Information from the Registry: %s",
                exc,
            )
            return None

        # Prioritize displaying LCUVer. If LCUVer is available and differs from
        # the build version of the four parts, log both versions.
        win_ver = lcu_ver if lcu_ver is not None else build_ver
        if (
            lcu_ver is not None
            and major_version is not None
            and minor_version is not None
            and current_build is not None
            and ubr is not None
            and lcu_ver != build_ver
        ):
            AppLogger.get_logger().warning(
                "LCUVer (%s) differs from the build-derived version (%s).",
                lcu_ver,
                build_ver,
            )

        # Get Windows Feature Experience Pack Version
        win_feat_exp_pak_ver = None
        try:
            manifest_path = PathResolver.system_root() / "SystemApps" / "MicrosoftWindows.Client.CBS_cw5n1h2txyewy" / "appxmanifest.xml"
            manifest_root = ElementTree.parse(manifest_path).getroot()
            # Locate the manifest identity by local name to avoid namespace prefix affecting parsing.
            identity = None
            for element in manifest_root:
                if element.tag.rsplit("}", 1)[-1] == "Identity":
                    identity = element
                    break
            if identity is not None:
                win_feat_exp_pak_ver = (identity.get("Version") or "").strip() or None
        except (OSError, ElementTree.ParseError, LookupError, ValueError) as exc:
            AppLogger.get_logger().debug(
                "Failed to Read the Windows Feature Experience Pack Version: %s",
                exc,
            )

        first_line_parts = ["Microsoft Windows"]
        if display_version:
            first_line_parts.append(display_version)
        if win_ver:
            first_line_parts.append(win_ver)
        if edition_id:
            first_line_parts.append(edition_id)
        if len(first_line_parts) == 1 and build_lab_ex is None and win_feat_exp_pak_ver is None:
            AppLogger.get_logger().debug("No usable Windows installation information is available.")
            return None

        lines = [" ".join(first_line_parts)]
        if build_lab_ex is not None:
            lines.append(build_lab_ex)
        if win_feat_exp_pak_ver is not None:
            label = PrerequisiteChecks.app_translator.translate("core.windows_feature_experience_pack")
            lines.append(f"{label} {win_feat_exp_pak_ver}")
        return "\n".join(lines)

class OptionalChecks:
    _suppressed = False
    logger = AppLogger.get_logger()
    _utilities_availability_cache = {}

    @staticmethod
    def set_suppressed(value):
        OptionalChecks._suppressed = value

    DEFAULT_UTILITIES = [
        "cmd.exe", "Dism.exe", "powershell.exe", "reg.exe",
        "sc.exe", "sfc.exe", "taskkill.exe"
    ]

    @staticmethod
    def check_narrator_status():
        """
        SPI_GETSCREENREADER:
        https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-systemparametersinfow
        """
        if OptionalChecks._suppressed:
            return False
        try:
            # Use System Accessibility State
            screen_reader_running = wintypes.BOOL()
            success = ctypes.windll.user32.SystemParametersInfoW(
                0x0046,
                0,
                ctypes.byref(screen_reader_running),
                0
            )

            if success and bool(screen_reader_running.value):
                return True

            # Fallback: detect Narrator by process name for apps that do not set SPI state.
            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)
                ]

            # TH32CS_SNAPPROCESS = 0x00000002
            h_process_snap = ctypes.windll.kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
            if h_process_snap == -1:
                return False

            pe32 = PROCESSENTRY32W()
            pe32.dwSize = ctypes.sizeof(PROCESSENTRY32W)

            if not ctypes.windll.kernel32.Process32FirstW(h_process_snap, ctypes.byref(pe32)):
                ctypes.windll.kernel32.CloseHandle(h_process_snap)
                return False

            screen_reader_targets = ("jfw", "narrator", "nvda", "zit")

            while True:
                exe_file = pe32.szExeFile.lower()
                if any(target in exe_file for target in screen_reader_targets):
                    ctypes.windll.kernel32.CloseHandle(h_process_snap)
                    return True
                if not ctypes.windll.kernel32.Process32NextW(h_process_snap, ctypes.byref(pe32)):
                    break

            ctypes.windll.kernel32.CloseHandle(h_process_snap)
            return False
        except Exception:
            return False

    @staticmethod
    def check_windows_utilities_availability(target_utility=None, suppress_complete_log=False):
        """Check availability of Windows utilities.

        target_utility accepts a comma/whitespace-separated string, a list or
        tuple of names, or a single value converted to str. When target_utility
        is None, DEFAULT_UTILITIES is checked. An explicitly empty target_utility
        requests no checks and returns True. Set suppress_complete_log to True
        to omit the success message when all checks pass.

        USAGE EXAMPLE:

        1. Check Utilities
        if OptionalChecks.check_windows_utilities_availability(target_utility=["cmd.exe", "Dism.exe"]):
            return True # cmd.exe & Dism.exe is available.
        else:
            return False # cmd.exe and/or Dism.exe is not available.

        2. Suppress Complete Log Message
        if OptionalChecks.check_windows_utilities_availability(suppress_complete_log=True):
            return True # All utilities are available, but no log message will be shown.
        """
        if OptionalChecks._suppressed:
            return True

        # List of Utilities to Check
        if target_utility is not None:
            if isinstance(target_utility, str):
                # Supports Separating with Commas or Spaces
                utilities = [u.strip() for u in re.split(r"[,\s]+", target_utility) if u.strip()]
            elif isinstance(target_utility, (list, tuple)):
                utilities = [str(u) for u in target_utility]
            else:
                utilities = [str(target_utility)]
        else:
            # Default List of Utilities
            utilities = OptionalChecks.DEFAULT_UTILITIES

        # Remove duplicates based on lowercase names and generate cache keys
        # to avoid duplicate checks caused by case differences.
        unique_names = {}
        for name in utilities:
            unique_names.setdefault(name.lower(), name)
        utilities = list(unique_names.values())

        # Caches availability results per normalized utility set for the process
        # lifetime, so repeated checks do not spawn child processes again.
        cache_key = tuple(sorted(unique_names))
        if cache_key in OptionalChecks._utilities_availability_cache:
            return OptionalChecks._utilities_availability_cache[cache_key]
        if not utilities:
            OptionalChecks._utilities_availability_cache[cache_key] = True
            return True

        found_utilities = {}
        all_checks_passed = True

        # Find Utilities (System32 full path via WindowsUtilities, no PATH dependency)
        for utility in utilities:
            path = WindowsUtilities.path(utility)
            if path.is_file():
                found_utilities[utility] = path
            else:
                OptionalChecks.logger.warning(f"Utility Not Found: {utility}")
                all_checks_passed = False

        if not found_utilities:
            OptionalChecks.logger.error("No utilities found.")

        # Check Availability
        # Ignored Not Found Utilities
        for utility, path in found_utilities.items():
            try:
                # Capture in bytes (not text=True).
                # Python 3.15 uses UTF-8 output by default,
                # and non-UTF-8 bytes will cause stdout to be None.
                result = subprocess.run([path, "/?"], shell=False, capture_output=True,
                                        creationflags=subprocess.CREATE_NO_WINDOW, timeout=5.0)

                if not result.stdout and not result.stderr:
                    OptionalChecks.logger.warning(f"Utility {utility} is not available (empty output).")
                    all_checks_passed = False
            except subprocess.TimeoutExpired:
                OptionalChecks.logger.warning(f"Utility {utility} check TIMED OUT (likely hung or corrupted).")
                all_checks_passed = False
            except Exception as e:
                OptionalChecks.logger.warning(f"Utility {utility} Check Failed: {e}")
                all_checks_passed = False

        if all_checks_passed and not suppress_complete_log:
            OptionalChecks.logger.info("All utilities availability check completed. No issues found.")

        OptionalChecks._utilities_availability_cache[cache_key] = all_checks_passed
        return all_checks_passed

    @staticmethod
    def check_windows_utilities_version():
        if OptionalChecks._suppressed:
            return {}
        utilities_versions = {}

        for utility in OptionalChecks.DEFAULT_UTILITIES:
            path = WindowsUtilities.path(utility)
            if path.is_file():
                try:
                    pe = pefile.PE(str(path))
                    try:
                        if hasattr(pe, "VS_FIXEDFILEINFO"):
                            ver_info = pe.VS_FIXEDFILEINFO[0]
                            ms = ver_info.FileVersionMS
                            ls = ver_info.FileVersionLS
                            version = f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
                            utilities_versions[utility] = version
                    finally:
                        pe.close()
                except Exception as e:
                    OptionalChecks.logger.warning(f"Failed to Get Version for {utility}: {e}")
            else:
                OptionalChecks.logger.warning(f"Utility Not Found for Version Check: {utility}")

        if utilities_versions:
            formatted = "\n".join(
                f"    {k.ljust(15)}: {v}" for k, v in utilities_versions.items()
            )
            OptionalChecks.logger.info(f"Windows Utilities Versions:\n{formatted}")

        return utilities_versions
