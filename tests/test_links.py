import json
import unittest

from lovi import engine, links, threads

V = "dQw4w9WgXcQ"
YT = f"https://www.youtube.com/watch?v={V}"


CASES_YOUTUBE = [
    (f"https://youtu.be/{V}?si=abc", YT),
    (f"youtu.be/{V}", YT),
    (f"https://m.youtube.com/watch?v={V}&feature=share", YT),
    (f"https://music.youtube.com/watch?v={V}&si=x", YT),
    (f"https://www.youtube.com/live/{V}?si=x", YT),
    (f"https://www.youtube.com/embed/{V}", YT),
    (f"https://www.youtube-nocookie.com/embed/{V}?rel=0", YT),
    (f"https://www.youtube.com/v/{V}", YT),
    (f"https://youtu.be/{V}?t=42", YT + "&t=42"),
    (f"https://www.youtube.com/shorts/{V}?feature=share", f"https://www.youtube.com/shorts/{V}"),
    (f"https://youtube.com/shorts/{V}", f"https://www.youtube.com/shorts/{V}"),
    ("https://www.youtube.com/attribution_link?u=%2Fwatch%3Fv%3D" + V + "%26feature%3Dshare", YT),
    ("https://m.youtube.com/playlist?list=PL123&si=x", "https://www.youtube.com/playlist?list=PL123"),
    ("https://youtube.com/@mkbhd/videos?si=x", "https://www.youtube.com/@mkbhd/videos"),
]


def test_youtube():
    for raw, want in CASES_YOUTUBE:
        assert links.find(raw) == [want], raw


CASES_INSTAGRAM = [
    ("https://www.instagram.com/reel/C1AbCdEfGh/?igsh=xyz", "https://www.instagram.com/reel/C1AbCdEfGh/"),
    ("https://www.instagram.com/reels/C1AbCdEfGh/", "https://www.instagram.com/reel/C1AbCdEfGh/"),
    ("https://instagram.com/p/C1AbCdEfGh?img_index=2&utm_source=ig_web_copy_link",
     "https://www.instagram.com/p/C1AbCdEfGh/"),
    ("https://www.instagram.com/someuser/reel/C1AbCdEfGh/", "https://www.instagram.com/reel/C1AbCdEfGh/"),
    ("https://instagr.am/p/C1AbCdEfGh", "https://www.instagram.com/p/C1AbCdEfGh/"),
    ("https://www.ddinstagram.com/reel/C1AbCdEfGh/", "https://www.instagram.com/reel/C1AbCdEfGh/"),
    ("https://m.instagram.com/tv/C1AbCdEfGh", "https://www.instagram.com/tv/C1AbCdEfGh/"),
    ("instagram.com/nasa?igsh=1", "https://www.instagram.com/nasa/"),
]


def test_instagram():
    for raw, want in CASES_INSTAGRAM:
        assert links.find(raw) == [want], raw


CASES_TIKTOK = [
    ("https://www.tiktok.com/@user/video/7312345678901234567?is_from_webapp=1&sender_device=pc",
     "https://www.tiktok.com/@user/video/7312345678901234567"),
    ("https://vm.tiktok.com/ZMabcdef/", "https://vm.tiktok.com/ZMabcdef/"),
    ("vt.tiktok.com/ZSabcdef/", "https://vt.tiktok.com/ZSabcdef/"),
    ("https://m.tiktok.com/v/7312345678901234567.html", "https://www.tiktok.com/@/video/7312345678901234567"),
    ("https://www.tiktok.com/embed/v2/7312345678901234567", "https://www.tiktok.com/@/video/7312345678901234567"),
    ("https://www.tiktok.com/@user/photo/7312345678901234567?_r=1",
     "https://www.tiktok.com/@user/photo/7312345678901234567"),
]


def test_tiktok():
    for raw, want in CASES_TIKTOK:
        assert links.find(raw) == [want], raw


