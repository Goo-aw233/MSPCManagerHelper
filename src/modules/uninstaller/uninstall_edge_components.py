import re
import shutil
import subprocess
from pathlib import Path

from core import (
    AdvancedStartup,
    PathResolver
)


class UninstallEdgeComponents:
    SCOPE_USER = "user"
    SCOPE_GLOBAL = "global"

    _COMPONENTS = {
        "edge": {
            "dir_name": "Edge",
            "msedge_switch": "--msedge",
            "component_label": "Microsoft Edge",
            "key_prefix": "edge",
        },
        "webview2": {
            "dir_name": "EdgeWebView",
            "msedge_switch": "--msedgewebview",
            "component_label": "Microsoft Edge WebView2 Runtime",
            "key_prefix": "webview2",
        },
    }

    _PREVIEW_CHANNEL_DIR_NAMES = {
        SCOPE_USER: ("Edge Beta", "Edge Dev", "Edge SxS"),
        SCOPE_GLOBAL: ("Edge Beta", "Edge Dev"),
    }

    @staticmethod
    def _version_key(version_dir_name):
        return [int(p) for p in re.findall(r"\d+", version_dir_name)]

    @staticmethod
    def _find_latest_setup(base_dir):
        app_dir = Path(base_dir) / "Application"
        if not app_dir.is_dir():
            return None, []
        # Only treat folders whose name contains a version as version dirs.
        version_dirs = [d for d in app_dir.iterdir()
                        if d.is_dir() and UninstallEdgeComponents._version_key(d.name)]
        if not version_dirs:
            return None, []
        # A version-named folder can be a leftover without Installer\setup.exe;
        # picking the highest one blindly would block a valid older install.
        version_dirs_with_setup = [d for d in version_dirs if (d / "Installer" / "setup.exe").is_file()]
        if not version_dirs_with_setup:
            return None, version_dirs
        latest = max(version_dirs_with_setup, key=lambda d: UninstallEdgeComponents._version_key(d.name))
        setup_exe = latest / "Installer" / "setup.exe"
        return str(setup_exe), version_dirs

    @staticmethod
    def _find_latest_setup_exe(base_dir):
        setup_exe, _ = UninstallEdgeComponents._find_latest_setup(base_dir)
        return setup_exe

    @staticmethod
    def _install_base_dir(component, scope):
        cfg = UninstallEdgeComponents._COMPONENTS[component]
        if scope == UninstallEdgeComponents.SCOPE_USER:
            return PathResolver.local_app_data() / "Microsoft" / cfg["dir_name"]
        return PathResolver.program_files_x86() / "Microsoft" / cfg["dir_name"]

    @staticmethod
    def _find_edgeupdate_path(scope):
        if scope == UninstallEdgeComponents.SCOPE_USER:
            base_dir = PathResolver.local_app_data() / "Microsoft" / "EdgeUpdate"
        else:
            base_dir = PathResolver.program_files_x86() / "Microsoft" / "EdgeUpdate"
        candidate = base_dir / "MicrosoftEdgeUpdate.exe"
        return candidate if candidate.is_file() else None

    @staticmethod
    def is_component_available(component, scope):
        if component == "edgeupdate":
            return UninstallEdgeComponents._find_edgeupdate_path(scope) is not None
        base_dir = UninstallEdgeComponents._install_base_dir(component, scope)
        return UninstallEdgeComponents._find_latest_setup_exe(base_dir) is not None

    @staticmethod
    def find_installed_preview_channels(scope):
        base_dir = (PathResolver.local_app_data()
                    if scope == UninstallEdgeComponents.SCOPE_USER
                    else PathResolver.program_files_x86())
        microsoft_dir = base_dir / "Microsoft"
        return [name for name in UninstallEdgeComponents._PREVIEW_CHANNEL_DIR_NAMES[scope]
                if (microsoft_dir / name).is_dir()]

    def __init__(self, logger, app_translator, log_callback, force_uninstall=False, clean_user_data=False,
                 uninstall_user=False, uninstall_global=False,
                 uninstall_edge=False, uninstall_webview2=False, uninstall_edgeupdate=False):
        self.logger = logger
        self.app_translator = app_translator
        self.log_callback = log_callback
        self.force_uninstall = force_uninstall
        self.clean_user_data = clean_user_data
        self.uninstall_user = uninstall_user
        self.uninstall_global = uninstall_global
        self.uninstall_edge = uninstall_edge
        self.uninstall_webview2 = uninstall_webview2
        self.uninstall_edgeupdate = uninstall_edgeupdate
        self._edge_uninstall_succeeded = False
        self._edge_uninstall_failed = False

    def _log(self, message):
        if self.log_callback:
            self.log_callback(message)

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
        self.logger.debug(
            f"Uninstall Edge Components Options - Force Uninstall: {self.force_uninstall}, "
            f"User Uninstallation: {self.uninstall_user}, Global Uninstallation: {self.uninstall_global}, "
            f"Edge: {self.uninstall_edge}, WebView2: {self.uninstall_webview2}, "
            f"EdgeUpdate: {self.uninstall_edgeupdate}")

        # Prioritize uninstalling user-level installations.
        if self.uninstall_user:
            if AdvancedStartup.is_administrator():
                # An elevated process runs in the administrator's context, so a
                # user-level uninstall would target the wrong profile; refuse and
                # tell the user to run the program as a standard user instead.
                self._log(self.app_translator.translate(
                    "modules.uninstaller.user_level_uninstall_requires_standard_user"))
                self.logger.warning(
                    "User-level components cannot be uninstalled while running as administrator.")
            else:
                self._uninstall_scope(UninstallEdgeComponents.SCOPE_USER)
        if self.uninstall_global:
            # Insert an empty line so the two scopes' records are visually separated.
            if self.uninstall_user:
                self._log("")
            self._uninstall_scope(UninstallEdgeComponents.SCOPE_GLOBAL)

        if self.clean_user_data and self.uninstall_edge:
            self._clean_edge_user_data()

    def _selected_scopes(self):
        return [
            scope for scope, enabled in (
                (UninstallEdgeComponents.SCOPE_USER, self.uninstall_user),
                (UninstallEdgeComponents.SCOPE_GLOBAL, self.uninstall_global))
            if enabled
        ]

    def _component_scopes(self, component):
        # Only run in scopes where the component actually exists. The GUI enables
        # a component when any selected scope has it, so the other scope would
        # otherwise print a misleading "not found" and uninstall EdgeUpdate twice.
        selected_scopes = self._selected_scopes()
        available_scopes = [
            scope for scope in selected_scopes
            if UninstallEdgeComponents.is_component_available(component, scope)]
        # If no selected scope has it, keep the first scope so a stale GUI state
        # still produces exactly one "not found" message.
        return available_scopes or selected_scopes[:1]

    def _uninstall_scope(self, scope):
        self._log(self.app_translator.translate(
            "modules.uninstaller.uninstalling_user_level_components"
            if scope == UninstallEdgeComponents.SCOPE_USER
            else "modules.uninstaller.uninstalling_global_level_components"))
        if self.uninstall_edge and scope in self._component_scopes("edge"):
            self._uninstall_edge(scope)
        if self.uninstall_webview2 and scope in self._component_scopes("webview2"):
            self._uninstall_webview2(scope)
        if self.uninstall_edgeupdate and scope in self._component_scopes("edgeupdate"):
            self._uninstall_edgeupdate(scope)

    def _clean_edge_user_data(self):
        # Never wipe the profile when the uninstall did not finish normally.
        if not self._edge_uninstall_succeeded or self._edge_uninstall_failed:
            self._log(self.app_translator.translate(
                "modules.uninstaller.edge_user_data_not_cleaned"))
            self.logger.warning(
                "Microsoft Edge was not uninstalled normally; user data was not cleaned.")
            return

        user_data_dir = PathResolver.local_app_data() / "Microsoft" / "Edge" / "User Data"
        if not user_data_dir.is_dir():
            self._log(self.app_translator.translate("modules.uninstaller.edge_user_data_not_found"))
            self.logger.warning(f"{user_data_dir} was not found.")
            return

        self._log(self.app_translator.translate("modules.uninstaller.cleaning_edge_user_data"))
        try:
            shutil.rmtree(user_data_dir)
        except Exception as e:
            self._log(self.app_translator.translate(
                "modules.uninstaller.edge_user_data_clean_error").format(error=str(e)))
            self.logger.error(f"An Error Occurred While Cleaning Microsoft Edge User Data: {e}")
            return

        self._log(self.app_translator.translate("modules.uninstaller.edge_user_data_cleaned"))

    def _uninstall_edge(self, scope):
        # Global
        # HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{56EB18F8-B008-4CBD-B6D2-8C97FE7E9062}
        # HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Microsoft Edge

        # User
        # HKEY_USERS\<USER_SID>\Software\Microsoft\EdgeUpdate\Clients\{56EB18F8-B008-4CBD-B6D2-8C97FE7E9062}
        # HKEY_USERS\<USER_SID>\Software\Microsoft\Windows\CurrentVersion\Uninstall\Microsoft Edge
        self._uninstall_component("edge", scope)

    def _uninstall_webview2(self, scope):
        # Global
        # HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}
        # HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Microsoft EdgeWebView

        # User
        # HKEY_USERS\<USER_SID>\Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}
        # HKEY_USERS\<USER_SID>\Software\Microsoft\Windows\CurrentVersion\Uninstall\Microsoft EdgeWebView
        self._uninstall_component("webview2", scope)

    def _uninstall_edgeupdate(self, scope):
        # Global
        # HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate

        # User
        # HKEY_USERS\<USER_SID>\Software\Microsoft\EdgeUpdate
        edgeupdate_path = UninstallEdgeComponents._find_edgeupdate_path(scope)
        if edgeupdate_path is None:
            self._log(self.app_translator.translate("modules.uninstaller.edgeupdate_not_found"))
            self.logger.warning("MicrosoftEdgeUpdate.exe was not found.")
            return

        self._log(self.app_translator.translate("modules.uninstaller.uninstalling_edgeupdate"))
        cmd = [str(edgeupdate_path), "/uninstall"]
        self.logger.info(
            f"Running Microsoft EdgeUpdate. "
            f"Command: {' '.join(cmd)}"
        )
        try:
            result = subprocess.run(
                cmd,
                check=False,
                shell=False,
                encoding="oem",
                errors="replace",
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            self._log(self.app_translator.translate("modules.uninstaller.edgeupdate_uninstall_error").format(
                error=str(e)))
            self.logger.error(f"An Error Occurred While Uninstalling Microsoft EdgeUpdate: {e}")
            return

        if result.returncode == 0:
            self._log(self.app_translator.translate("modules.uninstaller.edgeupdate_uninstall_successfully"))
            return

        error_output = self._format_error_output(
            self.app_translator, result.stdout, result.stderr, returncode=result.returncode)
        self._log(self.app_translator.translate("modules.uninstaller.edgeupdate_uninstall_error").format(
            error=error_output))
        self.logger.error(
            f"An Error Occurred While Uninstalling Microsoft EdgeUpdate:\n"
            + self._format_error_output(
                self.app_translator, result.stdout, result.stderr,
                use_localized=False, returncode=result.returncode))

    def _record_edge_uninstall_result(self, component, succeeded):
        if component != "edge":
            return
        if succeeded:
            self._edge_uninstall_succeeded = True
        else:
            self._edge_uninstall_failed = True

    def _uninstall_component(self, component, scope):
        cfg = UninstallEdgeComponents._COMPONENTS[component]
        key_prefix = cfg["key_prefix"]

        base_dir = UninstallEdgeComponents._install_base_dir(component, scope)
        setup_exe, version_dirs = UninstallEdgeComponents._find_latest_setup(base_dir)
        if setup_exe is None:
            self._record_edge_uninstall_result(component, succeeded=False)
            self._log(self.app_translator.translate(f"modules.uninstaller.{key_prefix}_not_found"))
            self.logger.warning(f"{cfg['component_label']} setup.exe was not found.")
            return

        # Adding --system-level applies globally; if not added, it only applies to the current user.
        system_level_args = (
            ["--system-level"] if scope == UninstallEdgeComponents.SCOPE_GLOBAL else [])

        # If multiple versions exist, first delete the old versions and wait for
        # the operation to complete, then uninstall the latest version.
        if len(version_dirs) > 1:
            self._log(self.app_translator.translate(f"modules.uninstaller.removing_old_{key_prefix}_versions"))
            # Only log the found versions when there are multiple; a single
            # version is the normal case and needs no announcement.
            versions = ", ".join(
                d.name for d in sorted(version_dirs, key=lambda d: UninstallEdgeComponents._version_key(d.name)))
            self.logger.info(f"Multiple {cfg['component_label']} Versions Found: {versions}")
            # Chromium-based setup.exe returns 62 for a successful
            # --delete-old-versions run (63 after repeated failures).
            cleanup_succeeded = self._run_setup_exe(
                setup_exe,
                [cfg["msedge_switch"], "--delete-old-versions", *system_level_args, "--verbose-logging"],
                cfg["component_label"],
                f"modules.uninstaller.removing_old_{key_prefix}_versions_error",
                announce_restart=False,
                success_returncodes=(0, 19, 62),
                log_action="Removing Old Versions of",
            )
            if not cleanup_succeeded:
                self.logger.warning(
                    f"Failed to remove old {cfg['component_label']} versions; continuing with uninstall.")

        self._log(self.app_translator.translate(f"modules.uninstaller.uninstalling_{key_prefix}"))
        uninstall_args = ["--uninstall", cfg["msedge_switch"], *system_level_args, "--verbose-logging"]
        if self.force_uninstall:
            uninstall_args.insert(0, "--force-uninstall")
        uninstall_succeeded = self._run_setup_exe(
            setup_exe, uninstall_args,
            cfg["component_label"],
            f"modules.uninstaller.{key_prefix}_uninstall_error")
        self._record_edge_uninstall_result(component, uninstall_succeeded)
        if uninstall_succeeded:
            self._log(self.app_translator.translate(f"modules.uninstaller.{key_prefix}_uninstall_successfully"))

    def _run_setup_exe(self, setup_exe, args, component_label, uninstall_error_key,
                       announce_restart=True, success_returncodes=(0, 19), log_action="Uninstalling"):
        cmd = [str(setup_exe), *args]
        self.logger.info(
            f"Running {component_label} Setup. "
            f"Command: {' '.join(cmd)}"
        )
        try:
            result = subprocess.run(
                cmd,
                check=False,
                shell=False,
                encoding="oem",
                errors="replace",
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            self._log(self.app_translator.translate(uninstall_error_key).format(
                error=str(e)))
            self.logger.error(f"An Error Occurred While {log_action} {component_label}: {e}")
            return False

        # 0 = success. 19 = uninstall completed, but setup.exe itself could not
        # delete its own file because it was still running (a reboot is needed
        # to finish cleanup); treat it as a successful uninstallation.
        if result.returncode in success_returncodes:
            if result.returncode == 19 and announce_restart:
                self._log(
                    self.app_translator.translate(
                        "modules.uninstaller.restart_required_to_complete_cleanup").format(
                        component=component_label))
                self.logger.info(
                    f"{component_label} uninstall completed; a reboot may be required to finish cleanup.")
            return True

        self._log(
            self.app_translator.translate(uninstall_error_key).format(
                error=self._format_error_output(
                    self.app_translator, result.stdout, result.stderr, returncode=result.returncode
                )
            )
        )
        self.logger.error(
            f"An Error Occurred While {log_action} {component_label}:\n"
            + self._format_error_output(
                self.app_translator, result.stdout, result.stderr,
                use_localized=False, returncode=result.returncode
            )
        )
        return False
