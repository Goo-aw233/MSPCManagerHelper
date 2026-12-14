import customtkinter

from .base_page_widgets import BaseWidgets
from .content_menu import ContentMenu
from .ctk_icon_button import CTkIconButton
from .ctk_textblock import CTkTextBlock


class HomePageWidgets(BaseWidgets):
    def _create_section_label_with_button(self, text, button_text, command, icon_char="", icon_size=16):
        container = customtkinter.CTkFrame(self.scroll_frame, fg_color="transparent")
        container.pack(fill="x", padx=25, pady=(20, 10))

        label = CTkTextBlock(
            container,
            text=text,
            font=customtkinter.CTkFont(family=self.font_family, size=16, weight="bold"),
            anchor="w"
        )

        button = CTkIconButton(
            container,
            text=button_text,
            icon_char=icon_char,
            icon_size=icon_size,
            font=customtkinter.CTkFont(family=self.font_family, size=12),
            command=command
        )
        button.pack(side="right")
        # Pack the title last so it takes the remaining width and can wrap.
        label.pack(side="left", fill="x", expand=True)
        return button

    def _create_selectable_text_card(self, parent, title, description, widget_constructor=None, **widget_kwargs):
        """Card whose description must stay selectable and copyable.

        The description keeps a CTkTextbox because it holds multi-line system facts
        that users copy out of the window. Every other card text on this page uses
        CTkTextBlock.
        """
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
            # Follow the line count, capped so longer output scrolls inside the card.
            line_count = description.count("\n") + 1
            content_height = line_count * 22 + 10
            min_height, max_height = 50, 130
            desc_textbox = customtkinter.CTkTextbox(
                text_frame,
                font=customtkinter.CTkFont(family=self.font_family, size=12),
                text_color="gray50",    # CTkTextbox does not support dual-mode text_color ("gray50", "gray70").
                fg_color="transparent",
                wrap="word",
                height=min(max(min_height, content_height), max_height),
                activate_scrollbars=content_height > max_height,
                border_width=0
            )
            desc_textbox.pack(fill="x", pady=(0, 5))
            desc_textbox.insert("1.0", description)
            desc_textbox.configure(state="disabled")
            content_menu = ContentMenu(
                parent=desc_textbox,
                target_widget=desc_textbox,
                app_translator=self.app_translator,
                font_family=self.font_family,
                actions=[ContentMenu.COPY, None, ContentMenu.SELECT_ALL]
            )
            content_menu.bind_to()
            # Keep the menu referenced by the widget so it is not garbage collected.
            setattr(desc_textbox, "content_menu", content_menu)

        # Widget Column
        if widget_constructor:
            # Inject font family if not present and if the widget supports it (most CTk widgets do).
            if "font" not in widget_kwargs:
                widget_kwargs["font"] = customtkinter.CTkFont(family=self.font_family)

            widget = widget_constructor(container, **widget_kwargs)
            widget.pack(side="right", padx=5)
            return widget
        return None