def test_threads_links():
    for raw in ("https://www.threads.net/@zuck/post/C8abc123XYZ?xmt=AQG",
                "threads.com/@zuck/post/C8abc123XYZ", "https://threads.net/@zuck/post/C8abc123XYZ/"):
        assert links.find(raw) == ["https://www.threads.com/@zuck/post/C8abc123XYZ"]
        assert threads.post_of(links.find(raw)[0]) == ("zuck", "C8abc123XYZ")
    assert threads.post_of("https://www.threads.com/@zuck") is None
    assert engine.platform_of("https://www.threads.com/@zuck/post/C8abc") == "Threads"


def test_text_with_many_links():
    text = (f"Глянь youtu.be/{V}, а ещё (https://www.tiktok.com/@a/video/7312345678901234567?_t=1)"
            " и instagram.com/reel/C1AbCdEfGh!  И снова https://youtu.be/" + V)
    assert links.find(text) == [YT, "https://www.tiktok.com/@a/video/7312345678901234567",
                                "https://www.instagram.com/reel/C1AbCdEfGh/"]
    assert engine.find_urls("почта me@youtube.com и сайт example.org") == []


def test_other_sites_untouched():
    assert links.find("https://vimeo.com/12345?share=copy") == ["https://vimeo.com/12345?share=copy"]
    assert links.find("https://t.me/durov/123?single") == ["https://t.me/durov/123?single="]
    assert links.find("https://mobile.twitter.com/a/status/1?s=20") == ["https://twitter.com/a/status/1?s=20"]


def test_share_links_resolve():
    assert links.needs_resolve("https://www.instagram.com/share/reel/BAabc123/")
    assert not links.needs_resolve("https://www.instagram.com/reel/C1AbCdEfGh/")

    class Answer:
        url = "https://www.instagram.com/reel/C1AbCdEfGh/?igsh=zz"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    assert links.resolve("https://www.instagram.com/share/reel/BAabc123/", lambda u: Answer()) \
        == "https://www.instagram.com/reel/C1AbCdEfGh/"

    def broken(_):
        raise OSError("нет сети")
    assert links.resolve("https://pin.it/x", broken) == "https://pin.it/x"


def _page(post):
    return "<html><head><meta property=\"og:title\" content=\"Zuck on Threads\"></head><script>" \
           + json.dumps({"data": {"post": post}}).replace("/", "\\/") + "</script></html>"


def test_threads_reads_video_and_carousel():
    video = {"pk": "1", "code": "C8abc123XYZ", "carousel_media": None,
             "video_versions": [{"type": 101, "url": "https://cdn/v_small.mp4", "width": 480},
                                {"type": 102, "url": "https://cdn/v_big.mp4?a=1&b=2", "width": 1080}],
             "image_versions2": {"candidates": [{"url": "https://cdn/p.jpg", "width": 1080}]}}
    items, title = threads.read(_page(video), ("zuck", "C8abc123XYZ"))
    assert items == [{"link": "https://cdn/v_big.mp4?a=1&b=2", "thumb": "https://cdn/p.jpg", "video": True}]
    assert title == "Zuck on Threads"

    carousel = {"pk": "2", "code": "C9xyz", "video_versions": None, "carousel_media": [
        {"image_versions2": {"candidates": [{"url": "https://cdn/1.jpg", "width": 1440},
                                            {"url": "https://cdn/1s.jpg", "width": 320}]},
         "video_versions": None},
        {"image_versions2": {"candidates": [{"url": "https://cdn/2.jpg", "width": 1080}]},
         "video_versions": [{"url": "https://cdn/2.mp4", "width": 720}]}]}
    items, _ = threads.read(_page(carousel), ("zuck", "C9xyz"))
    assert [i["link"] for i in items] == ["https://cdn/1.jpg", "https://cdn/2.mp4"]
    assert [i["video"] for i in items] == [False, True]


def test_threads_text_only_post():
    post = {"pk": "3", "code": "Ctext1", "carousel_media": None, "video_versions": None,
            "image_versions2": {"candidates": []}}
    try:
        threads.read(_page(post), ("zuck", "Ctext1"))
    except ValueError as exc:
        assert "только текст" in str(exc)
    else:
        raise AssertionError("ждали ошибку про пост без медиа")


class Links(unittest.TestCase):
    pass


for _name, _func in list(globals().items()):
    if _name.startswith("test_") and callable(_func):
        setattr(Links, _name, staticmethod(_func))
