import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from core import PathResolver


class CollectEdgeUpdateLogs:
    LOG_PATTERNS = (
        "*msedge_installer*.log*",
        "*MicrosoftEdgeUpdate*.log*",
    )
    # Use lowercase to match the case differences.
    EXCLUDED_USER_DIRS = frozenset({
        "default",
        "defaultuser0",
        "public",
        "wsiaccount",
    })

    def __init__(self, logger, app_translator, log_callback, compress_directory=False, clear_directory=False):
        self.logger = logger
        self.app_translator = app_translator
        self.log_callback = log_callback
        self.compress_directory = compress_directory
        self.clear_directory = clear_directory

    def _log(self, message):
        if self.log_callback:
            self.log_callback(message)

    @staticmethod
    def _is_access_denied(error):
        # Windows may surface Access Denied as a plain OSError (WinError 5).
        return isinstance(error, PermissionError) or getattr(error, "winerror", None) == 5

    def _log_access_denied(self, source_dir: Path):
        self._log(
            self.app_translator.translate(
                "modules.maintenance.edgeupdate_logs_access_denied"
            ).format(source=source_dir)
        )
        self.logger.warning(
            f"Access Denied to EdgeUpdate Log Directory, Skipped: {source_dir}"
        )

    def _log_source_error(self, source_dir: Path, error):
        self._log(
            self.app_translator.translate(
                "modules.maintenance.copying_edgeupdate_logs_error"
            ).format(error=f"{source_dir}: {error}")
        )
        self.logger.error(
            f"An Error Occurred While Accessing EdgeUpdate Log Directory {source_dir}: {error}"
        )

    def _get_log_sources(self) -> tuple[tuple[str, Path, str | None], ...]:
        sources: list[tuple[str, Path, str | None]] = []

        try:
            sources.append((
                "ProgramData",
                PathResolver.program_data() / "Microsoft" / "EdgeUpdate" / "Log",
                None,
            ))
        except Exception as e:
            self.logger.warning(f"Unable to Resolve ProgramData Directory: {e}")

        system_root: Path | None
        try:
            system_root = PathResolver.system_root()
        except Exception as e:
            system_root = None
            self.logger.warning(f"Unable to Resolve System Root Directory: {e}")
        if system_root is not None:
            sources.append(("SystemRootTemp", system_root / "Temp", None))
            sources.append(("SystemTemp", system_root / "SystemTemp", None))

        user_profile: Path | None
        try:
            user_profile = PathResolver.user_profile()
        except Exception as e:
            user_profile = None
            self.logger.warning(f"Unable to Resolve Current User Profile: {e}")

        # When %Temp% is readable but the username can't be retrieved,
        # the logs are stored in {timestamp}\Temp.
        sources.append((
            "Temp",
            Path(tempfile.gettempdir()),
            user_profile.name if user_profile is not None else None,
        ))

        if user_profile is not None:
            # Traverse each user's %Temp%, excluding current user.
            profiles_dir = user_profile.parent
            try:
                user_dirs = [path for path in profiles_dir.iterdir() if path.is_dir()]
            except OSError as e:
                if self._is_access_denied(e):
                    self.logger.warning(
                        f"Access Denied While Enumerating User Profiles, Skipped: {profiles_dir}: {e}"
                    )
                else:
                    self.logger.warning(
                        f"Unable to Enumerate User Profiles, Skipped: {profiles_dir}: {e}"
                    )
                user_dirs = []
            self.logger.debug(
                f"User Profiles Enumerated From {profiles_dir}: {len(user_dirs)} Entr(ies)"
            )
            for user_dir in user_dirs:
                # Exclude pseudo/shared profiles and reparse points.
                if (
                    user_dir == user_profile
                    or user_dir.is_junction()   # E.g., Default User
                    or user_dir.is_symlink()    # E.g., All Users
                    or user_dir.name.lower() in CollectEdgeUpdateLogs.EXCLUDED_USER_DIRS
                ):
                    continue
                sources.append((
                    f"Users/{user_dir.name}/Temp",
                    user_dir / "AppData" / "Local" / "Temp",
                    user_dir.name,
                ))

        return tuple(sources)

    def execute(self):
        self._collect_edgeupdate_logs()

    def _resolve_destination_root(self, timestamp) -> Path | None:
        desktop_dir: Path
        for get_desktop_dir in (
            PathResolver.public_desktop,
            PathResolver.user_desktop,
        ):
            try:
                desktop_dir = get_desktop_dir()
            except Exception as e:
                self.logger.warning(f"Unable to Resolve Desktop Directory: {e}")
                continue
            destination_root = desktop_dir / "EdgeUpdate_Logs" / timestamp
            try:
                destination_root.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                self.logger.warning(
                    f"Unable to Create EdgeUpdate Log Directory: {destination_root}: {e}"
                )
                continue
            return destination_root
        return None

    @staticmethod
    def _remove_empty_directory_chain(start_dir: Path, stop_dir: Path):
        # Only clean directory chains that are still empty after this creation.
        current = start_dir
        while current != stop_dir:
            try:
                current.rmdir()
            except OSError:
                break
            current = current.parent

    def _collect_edgeupdate_logs(self):
        timestamp = (
            datetime.now().astimezone()
            .strftime("%Y-%m-%dT%H-%M-%S.%f%z")
            .replace("+", "_")
        )
        destination_root = self._resolve_destination_root(timestamp)
        if destination_root is None:
            self._log(
                self.app_translator.translate(
                    "modules.maintenance.creating_edgeupdate_logs_directory_error"
                )
            )
            self.logger.error("Unable to Create EdgeUpdate Log Directory.")
            return

        self._log(
            self.app_translator.translate(
                "modules.maintenance.collecting_edgeupdate_logs"
            )
        )

        matched_sources: list[tuple[str, Path, str | None, list[Path]]] = []
        error_occurred = False
        for source_name, source_dir, user_name in self._get_log_sources():
            try:
                source_dir.stat()

                log_files = [
                    file_path
                    for pattern in self.LOG_PATTERNS
                    for file_path in source_dir.glob(pattern)
                    if file_path.is_file()
                ]
                if not log_files:
                    self.logger.debug(
                        f"No EdgeUpdate Log Files Found in: {source_dir}"
                    )
                    continue

                matched_sources.append((source_name, source_dir, user_name, log_files))
            except FileNotFoundError:
                self.logger.debug(
                    f"EdgeUpdate Log Directory Does Not Exist, Skipped: {source_dir}"
                )
                continue
            except OSError as e:
                # Listing may be denied even when stat succeeds.
                error_occurred = True
                if self._is_access_denied(e):
                    self._log_access_denied(source_dir)
                else:
                    self._log_source_error(source_dir, e)
                continue
            except Exception as e:
                # If a single source directory is unreadable,
                # skip it and continue processing other sources.
                error_occurred = True
                self._log_source_error(source_dir, e)
                continue

        # Copy to {timestamp}\Temp only when the only Temp with logs belongs to the current user.
        user_temp_sources = [
            source_name for source_name, _, user_name, _ in matched_sources if user_name
        ]
        flatten_user_temp = user_temp_sources == ["Temp"]

        copied_count = 0
        for source_name, source_dir, user_name, log_files in matched_sources:
            if user_name:
                source_name = "Temp" if flatten_user_temp else f"Users/{user_name}/Temp"
            try:
                destination_dir = destination_root / source_name
                destination_dir.mkdir(parents=True, exist_ok=True)

                copied_names = []
                for file_path in log_files:
                    destination_path = destination_dir / file_path.name
                    try:
                        shutil.copy2(file_path, destination_path)
                    except Exception as e:
                        try:
                            destination_path.unlink(missing_ok=True)
                        except OSError as cleanup_error:
                            self.logger.warning(
                                f"Unable to Remove Partial EdgeUpdate Log: {destination_path}: {cleanup_error}"
                            )
                        # Skip a single file if it fails due to being in use or permission issues,
                        # without interrupting the remaining files and sources.
                        error_occurred = True
                        self._log(
                            self.app_translator.translate(
                                "modules.maintenance.copying_edgeupdate_logs_error"
                            ).format(error=f"{file_path}: {e}")
                        )
                        self.logger.error(
                            f"Failed to Copy EdgeUpdate Log: {file_path}: {e}"
                        )
                        continue

                    copied_count += 1
                    copied_names.append(file_path.name)
                    self.logger.info(
                        f"EdgeUpdate Log Copied: {file_path} -> {destination_path}"
                    )

                if not copied_names:
                    self._remove_empty_directory_chain(destination_dir, destination_root)
                else:
                    self._log(
                        self.app_translator.translate(
                            "modules.maintenance.edgeupdate_logs_found"
                        ).format(
                            source=source_dir,
                            files="\n".join(f"  - {name}" for name in copied_names),
                        )
                    )
            except Exception as e:
                error_occurred = True
                self._log_source_error(source_dir, e)
                continue

        if not copied_count:
            # Recycle empty timestamp directories along with empty EdgeUpdate_Logs,
            # and stop when encountering the Desktop directory.
            self._remove_empty_directory_chain(
                destination_root, destination_root.parent.parent
            )
            if error_occurred:
                return
            self._log(
                self.app_translator.translate(
                    "modules.maintenance.edgeupdate_logs_not_found"
                )
            )
            self.logger.info("No EdgeUpdate Log Files Found.")
            return

        self._log(
            self.app_translator.translate(
                "modules.maintenance.edgeupdate_logs_collected"
            ).format(destination=destination_root)
        )
        self.logger.info(
            f"EdgeUpdate Logs Collected Successfully: {copied_count} File(s), "
            f"Destination: {destination_root}"
        )

        if self.compress_directory:
            self._log(
            "\n"
            + self.app_translator.translate(
                    "modules.maintenance.compressing_edgeupdate_logs"
                )
            )
            # Keep the original directory when compression fails.
            if self._compress_directory(destination_root) and self.clear_directory:
                self._clear_directory(destination_root)

    def _compress_directory(self, destination_root: Path):
        archive_path = destination_root.parent / f"EdgeUpdate_Logs_{destination_root.name}.zip"
        try:
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for file_path in destination_root.rglob("*"):
                    if file_path.is_file():
                        archive.write(
                            file_path,
                            arcname=Path("EdgeUpdate_Logs") / file_path.relative_to(destination_root),
                        )
        except Exception as e:
            try:
                archive_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                self.logger.warning(
                    f"Unable to Remove Partial EdgeUpdate Log ZIP Archive: {archive_path}: {cleanup_error}"
                )
            self._log(
                self.app_translator.translate(
                    "modules.maintenance.compressing_edgeupdate_logs_error"
                ).format(error=e)
            )
            self.logger.error(
                f"An Error Occurred While Compressing EdgeUpdate Logs: {e}"
            )
            return False

        self._log(
            self.app_translator.translate(
                "modules.maintenance.edgeupdate_logs_compressed"
            ).format(archive=archive_path)
        )
        self.logger.info(f"EdgeUpdate Logs Compressed: {archive_path}")
        return True

    def _clear_directory(self, destination_root: Path):
        self._log(
            "\n"
            + self.app_translator.translate(
                "modules.maintenance.clearing_edgeupdate_logs_directory"
            )
        )
        try:
            shutil.rmtree(destination_root)
        except Exception as e:
            self._log(
                self.app_translator.translate(
                    "modules.maintenance.clearing_edgeupdate_logs_directory_error"
                ).format(error=e)
            )
            self.logger.error(
                f"An Error Occurred While Clearing EdgeUpdate Log Directory: {e}"
            )
            return

        self._log(
            self.app_translator.translate(
                "modules.maintenance.edgeupdate_logs_directory_cleared"
            ).format(directory=destination_root)
        )
        self.logger.info(f"EdgeUpdate Log Directory Cleared: {destination_root}")
