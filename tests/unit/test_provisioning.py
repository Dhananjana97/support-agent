from novamart.data.foundry.provisioning import build_agent_definition
from tests.fakes import make_settings


def test_definition_uses_prompt_and_model(tmp_path):
    settings = make_settings(tmp_path)
    definition = build_agent_definition(settings, vector_store_id=None, function_tools=[])
    assert definition.model == "gpt-5-mini"
    assert definition.instructions == settings.prompt_path.read_text(encoding="utf-8")
    assert not definition.tools


from types import SimpleNamespace  # noqa: E402

from novamart.config import ROOT  # noqa: E402
from novamart.data.foundry.provisioning import ensure_vector_store  # noqa: E402


class FakeStoreFiles:
    def __init__(self, existing):
        self.existing = existing
        self.uploaded = []

    def list(self, vector_store_id):
        return [SimpleNamespace(id=f"f{i}", status="completed") for i in range(self.existing)]

    def upload_and_poll(self, vector_store_id, file):
        self.uploaded.append(file.name)
        return SimpleNamespace(id="new", status="completed")


class FakeStores:
    def __init__(self, names, existing_files):
        self.names = names
        self.files = FakeStoreFiles(existing_files)
        self.created, self.deleted = [], []

    def list(self):
        return [SimpleNamespace(id=f"vs_{n}", name=n) for n in self.names]

    def create(self, name):
        self.created.append(name)
        return SimpleNamespace(id="vs_new", name=name)

    def delete(self, vector_store_id):
        self.deleted.append(vector_store_id)


def _settings_with_docs(tmp_path):
    pack = ROOT / "Test_Candidate_Pack"
    return make_settings(tmp_path, policy_files=(
        pack / "returns_policy.pdf", pack / "warranty_policy.pdf", pack / "shipping_faq.docx"))


def test_reuses_complete_store(tmp_path):
    client = SimpleNamespace(vector_stores=FakeStores(["novamart-policies"], existing_files=3))
    assert ensure_vector_store(client, _settings_with_docs(tmp_path)) == "vs_novamart-policies"
    assert client.vector_stores.created == []


def test_creates_and_uploads_when_missing(tmp_path):
    client = SimpleNamespace(vector_stores=FakeStores([], existing_files=0))
    assert ensure_vector_store(client, _settings_with_docs(tmp_path)) == "vs_new"
    assert len(client.vector_stores.files.uploaded) == 3


def test_recreates_incomplete_store(tmp_path):
    client = SimpleNamespace(vector_stores=FakeStores(["novamart-policies"], existing_files=1))
    assert ensure_vector_store(client, _settings_with_docs(tmp_path)) == "vs_new"
    assert client.vector_stores.deleted == ["vs_novamart-policies"]


def test_definition_includes_file_search(tmp_path):
    definition = build_agent_definition(make_settings(tmp_path), vector_store_id="vs_1", function_tools=[])
    assert definition.tools[0].vector_store_ids == ["vs_1"]
