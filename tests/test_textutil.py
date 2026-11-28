from pr_sentry.textutil import clamp_len


def test_short_text_unchanged():
    assert clamp_len("hello", 10) == "hello"


def test_long_text_cut_with_ellipsis():
    out = clamp_len("x" * 500, 100)
    assert len(out) <= 100 and out.endswith("…")


def test_bad_limit_rejected():
    try:
        clamp_len("x", 0)
    except ValueError:
        return
    raise AssertionError("expected ValueError")
