"""Path Resolution Fallback Chain

Known Folder API > Hardcoded Default:
- Resolve via the Win32 Known Folder API (SHGetKnownFolderPath, ctypes → shell32).
- If the lookup returns nothing or raises, log a warning and fall back to a hardcoded
  default based on the system drive; exceptions are never propagated to callers.

KNOWNFOLDERID Ref: https://learn.microsoft.com/windows/win32/shell/knownfolderid
"""

import ctypes
import functools
import os
import shutil
from ctypes import wintypes
from pathlib import Path


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]


def _guid_from_string(guid: str) -> _GUID:
    # GUID Struct, E.g., "F38BF404-1D43-42F2-9305-67DE0B28FC23" (%SystemRoot%)
    parts = guid.strip("{}").split("-")
    return _GUID(
        int(parts[0], 16),
        int(parts[1], 16),
        int(parts[2], 16),
        (wintypes.BYTE * 8)(*bytes.fromhex(parts[3] + parts[4])),
    )


_shell32 = ctypes.windll.shell32
_shell32.SHGetKnownFolderPath.argtypes = [
    ctypes.POINTER(_GUID),
    wintypes.DWORD,
    wintypes.HANDLE,
    ctypes.POINTER(ctypes.c_wchar_p),
]
_shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT

_ole32 = ctypes.windll.ole32
# Explicitly declare c_void_p to prevent pointers from being truncated to 32 bits on 64-bit OS.
_ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
_ole32.CoTaskMemFree.restype = None


class PathResolver:
    """Resolver for key Windows system paths (Known Folder API → hardcoded fallback)."""

    # Known Folder GUIDs (KNOWNFOLDERID)
    _FOLDERID_LOCAL_APP_DATA = "F1B32785-6FBA-4FCF-9D55-7B8E7F157091"
    _FOLDERID_PROFILE = "5E6C858F-0E22-4760-9AFE-EA3317B67173"
    _FOLDERID_PROGRAM_DATA = "62AB5D82-FDC1-4DC3-A9DD-070D1D495D97"
    _FOLDERID_PROGRAM_FILES = "905e63b6-c1bf-494e-b29c-65b732d3d21a"
    _FOLDERID_PROGRAM_FILES_X86 = "7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E"
    _FOLDERID_PUBLIC_DESKTOP = "C4AA340D-F20F-4863-AFEF-F87EF2E6BA25"
    _FOLDERID_SYSTEM = "1AC14E77-02E7-4E5D-B744-2EB1AE5198B7"
    _FOLDERID_USER_DESKTOP = "B4BFCC3A-DB2C-424C-B029-7FE99A87C641"
    _FOLDERID_WINDOWS = "F38BF404-1D43-42F2-9305-67DE0B28FC23"

    @staticmethod
    def _known_folder(guid: str):
        """Query a Known Folder path via SHGetKnownFolderPath (shell32, ctypes)."""
        folder_id = _guid_from_string(guid)
        path_ptr = ctypes.c_wchar_p()
        hr = _shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(path_ptr)
        )
        if hr != 0:
            return None
        try:
            path = path_ptr.value
            return Path(path) if path else None
        finally:
            _ole32.CoTaskMemFree(ctypes.cast(path_ptr, ctypes.c_void_p))

    @staticmethod
    def _resolve(known_folder_guid, fallback):
        """Resolve a path using the Known Folder API, then a hardcoded fallback."""
        try:
            path = PathResolver._known_folder(known_folder_guid)
        except Exception as e:
            from .app_logger import AppLogger

            AppLogger.get_logger().warning(
                f"Known Folder ID Lookup Failed: {known_folder_guid} ({e}), Using Fallback",
                exc_info=True,
            )
            return fallback()
        if path:
            return path
        return fallback()

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def local_app_data():
        """Current user's local application data (e.g. C:\\Users\\<user>\\AppData\\Local)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_LOCAL_APP_DATA,
            lambda: Path.home() / "AppData" / "Local",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def program_data():
        """Common application data directory (e.g. C:\\ProgramData)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_PROGRAM_DATA,
            lambda: PathResolver.system_drive() / "ProgramData",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def program_files():
        """64-bit Program Files directory (e.g. C:\\Program Files)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_PROGRAM_FILES,
            lambda: PathResolver.system_drive() / "Program Files",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def program_files_x86():
        """32-bit Program Files directory (e.g. C:\\Program Files (x86))."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_PROGRAM_FILES_X86,
            lambda: PathResolver.system_drive() / "Program Files (x86)",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def public_desktop():
        """Public desktop directory (e.g. C:\\Users\\Public\\Desktop)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_PUBLIC_DESKTOP,
            lambda: PathResolver.system_drive() / "Users" / "Public" / "Desktop",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def system32():
        """System32 directory (e.g. C:\\Windows\\System32)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_SYSTEM,
            lambda: PathResolver.system_root() / "System32",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def system_drive():
        """System drive root (e.g. Path('C:\\'))."""
        # Must return a path with a root: Path("C:") / "ProgramData" would
        # become the drive-relative "C:ProgramData" (loses the separator).
        drive = os.environ.get("SystemDrive", "C:")
        return Path(drive + os.sep)

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def system_root():
        """Windows directory (e.g. C:\\Windows)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_WINDOWS,
            lambda: PathResolver.system_drive() / "Windows",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def user_desktop():
        """Current user's desktop directory (e.g. C:\\Users\\<user>\\Desktop)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_USER_DESKTOP,
            lambda: PathResolver.user_profile() / "Desktop",
        )

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def user_profile():
        """Current user's profile directory (e.g. C:\\Users\\<user>)."""
        return PathResolver._resolve(
            PathResolver._FOLDERID_PROFILE,
            lambda: Path.home(),
        )


class WindowsUtilities:
    """Builder for full paths to built-in Windows utilities.

    Known utilities are resolved directly to their full paths under System32 via
    the mapping table (no PATH dependency); unknown utilities fall back to a PATH
    search (shutil.which); if still not found, the bare name is returned as-is.
    """

    # File names under System32 (keys are in lowercase, with file extensions).
    _RELATIVE_PATHS = {
        "dism.exe": "Dism.exe",
        "cmd.exe": "cmd.exe",
        "reg.exe": "reg.exe",
        "sc.exe": "sc.exe",
        "sfc.exe": "sfc.exe",
        "taskkill.exe": "taskkill.exe",
        "powershell.exe": r"WindowsPowerShell\v1.0\powershell.exe",
    }

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def path(name):
        """Return the full path of a built-in Windows utility."""
        key = Path(name).name.lower()
        if not key.endswith(".exe"):
            key += ".exe"
        relative = WindowsUtilities._RELATIVE_PATHS.get(key)
        if relative is not None:
            return PathResolver.system32() / relative
        found = shutil.which(Path(name).name)
        if found:
            return Path(found)
        return Path(name)

    @staticmethod
    def dism():
        return WindowsUtilities.path("Dism.exe")

    # Windows PowerShell
    @staticmethod
    def powershell():
        return WindowsUtilities.path("powershell.exe")

    @staticmethod
    def cmd():
        return WindowsUtilities.path("cmd.exe")

    @staticmethod
    def reg():
        return WindowsUtilities.path("reg.exe")
