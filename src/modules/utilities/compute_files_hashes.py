import hashlib
import os
import ssl
import time
import tkinter.filedialog


class ComputeFilesHashes:
    def __init__(self, logger, app_translator, log_callback, selected_algos, algo_display_names,
                 uppercase_results=False):
        self.logger = logger
        self.app_translator = app_translator
        self.log_callback = log_callback
        self.selected_algos = selected_algos
        self.algo_display_names = algo_display_names
        self.uppercase_results = uppercase_results

    def _log(self, message):
        if self.log_callback:
            self.log_callback(message)

    def execute(self, files):
        """Compute the hashes of the given files and output the results.

        ``files`` must be selected on the main thread beforehand via
        :meth:`select_files`, because the file dialog is modal and cannot run
        inside the background-thread operation.
        """
        self.logger.debug(f"Selected Algorithms: {self.selected_algos}")
        self.logger.debug(f"Algorithm Support: {self._describe_algorithm_support()}")
        if not files:
            self._log(self.app_translator.translate("pages.common.canceled_operation"))
            self.logger.info("The operation was canceled by the user.")
            return None
        file_sizes = [self._get_file_size(file_path) for file_path in files]
        total_size = sum(size for size in file_sizes if size is not None)
        size_text = "Unknown" if None in file_sizes else f"{total_size} Bytes"
        self.logger.debug(f"Selected Files: {len(files)}, Total Size: {size_text}")

        started_at = time.perf_counter()
        slowest_file_path, slowest_elapsed = self.compute(files)
        elapsed = time.perf_counter() - started_at

        throughput = (total_size * len(self.selected_algos) / elapsed / (1024 * 1024)) if total_size and elapsed else 0.0
        self.logger.debug(
            f"Computed {len(files)} File(s) with {len(self.selected_algos)} Algorithm(s) "
            f"in {elapsed:.5f} s (Total Throughput: {throughput:.2f} MB/s)")

        if slowest_file_path is not None:
            self.logger.debug(f"Slowest File: '{slowest_file_path}' in {slowest_elapsed:.5f} s")
        return None

    def select_files(self):
        return tkinter.filedialog.askopenfilenames(
            title=self.app_translator.translate("pages.utilities.select_files_to_compute_hashes"),
            filetypes=[(self.app_translator.translate("pages.common.all_files"), "*.*")]
        )

    def compute(self, files):
        if not self.selected_algos:
            return None, 0.0

        slowest_file_path = None
        slowest_elapsed = 0.0
        for i, file_path in enumerate(files):
            file_started_at = time.perf_counter()
            output_lines = []
            if i > 0:
                # Add a separator between files for better readability.
                output_lines.extend(["", "=" * 30, ""])
            output_lines.extend([
                self.app_translator.translate("pages.utilities.path_to_compute_hashes_file").format(file_path=file_path),
                "-" * 15
            ])

            for algo in self.selected_algos:
                res = self._compute_hash(file_path, algo)
                if self.uppercase_results:
                    res = res.upper()
                # Use tab character which aligns with the configured tab stops in the GUI.
                output_lines.append(f"  [{self.algo_display_names[algo]}]\t {res}")

            self._log("\n".join(output_lines))

            file_elapsed = time.perf_counter() - file_started_at
            if file_elapsed > slowest_elapsed:
                slowest_file_path, slowest_elapsed = file_path, file_elapsed

        return slowest_file_path, slowest_elapsed

    def _compute_hash(self, file_path, algo_name):
        try:
            if algo_name.startswith("shake_"):
                h = getattr(hashlib, algo_name)()
            else:
                if hasattr(hashlib, algo_name):
                    h = getattr(hashlib, algo_name)()
                else:
                    h = hashlib.new(algo_name)

            with open(file_path, "rb") as f:
                while chunk := f.read(8192):
                    h.update(chunk)

            if algo_name.startswith("shake_"):
                return h.hexdigest(32)  # Type: Ignore
            return h.hexdigest()
        except Exception as e:
            self.logger.warning(
                f"Failed to Compute {self.algo_display_names.get(algo_name, algo_name)} "
                f"of '{file_path}': {e}")
            return str(e)

    @staticmethod
    def _get_file_size(file_path):
        try:
            return os.path.getsize(file_path)
        except OSError:
            return None

    @staticmethod
    def _describe_algorithm_support():
        return {
            "guaranteed": sorted(hashlib.algorithms_guaranteed),
            "openssl_extra": sorted(hashlib.algorithms_available - hashlib.algorithms_guaranteed),
            "openssl_version": ssl.OPENSSL_VERSION,
            "hashlib_backend": hashlib.sha256.__module__
        }
