"""Small text helpers used by report formatting."""


def clamp_len(text, limit=280):
    """Truncate text to limit chars, appending an ellipsis when cut."""
    if limit < 1:
        raise ValueError("limit must be positive")
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
