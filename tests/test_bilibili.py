from app import bilibili


def test_search_bilibili_prefers_public_api(monkeypatch):
    monkeypatch.setattr(bilibili, "scan_library", lambda query: [])
    monkeypatch.setattr(bilibili, "_search_bilibili_api", lambda query, limit: [
        {"id": "BV1demo", "title": "儿歌示例", "url": "https://www.bilibili.com/video/BV1demo"}
    ])

    result = bilibili.search_bilibili("儿歌")

    assert result["source"] == "bilibili"
    assert result["results"][0]["id"] == "BV1demo"


def test_search_bilibili_uses_ytdlp_when_public_api_fails(monkeypatch):
    monkeypatch.setattr(bilibili, "scan_library", lambda query: [])
    monkeypatch.setattr(bilibili, "_search_bilibili_api", lambda query, limit: (_ for _ in ()).throw(TimeoutError()))

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, target, download=False):
            return {"_type": "playlist", "title": "儿歌 bilibili", "entries": [{
                "id": "fallback", "title": "兜底结果", "webpage_url": "https://www.bilibili.com/video/BVfallback"
            }]}

    class FakeYtDlp:
        YoutubeDL = FakeYoutubeDL

    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", FakeYtDlp())

    result = bilibili.search_bilibili("儿歌")

    assert result["source"] == "yt-dlp-fallback"
    assert result["results"][0]["id"] == "fallback"


def test_public_api_normalizes_grouped_all_search_response(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return '{"code":0,"data":{"result":[{"result_type":"video","data":[{"bvid":"BV1demo","title":"<em>儿歌</em>示例","author":"测试账号","duration":"03:21","arcurl":"http://www.bilibili.com/video/BV1demo"}]}]}}'.encode("utf-8")

    def fake_urlopen(request, timeout):
        assert "/search/all/v2?keyword=" in request.full_url
        assert timeout == 12
        return FakeResponse()

    monkeypatch.setattr(bilibili, "urlopen", fake_urlopen)

    result = bilibili._search_bilibili_api("儿歌", 1)

    assert result == [{
        "id": "BV1demo",
        "title": "儿歌示例",
        "duration": "03:21",
        "uploader": "测试账号",
        "webpage_url": "https://www.bilibili.com/video/BV1demo",
        "url": "https://www.bilibili.com/video/BV1demo",
        "local": False,
        "playlist": None,
    }]
