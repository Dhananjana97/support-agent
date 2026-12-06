from novamart.config import ROOT


def test_runtime_data_never_copied_into_image():
    ignored = (ROOT / ".dockerignore").read_text().split()
    for entry in ("data", "logs", ".env"):
        assert entry in ignored or f"{entry}/" in ignored, entry
