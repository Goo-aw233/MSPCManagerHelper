import tkinter

import customtkinter

from core import AppTranslator
from gui.components.scrollable_frame import ScrollableFrame
from gui.components.task_coordinator import task_coordinator
from gui.components.widgets.content_menu import ContentMenu
from gui.components.widgets.ctk_textblock import CTkTextBlock


class BaseWidgets:
    scroll_frame: ScrollableFrame
    font_family: str
    app_translator: AppTranslator

    # Default state for action cards.
    _action_cards_initial_state = "disabled"

    def _create_section_label(self, text):
        label = CTkTextBlock(
            self.scroll_frame,
            text=text,
            font=customtkinter.CTkFont(family=self.font_family, size=16, weight="bold"),
            anchor="w"
        )
        label.pack(fill="x", padx=25, pady=(20, 10))

    def _create_group_frame(self):
        frame = customtkinter.CTkFrame(
            self.scroll_frame,
            fg_color=("gray95", "#202020"),
            corner_radius=4,
            border_width=1,
            border_color=("gray90", "#2b2b2b")
        )
        frame.pack(fill="x", padx=20, pady=0)
        return frame

    @staticmethod
    def _create_separator(parent):
        separator = customtkinter.CTkFrame(parent, height=2, fg_color=("gray90", "#2b2b2b"))
        separator.pack(fill="x", padx=10)
        return separator

    def _create_actions_card(self, parent, title, description, widget_constructor=None, **widget_kwargs):
        container = customtkinter.CTkFrame(parent, fg_color="transparent")
        container.pack(fill="x", padx=10, pady=8)

        # Text Column
        text_frame = customtkinter.CTkFrame(container, fg_color="transparent")
        text_frame.pack(side="left", fill="both", expand=True, padx=5)

        title_label = CTkTextBlock(
            text_frame,
            text=title,
            font=customtkinter.CTkFont(family=self.font_family, size=14),
            anchor="w"
        )
        title_label.pack(fill="x")

        if description:
            desc_label = CTkTextBlock(
                text_frame,
                text=description,
                font=customtkinter.CTkFont(family=self.font_family, size=12),
                text_color=("gray50", "gray70"),
                anchor="w"
            )
            desc_label.pack(fill="x")

        # Widget Column
        if widget_constructor:
            # Inject font family if not present and if the widget supports it (most CTk widgets do).
            if "font" not in widget_kwargs:
                widget_kwargs["font"] = customtkinter.CTkFont(family=self.font_family)

            # OptionMenu renders its dropdown in a separate window, so the dropdown
            # needs its own font; the menu itself only receives the shared `font`.
            if widget_constructor is customtkinter.CTkOptionMenu and "dropdown_font" not in widget_kwargs:
                widget_kwargs["dropdown_font"] = customtkinter.CTkFont(family=self.font_family)

            # Fail-safe: cards start disabled. The section-end refresh immediately
            # overrides this with the correct state.
            widget_kwargs.setdefault("state", self._action_cards_initial_state)

            widget = widget_constructor(container, **widget_kwargs)
            widget.pack(side="right", padx=5)
            return widget
        return None

    @staticmethod
    def _set_card_state(card, state):
        # While an operation is running, no action card may be enabled.
        if task_coordinator.is_busy():
            state = "disabled"
        card.configure(state=state)

    @staticmethod
    def _set_entry_group_state(enabled, entry, button=None):
        """Lock or unlock an entry while keeping its placeholder consistent.

        Placeholder handling depends on CTkEntry internals, since CustomTkinter
        exposes no public API for removing or restoring the placeholder text.
        """
        if button is not None:
            button.configure(state="normal" if enabled else "disabled")
        if enabled:
            entry.configure(state="normal")
            # Restore the placeholder only while the entry is idle, since inserting
            # it during editing would append typed characters to that text.
            if entry.get() == "" and entry.focus_get() is not entry._entry:
                entry._activate_placeholder()
            return
        # Tk drops writes while disabled, so a visible placeholder would survive
        # as real content once CustomTkinter deactivates it on the next focus.
        entry._deactivate_placeholder()
        entry.configure(state="disabled")

    @staticmethod
    def _set_entry_text(entry, text):
        # A disabled entry silently discards writes, so it is enabled for the
        # duration of the replacement and restored afterward.
        state = entry.cget("state")
        entry.configure(state="normal")
        entry.delete(0, tkinter.END)
        entry.insert(0, text)
        entry.configure(state=state)

    def _attach_content_menu(self, entry, on_content_changed=None):
        content_menu = ContentMenu(
            parent=entry,
            target_widget=entry,
            app_translator=self.app_translator,
            font_family=self.font_family,
            actions=[
                ContentMenu.CUT,
                ContentMenu.COPY,
                ContentMenu.PASTE,
                ContentMenu.CLEAR,
                None,
                ContentMenu.SELECT_ALL
            ],
            on_content_changed=on_content_changed,
        )
        content_menu.bind_to()
        entry.content_menu = content_menu
