"""The public errors translate the plugins' next call into a dispatcher hint."""

from mcp_dispatch import DispatchError

from precis_static import BadInput, Unavailable


def test_dispatch_distinguishes_invalid_input_from_an_unavailable_tool() -> None:
    """Keep the caller's retry hint on bad input and omit it when none is supplied."""
    retry = 'get {"path": "calc/eval", "q": "2+2"}'
    invalid = BadInput("Missing expression", next=retry)
    missing = Unavailable("Library missing")

    assert isinstance(invalid, DispatchError)
    assert invalid.render() == f"[error:BadInput] Missing expression\nhint: {retry}"
    assert isinstance(missing, DispatchError)
    assert missing.render() == "[error:Unavailable] Library missing"
