import threading
import time


class OperationRunner:
    @staticmethod
    def run(page_instance, operation_func, operation_name_key, on_completion=None, on_ui_dispatch_failed=None):
        started_at = time.perf_counter()

        page_instance.tabview.set(page_instance.events_tab_name)
        operation_name = page_instance.app_translator.translate(operation_name_key)
        message = (page_instance.app_translator.translate("pages.common.executing_operation").format(
            operation_name=operation_name) + "\n" + page_instance.app_translator.translate(
            "pages.common.executing_operation_prompt") + "\n")
        page_instance.logger.info(f"Executing Operation: {operation_name}")

        # Reset Events Textbox on Main Thread
        page_instance.events_textbox.clear_events()

        # Append Initial Message Directly or via log_to_events
        page_instance.events_textbox.log_to_events(message)

        def _thread_target():
            try:
                operation_func()
                elapsed = time.perf_counter() - started_at
                page_instance.events_textbox.log_to_events(
                    "\n" + page_instance.app_translator.translate("pages.common.completed_operation").format(
                        operation_name=operation_name))
                page_instance.logger.info(
                    f"Completed Operation: {operation_name} (Elapsed {elapsed:.2f}s)")
            except Exception as e:
                elapsed = time.perf_counter() - started_at
                page_instance.logger.error(
                    f"Error Executing {operation_name} After {elapsed:.2f}s: {e}")
                try:
                    page_instance.events_textbox.log_to_events(f"Error: {e}")
                except Exception:
                    # The page may have been destroyed, and the error prompt
                    # failed to prevent the completion callback from being dispatched.
                    pass
            finally:
                if on_completion:
                    try:
                        page_instance.after(0, on_completion)
                    except Exception as e:
                        # The page may have been destroyed, so the UI callback
                        # cannot return to the main thread. Only hand control to
                        # the failure hook, which releases the global lock without
                        # touching any widget from this worker thread.
                        page_instance.logger.warning(
                            f"Failed to Dispatch Completion Callback to Main Thread: {e}")
                        if on_ui_dispatch_failed:
                            try:
                                on_ui_dispatch_failed()
                            except Exception:
                                pass

        threading.Thread(
            target=_thread_target,
            name=f"operation-{operation_name_key}",
            daemon=True,
        ).start()
