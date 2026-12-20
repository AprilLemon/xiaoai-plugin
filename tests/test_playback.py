from app.playback import PlaybackStore


def test_blacklist_skips_matching_queue_item(tmp_path, monkeypatch):
    from app import playback as playback_module

    monkeypatch.setattr(playback_module.settings, "queue_path", tmp_path / "queue.json")
    monkeypatch.setattr(playback_module.settings, "blacklist_path", tmp_path / "blacklist.json")
    store = PlaybackStore()
    store.add({"id": "blocked", "title": "不想听", "url": "https://example.com/blocked"})
    store.add({"id": "keep", "title": "保留", "url": "https://example.com/keep"})
    store.add_blacklist({"id": "blocked", "title": "不想听"})
    assert store.pop_next()["id"] == "keep"
    assert store.pop_next() is None


def test_queue_can_peek_remove_and_clear(tmp_path, monkeypatch):
    from app import playback as playback_module

    monkeypatch.setattr(playback_module.settings, "queue_path", tmp_path / "queue.json")
    monkeypatch.setattr(playback_module.settings, "blacklist_path", tmp_path / "blacklist.json")
    store = PlaybackStore()
    store.add({"id": "first", "title": "第一首", "url": "/media/first.mp3"})
    store.add({"id": "second", "title": "第二首", "url": "/media/second.mp3"})
    assert store.peek_next()["id"] == "first"
    assert store.remove_by_id("first") is True
    assert store.peek_next()["id"] == "second"
    store.clear()
    assert store.snapshot()["queue"] == []
