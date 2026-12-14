"""Adaptive height text block based on CTkLabel.

The width is allocated by the geometry manager of the parent container.
The text block only rewraps according to the final width it receives,
then syncs its own height to the height of the wrapped content,
avoiding the blank space or text truncation caused by a fixed height.

Use CTkTextBlock for section headings, card titles and descriptions, and for
translated strings of varying length, as long as the parent owns the width
(pack(fill="x") / grid(sticky="ew")) and the text may wrap. Keep CTkLabel for
single-line or fixed-size elements such as navigation item text, icon glyphs and
button captions, whose height is dictated by the surrounding layout.
"""

import tkinter

import customtkinter


class CTkTextBlock(customtkinter.CTkLabel):
    """Adaptive height text block based on CTkLabel.

    The width is allocated by the geometry manager of the parent container.
    The text block only rewraps according to the final width it receives,
    then syncs its own height to the height of the wrapped content,
    avoiding the blank space or text truncation caused by a fixed height.
    """

    # Merging multiple measurement requests in the same layout pass
    # is approximately equivalent to one screen refresh.
    _FIT_DELAY_MS = 16
    _LAYOUT_KEYS = frozenset({"text", "font", "padx", "pady", "corner_radius", "height"})
    _WRAP_INSET_KEYS = frozenset({"padx", "corner_radius"})

    def __init__(self, master, text="", min_lines=1, **kwargs):
        self._min_lines = max(1, int(min_lines))
        self._fit_after_id = None
        self._wrap_width = 0
        # Base height is 28 pixels, which is the same as the default height of CTkLabel.
        # This ensures that single-line text blocks have the same top and bottom padding as normal labels.
        self._base_height = kwargs.get("height") or 28

        kwargs.setdefault("anchor", "w")
        kwargs.setdefault("justify", "left")
        super().__init__(master=master, text=text, **kwargs)

        # Disable grid propagation to avoid the text block from pushing the parent container's column width.
        # This is necessary because the text block's height is determined by the wrapped content.
        self.grid_propagate(False)

        # Bind <Configure> event to fit the text block's height when the parent changes size.
        # bind() returns a Tcl command name, which destroy() clears after unbinding,
        # so the attribute has to accept None as well.
        self._configure_bind_id: str | None = tkinter.Frame.bind(
            self, "<Configure>", self._on_configure, add="+"
        )
        self._schedule_fit()

    def configure(self, require_redraw=False, **kwargs):
        if "height" in kwargs and kwargs["height"] is not None:
            self._base_height = kwargs["height"]

        if self._WRAP_INSET_KEYS.intersection(kwargs.keys()):
            self._wrap_width = 0

        needs_fit = bool(self._LAYOUT_KEYS.intersection(kwargs.keys()))
        super().configure(require_redraw=require_redraw, **kwargs)
        if needs_fit:
            self._schedule_fit(self._FIT_DELAY_MS)

    def _on_configure(self, event):
        if event.width > 1 and event.width != self._wrap_width:
            self._schedule_fit(self._FIT_DELAY_MS)

    def _schedule_fit(self, delay_ms=None):
        if not self.winfo_exists():
            return

        if self._fit_after_id is not None:
            if delay_ms is None:
                self.after_cancel(self._fit_after_id)
                self._fit_after_id = None
            else:
                return

        if delay_ms is None:
            self._fit_after_id = self.after_idle(self._fit_height)
        else:
            self._fit_after_id = self.after(delay_ms, self._fit_height)

    def _fit_height(self):
        self._fit_after_id = None
        if not self.winfo_exists():
            return

        width = self.winfo_width()
        if width <= 1:
            # The initial layout has not been completed yet;
            # wait for <Configure> to return the actual width before calculating the height.
            return

        if width != self._wrap_width:
            self._wrap_width = width
            customtkinter.CTkLabel.configure(
                self,
                wraplength=self._reverse_widget_scaling(self._text_width(width)),
            )

        self._label.update_idletasks()
        if not self.winfo_exists():
            return

        content_height = max(self._label.winfo_reqheight(), self._min_content_height())
        height = int(self._reverse_widget_scaling(content_height))
        if height != int(self._desired_height):
            customtkinter.CTkLabel.configure(self, height=height)

    def _text_width(self, width):
        # Rounded corner padding and text padding will both consume line width;
        # if not deducted, it will be cut off on the right side.
        horizontal_inset = self._apply_widget_scaling(
            2 * (self._corner_radius + self._label_padding("padx"))
        )
        return max(1, int(width - horizontal_inset))

    def _min_content_height(self):
        # Returns scaled pixels to match _label.winfo_reqheight().
        # CTkLabel passes pady directly to tkinter.Label without scaling.
        pady_raw = 2 * self._label_padding("pady")
        lines_height = self._min_lines * self._line_height() + pady_raw
        base_scaled = self._apply_widget_scaling(self._base_height)
        return max(lines_height, base_scaled)

    def _line_height(self):
        return int(self.tk.call("font", "metrics", self._label.cget("font"), "-linespace"))

    def _label_padding(self, option):
        value = self._label.cget(option)
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def _update_font(self):
        super()._update_font()
        self._schedule_fit(self._FIT_DELAY_MS)

    def _set_scaling(self, *args, **kwargs):
        self._wrap_width = 0
        super()._set_scaling(*args, **kwargs)
        self._schedule_fit(self._FIT_DELAY_MS)

    def destroy(self):
        if self._fit_after_id is not None:
            try:
                self.after_cancel(self._fit_after_id)
            except tkinter.TclError:
                pass
            self._fit_after_id = None

        if self._configure_bind_id is not None:
            try:
                tkinter.Frame.unbind(self, "<Configure>", self._configure_bind_id)
            except tkinter.TclError:
                pass
            self._configure_bind_id = None

        super().destroy()
