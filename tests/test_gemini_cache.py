import os

from app.clients import gemini


def test_cache_is_encrypted_and_roundtrips(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")
    path = gemini.CACHE / "x.bin"
    gemini._cache_write(path, {"quote": "Frau Muster, Lindenweg 7"})
    assert b"Muster" not in path.read_bytes()
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0
    assert gemini._cache_read(path) == {"quote": "Frau Muster, Lindenweg 7"}


def test_cache_with_other_key_is_a_miss(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini, "CACHE", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "key-a")
    gemini._cache_write(tmp_path / "y.bin", {"a": 1})
    monkeypatch.setenv("GEMINI_API_KEY", "key-b")
    assert gemini._cache_read(tmp_path / "y.bin") is None
