from django import forms


class StyledFormMixin:
    """Adds the shared Tailwind component classes to every widget."""

    def _style(self):
        for name, field in self.fields.items():
            widget = field.widget
            css = widget.attrs.get("class", "")
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs["class"] = f"checkbox {css}".strip()
            elif isinstance(widget, forms.RadioSelect):
                continue
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = f"input select {css}".strip()
            elif isinstance(widget, forms.ClearableFileInput | forms.FileInput):
                widget.attrs["class"] = f"file-input {css}".strip()
            elif isinstance(widget, forms.Textarea):
                widget.attrs["class"] = f"input textarea {css}".strip()
                widget.attrs.setdefault("rows", 4)
            else:
                widget.attrs["class"] = f"input {css}".strip()
