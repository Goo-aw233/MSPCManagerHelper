import ctypes
import ctypes.wintypes
import sys
import tkinter

import customtkinter


_user32 = None


def _get_dpi_for_window(hwnd):
    """Return the DPI of the monitor hosting hwnd (Windows 10 1607 and later)."""
    global _user32
    if _user32 is None:
        user32 = ctypes.WinDLL("user32")
        user32.GetDpiForWindow.argtypes = (ctypes.wintypes.HWND,)
        user32.GetDpiForWindow.restype = ctypes.wintypes.UINT
        _user32 = user32
    return _user32.GetDpiForWindow(hwnd)


class ContentMenu(tkinter.Menu):
    """Right-click menu for a text widget, with built-in actions.

    The menu owns rendering, theming, binding and the actions themselves. It works on
    Tk text widgets such as Text and Entry, resolving the widget that actually holds
    the text so every action uses the matching index API.

    Parameters:
        parent: Tk widget that owns the menu.
        target_widget: Text-like widget that the actions operate on, such as
            Text, Entry, or their CustomTkinter wrappers.
        app_translator: AppTranslator used to translate menu labels.
        font_family: Font family applied to the menu items.
        actions: Action names in display order. Use ``None`` to insert a separator.
            See the action constants defined below for the supported values.
        content_provider: Callable returning the current text (or ``None`` when it
            cannot be read). Required when ``REFRESH`` is used; it is the only
            data-source specific part left to the caller.
        on_content_changed: Callable invoked after an action changes the content,
            so the owner can refresh anything derived from the text. Keyboard input
            reaches the owner through its own key bindings; menu actions do not.

    USAGE EXAMPLE:

        self.content_menu = ContentMenu(
            parent=self,
            target_widget=self.content_textbox,
            app_translator=self.app_translator,
            font_family=self.font_family,
            actions=[
                ContentMenu.REFRESH,
                None,   # Separator
                ContentMenu.CUT,
                ContentMenu.COPY,
                ContentMenu.PASTE,
                ContentMenu.CLEAR,
                None,   # Separator
                ContentMenu.SELECT_ALL,
            ],
            content_provider=self._read_content,
            on_content_changed=self._refresh_action_states,
        )
        self.content_menu.bind_to()
        self.content_menu.load_content(initial_content)
    """

    # Supported Actions
    CLEAR = "clear"
    COPY = "copy"
    CUT = "cut"
    PASTE = "paste"
    REFRESH = "refresh"
    SELECT_ALL = "select_all"

    _LABEL_KEYS = {
        CLEAR: "pages.common.clear",
        COPY: "pages.common.copy",
        CUT: "pages.common.cut",
        PASTE: "pages.common.paste",
        REFRESH: "pages.common.refresh",
        SELECT_ALL: "pages.common.select_all",
    }

    # Operations whose availability is recalculated on every popup.
    _STATE_DEPENDENT_ACTIONS = (CLEAR, COPY, CUT, PASTE, SELECT_ALL)

    # Operations that additionally require a text selection.
    _SELECTION_DEPENDENT_ACTIONS = (COPY, CUT)

    # Design size in points; scaled to the real display DPI in _menu_font_size().
    _FONT_SIZE = 10

    # Text color for unavailable actions. It is applied per entry.
    # rather than through the menu's "-disabledforeground" option; see _update_action_states().
    _DISABLED_FG = ("#737373", "#9a9a9a")

    _COLORS = {
        "bg": ("#fafafa", "#2b2b2b"),
        "fg": ("#1a1a1a", "#f0f0f0"),
        "activebackground": ("#e6e6e6", "#3d3d3d"),
        "activeforeground": ("#111111", "#ffffff"),
    }

    def __init__(self, parent, target_widget, app_translator, font_family, actions,
                 content_provider=None, on_content_changed=None):
        super().__init__(parent, tearoff=0)
        self.target_widget = target_widget
        self.font_family = font_family
        self.content_provider = content_provider
        self.on_content_changed = on_content_changed
        self._action_indexes: dict[str, int] = {}
        self._font_size_by_dpi: dict[int, int] = {}
        self._bound = False

        position = 0
        for action in actions:
            if action is None:
                self.add_separator()
                position += 1
                continue
            if action not in self._LABEL_KEYS:
                raise ValueError(f"Unsupported Content Menu Action: {action!r}")
            if action == self.REFRESH and content_provider is None:
                raise ValueError("A content_provider is required for the refresh action.")
            self.add_command(
                label=app_translator.translate(self._LABEL_KEYS[action]),
                command=getattr(self, f"{action}_content"),
            )
            self._action_indexes[action] = position
            position += 1

    def bind_to(self):
        if self._bound:
            return

        self._bound = True
        self.target_widget.bind("<Button-3>", self._show)
        self.target_widget.bind("<FocusOut>", self._on_target_widget_focus_out, add="+")

        # Bind to the top-level window so the shortcut works from any widget on
        # the page. The focused widget wins; otherwise the visible one reacts.
        toplevel = self.target_widget.winfo_toplevel()
        toplevel.bind("<Shift-F10>", self._show_from_keyboard, add="+")
        # Windows reports the context-menu key as the "Menu" keysym.
        toplevel.bind("<Menu>", self._show_from_keyboard, add="+")

    def select_all_content(self):
        """Select the whole content."""
        if self._is_input_locked() or not self._has_content():
            return

        widget = self._text_widget()
        if self._uses_entry_api():
            widget.select_range(0, tkinter.END)
            widget.icursor(0)
        else:
            widget.tag_add(tkinter.SEL, "1.0", "end-1c")
            widget.mark_set(tkinter.INSERT, "1.0")
        self.target_widget.focus_set()

    def copy_content(self):
        """Copy only the selected text."""
        if not self._has_content():
            return

        self._copy_selection()

    def cut_content(self):
        """Move the selected text to the clipboard while preserving the widget state."""
        if self._is_input_locked() or not self._has_content():
            return

        if not self._copy_selection():
            return

        state = self.target_widget.cget("state")
        self.target_widget.configure(state="normal")
        self._text_widget().delete("sel.first", "sel.last")
        self.target_widget.configure(state=state)
        self._notify_content_changed()

    def clear_content(self):
        """Remove all content while preserving the widget state."""
        if self._is_input_locked() or not self._has_content():
            return

        self.load_content("")
        self._notify_content_changed()

    def paste_content(self):
        """Insert the clipboard text at the insertion cursor, replacing the selection."""
        if not self._can_paste():
            return

        clipboard_text = self._clipboard_text()
        if not clipboard_text:
            return

        widget = self._text_widget()
        try:
            # Paste starts where the replaced selection began, not at the cursor,
            # which stays after the selection like a keyboard replacement does.
            insert_index = widget.index("sel.first")
            widget.delete("sel.first", "sel.last")
        except tkinter.TclError:
            insert_index = tkinter.INSERT
        self.target_widget.insert(insert_index, clipboard_text)
        self._notify_content_changed()

    def refresh_content(self):
        """Reload the content from the provider, keeping the scroll position."""
        if self.content_provider is None:
            return

        content = self.content_provider()
        if content is None:
            # Keep the current content when the source cannot be read.
            return

        # Restore by line number, not by fraction.
        # As log files grow, and a fraction would drift down the file.
        top_line = self.target_widget.index("@0,0")
        was_at_bottom = self.target_widget.yview()[1] >= 0.999
        horizontal_position = self.target_widget.xview()[0]

        self.load_content(content)

        if was_at_bottom:
            self.target_widget.see("end")
        else:
            self.target_widget.yview(top_line)
        self.target_widget.xview_moveto(horizontal_position)

    def load_content(self, content):
        """Replace the whole content while preserving the widget state."""
        state = self.target_widget.cget("state")
        self.target_widget.configure(state="normal")
        if self._uses_entry_api():
            self.target_widget.delete(0, tkinter.END)
            self.target_widget.insert(0, content)
        else:
            self.target_widget.delete("1.0", "end")
            self.target_widget.insert("1.0", content)
        self.target_widget.configure(state=state)

    def _show(self, event):
        self._popup(event.x_root, event.y_root, event.widget)

    def _on_target_widget_focus_out(self, _event):
        """Drop the selection when the target widget loses focus."""
        if not self.target_widget.winfo_exists():
            return

        widget = self._text_widget()
        if self._uses_entry_api():
            widget.select_clear()
        else:
            widget.tag_remove(tkinter.SEL, "1.0", "end")

    def _show_from_keyboard(self, _):
        """Open the menu at the insertion cursor, for the keyboard shortcuts."""
        # Page rebuilds leave the old top-level bindings behind; ignore handlers
        # whose widget has already been destroyed.
        if not self.target_widget.winfo_exists():
            return None

        # Positioning relies on the inner Tk widget, which owns bbox() and the real
        # root coordinates that the CustomTkinter wrapper does not expose.
        widget = self._text_widget()

        # Several menus can share one page, so priority is given to the focused
        # text widget instead of the binding order: when another text widget owns
        # the focus, leave the event to its own menu.
        focused = self.target_widget.winfo_toplevel().focus_get()
        if (isinstance(focused, (tkinter.Text, tkinter.Entry))
                and focused is not widget
                and focused.winfo_exists()
                and focused.winfo_viewable()):
            return None

        # With no focused widget, keep the original rule: only the visible text
        # box reacts, so the shortcut still works from any widget on the page.
        # (If several are visible, the first one registered wins.)
        if not self.target_widget.winfo_viewable():
            return None

        try:
            bbox = widget.bbox(tkinter.INSERT)
        except tkinter.TclError:
            bbox = None

        if isinstance(bbox, tuple):
            x_root = widget.winfo_rootx() + bbox[0]
            y_root = widget.winfo_rooty() + bbox[1] + bbox[3]
        else:
            # When the insertion cursor is not visible, place it in the top left corner of the widget.
            x_root = widget.winfo_rootx()
            y_root = widget.winfo_rooty()

        self._popup(x_root, y_root, widget)
        return "break"

    def _popup(self, x_root, y_root, widget):
        colors = {
            option: self._resolve_color(modes)
            for option, modes in self._COLORS.items()
        }
        self.configure(**colors, font=(self.font_family, self._menu_font_size(widget)))
        self._update_action_states(colors, self._resolve_color(self._DISABLED_FG))
        self.tk_popup(x_root, y_root)

    def _menu_font_size(self, widget) -> int:
        # Use real DPI compensation to fix the problem where text appears blurry and too small on high-DPI screens.
        # CustomTkinter only sets the process to be DPI-aware after Tk has started, causing Tk's font
        # scaling to remain at 96 DPI, while native menus are rendered according to the monitor's real DPI.
        if not sys.platform.startswith("win"):
            return self._FONT_SIZE

        try:
            # Using the window that received the event, the font size will follow the multi-monitor settings.
            real_dpi = _get_dpi_for_window(widget.winfo_toplevel().winfo_id())
            tk_dpi = self.winfo_fpixels("1i")
        except (AttributeError, OSError, tkinter.TclError):
            return self._FONT_SIZE

        if not real_dpi or not tk_dpi:
            return self._FONT_SIZE

        font_size = self._font_size_by_dpi.get(real_dpi)
        if font_size is None:
            # int() narrows max() back to int for the menu font tuple.
            font_size = int(max(1, round(self._FONT_SIZE * real_dpi / tk_dpi)))
            self._font_size_by_dpi[real_dpi] = font_size
        return font_size

    def _update_action_states(self, colors, disabled_fg):
        has_content = self._has_content()
        can_paste = self._can_paste()
        input_locked = self._is_input_locked()
        try:
            self.target_widget.index("sel.first")
            has_selection = True
        except tkinter.TclError:
            has_selection = False

        for action in self._STATE_DEPENDENT_ACTIONS:
            index = self._action_indexes.get(action)
            if index is None:
                continue

            if action == self.PASTE:
                enabled = can_paste
            else:
                enabled = (not input_locked and has_content
                           and (action not in self._SELECTION_DEPENDENT_ACTIONS or has_selection))

            if enabled:
                entry_colors = {
                    "foreground": colors["fg"],
                    "activeforeground": colors["activeforeground"],
                    "activebackground": colors["activebackground"],
                }
            else:
                # Custom-draw the effect of disabled context menus
                # to avoid using Tk's default disabled effect in dark mode.
                entry_colors = {
                    "foreground": disabled_fg,
                    "activeforeground": disabled_fg,
                    "activebackground": colors["bg"],
                }

            self.entryconfigure(index, state="normal", **entry_colors)

    def _notify_content_changed(self):
        # Menu edits bypass the key bindings owners rely on to refresh derived state.
        if self.on_content_changed is not None:
            self.on_content_changed()

    def _copy_selection(self):
        """Copy the current selection to the clipboard and report whether anything was copied."""
        widget = self._text_widget()
        try:
            if self._uses_entry_api():
                selected_text = widget.get()[widget.index("sel.first"):widget.index("sel.last")]
            else:
                selected_text = widget.get("sel.first", "sel.last")
        except tkinter.TclError:
            return False

        if not selected_text:
            return False

        self.target_widget.clipboard_clear()
        self.target_widget.clipboard_append(selected_text)
        return True

    def _clipboard_text(self):
        """Text currently on the clipboard, or None when it is empty or holds no text."""
        try:
            return self.target_widget.clipboard_get()
        except tkinter.TclError:
            return None

    def _is_input_locked(self):
        """Whether the widget is locked against content changes.

        Entries expose the lock through Tk's disabled state. Read-only text boxes
        keep clearing and copying available through the menu, so only entries are
        checked here.
        """
        return self._uses_entry_api() and self.target_widget.cget("state") != "normal"

    def _can_paste(self):
        # Only editable widgets accept pasted text; read-only boxes must stay untouched.
        if self.target_widget.cget("state") != "normal":
            return False

        return bool(self._clipboard_text())

    def _text_widget(self):
        """The Tk widget that actually holds the text, since CTk widgets wrap one."""
        for attribute in ("_textbox", "_entry"):
            inner_widget = getattr(self.target_widget, attribute, None)
            if inner_widget is not None:
                return inner_widget
        return self.target_widget

    def _uses_entry_api(self):
        return isinstance(self._text_widget(), tkinter.Entry)

    def _has_content(self):
        if self._uses_entry_api():
            # The inner entry of CTkEntry may hold the placeholder text, so ask the
            # wrapper for the real content instead of the inner widget.
            return bool(self.target_widget.get())

        # index("end-1c") is "1.0" exactly when the widget is empty; avoids reading the whole content.
        return self.target_widget.index("end-1c") != "1.0"

    @staticmethod
    def _resolve_color(modes):
        light, dark = modes
        return light if customtkinter.get_appearance_mode() == "Light" else dark
