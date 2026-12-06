import json

from novamart.data.jsonl_sink import JsonlFileSink


def test_appends_lines(tmp_path):
    sink = JsonlFileSink(tmp_path / "sub" / "e.log")
    sink.record({"a": 1})
    sink.record({"b": 2})
    lines = (tmp_path / "sub" / "e.log").read_text().splitlines()
    assert [json.loads(l) for l in lines] == [{"a": 1}, {"b": 2}]
