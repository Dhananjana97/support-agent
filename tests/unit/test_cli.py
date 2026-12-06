import logging

import pytest

from novamart.presentation import cli


@pytest.fixture()
def restore_logging():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for h in root.handlers:
        if h not in handlers:
            h.close()
    root.handlers[:] = handlers
    root.setLevel(level)


def test_logging_goes_to_file_not_terminal(tmp_path, capsys, restore_logging):
    log_file = tmp_path / "logs" / "app.log"
    cli.setup_logging(log_file)
    try:
        raise TimeoutError("boom")
    except TimeoutError:
        logging.getLogger("novamart.test").exception("Agent call failed")
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err and "Traceback" not in captured.out
    assert "Traceback" in log_file.read_text()


def test_startup_failure_prints_friendly_message(monkeypatch, capsys, tmp_path, restore_logging):
    monkeypatch.setattr(cli, "LOG_PATH", tmp_path / "app.log")

    def boom(_settings):
        raise RuntimeError("DefaultAzureCredential failed to retrieve a token")

    monkeypatch.setattr(cli, "build_support_service", boom)
    assert cli.main() == 1
    out = capsys.readouterr()
    assert cli.STARTUP_ERROR in out.out
    assert "Traceback" not in out.out + out.err
