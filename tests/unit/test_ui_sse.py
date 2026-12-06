from ui.sse import parse_sse_lines


def test_parse_sse_lines():
    lines = ['data: {"type": "delta", "text": "Hi"}', "", 'data: {"type": "done", "result": {"reply": "Hi"}}', ""]
    assert list(parse_sse_lines(lines)) == [
        {"type": "delta", "text": "Hi"},
        {"type": "done", "result": {"reply": "Hi"}},
    ]


def test_ignores_non_data_lines():
    assert list(parse_sse_lines([": keep-alive", "event: ping", ""])) == []
