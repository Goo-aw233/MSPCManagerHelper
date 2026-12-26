import subprocess
import winreg
from tkinter import messagebox

from core import WindowsUtilities


class EnableLongPaths:
    """
    Maximum Path Length Limitation
    https://learn.microsoft.com/windows/win32/fileio/maximum-file-path-limitation
    """
    REGISTRY_PATH = r"SYSTEM\CurrentControlSet\Control\FileSystem"
    VALUE_NAME = "LongPathsEnabled"

    @staticmethod
    def set_long_paths_enabled(enabled, logger=None, log_file_path=None, app_translator=None):
        target_value = 1 if enabled else 0
        reg_path = EnableLongPaths.REGISTRY_PATH
        value_name = EnableLongPaths.VALUE_NAME

        def set_with_winreg():
            logger.info(f"Setting {value_name} to {target_value} via winreg.")
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path, 0,
                                    winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
                    try:
                        winreg.QueryValueEx(key, value_name)
                        logger.info(f"{value_name} exists, will set to {target_value}.")
                    except FileNotFoundError:
                        logger.info(f"{value_name} does not exist, will create.")
                    winreg.SetValueEx(key, value_name, 0, winreg.REG_DWORD, target_value)
            except Exception as winreg_error:
                logger.error(f"Failed to Open or Set Registry Value: {winreg_error}")
                raise

        def set_with_reg_exe():
            logger.info(f"Setting {value_name} to {target_value} via reg.exe.")
            check_cmd = [
                str(WindowsUtilities.reg()), "query",
                fr"HKEY_LOCAL_MACHINE\{reg_path}",
                "/v", value_name
            ]
            try:
                subprocess.run(check_cmd, check=True, shell=False, encoding="oem", errors="replace", capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
                logger.info(f"{value_name} exists, will set to {target_value}.")
            except subprocess.CalledProcessError:
                logger.info(f"{value_name} does not exist, will create.")

            set_cmd = [
                str(WindowsUtilities.reg()), "add",
                fr"HKEY_LOCAL_MACHINE\{reg_path}",
                "/v", value_name,
                "/t", "REG_DWORD",
                "/d", str(target_value),
                "/f"
            ]
            try:
                subprocess.run(set_cmd, check=True, shell=False, encoding="oem", errors="replace", capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
                logger.info(f"Successfully set {value_name} to {target_value} via reg.exe.")
            except subprocess.CalledProcessError as reg_exe_error:
                logger.error(f"Failed to Add or Set Registry Value via reg.exe: {reg_exe_error}")
                raise

        methods = [
            set_with_winreg,
            set_with_reg_exe
        ]

        last_error = None
        for method in methods:
            try:
                method()
                logger.info(f"Successfully set {value_name} to {target_value} via {method.__name__}.")
                return True
            except Exception as e:
                last_error = e
                logger.warning(f"{method.__name__} Failed to Set {value_name}: {e}")
                continue
        logger.error(f"All methods failed to set {value_name} to {target_value}.")

        error_details = [f"Exception: {last_error}"]
        if hasattr(last_error, "stdout") and last_error.stdout:
            error_details.append(f"{'=' * 20} Stdout {'=' * 20}\n{last_error.stdout.strip()}")
        if hasattr(last_error, "stderr") and last_error.stderr:
            error_details.append(f"{'=' * 20} Stderr {'=' * 20}\n{last_error.stderr.strip()}")
        logger.error("\n".join(error_details))

        messagebox.showerror(
            app_translator.translate("common.error"),
            app_translator.translate("handlers.set_long_paths_error").format(log_file_path=log_file_path)
        )
        return False
