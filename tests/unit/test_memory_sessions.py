from novamart.data.memory_sessions import InMemorySessionStore


def test_get_creates_and_returns_same_object():
    store = InMemorySessionStore()
    assert not store.exists("c1")
    s = store.get("c1")
    s.turns = 2
    store.save(s)
    assert store.exists("c1") and store.get("c1").turns == 2
