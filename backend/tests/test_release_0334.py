"""0.33.4: link z przycisku „Udostępnij” na Facebooku i Instagramie znowu się importuje."""

import socket

import httpx
import pytest

from app.services import fetcher, video

SHARE = "https://www.facebook.com/share/r/AbC123/?mibextid=xyz"
REEL = "https://www.facebook.com/reel/1234567890/?rdid=abc"


@pytest.fixture
def internet(monkeypatch):
    """Podmieniony internet: adres -> (kod, Location). Zwraca listę odwiedzonych adresów."""
    pages: dict[str, tuple[int, str]] = {}
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(str(request.url))
        status, location = pages.get(str(request.url), (200, ""))
        return httpx.Response(status, headers={"location": location} if location else {})

    def fake_dns(host, port, *args, **kwargs):
        address = "192.168.1.10" if host == "router.local" else "142.250.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))]

    real_client = httpx.Client
    monkeypatch.setattr(fetcher.httpx, "Client",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)
    return pages, visited


@pytest.mark.parametrize("hops", [
    {SHARE: (302, REEL)},
    {SHARE: (302, "/reel/1234567890/?rdid=abc")},
    {SHARE: (302, "https://m.facebook.com/share/r/AbC123/"), "https://m.facebook.com/share/r/AbC123/": (301, REEL)},
    {SHARE: (302, "https://www.facebook.com/login/?next=https%3A%2F%2Fwww.facebook.com%2Freel%2F1234567890%2F%3Frdid%3Dabc")},
    {SHARE: (302, "https://www.facebook.com/login/?next=%2Freel%2F1234567890%2F%3Frdid%3Dabc")},
], ids=["wprost", "adres-wzgledny", "dwa-przekierowania", "strona-logowania", "logowanie-adres-wzgledny"])
def test_share_link_leads_to_reel(internet, hops):
    pages, visited = internet
    pages.update(hops)
    assert video.resolve_share_link(SHARE) == REEL
    assert visited == list(hops)  # samej rolki nie pobieramy - robi to yt-dlp


@pytest.mark.parametrize("url", [
    "https://fb.watch/abc123/", "https://www.instagram.com/share/reel/BAabc/", "https://www.facebook.com/share/v/AbC/",
])
def test_other_share_links_are_resolved(internet, url):
    pages, _ = internet
    pages[url] = (302, REEL)
    assert video.resolve_share_link(url) == REEL


def test_instagram_login_page_is_skipped(internet):
    share = "https://www.instagram.com/share/reel/BAabc/"
    internet[0][share] = (302, "https://www.instagram.com/accounts/login/?next=%2Freel%2Fabc%2F")
    assert video.resolve_share_link(share) == "https://www.instagram.com/reel/abc/"


@pytest.mark.parametrize("url", [
    REEL, "https://www.instagram.com/reel/abc/", "https://vm.tiktok.com/abc/", "https://youtu.be/abc",
])
def test_direct_links_are_left_alone(internet, url):
    assert video.resolve_share_link(url) == url
    assert internet[1] == []


@pytest.mark.parametrize("target", [
    "", "https://obca-strona.example/film", "http://router.local/admin", "file:///etc/passwd",
    "https://www.facebook.com/login/?next=http%3A%2F%2Frouter.local%2F", SHARE,
    "https://www.facebook.com/login/", "https://www.facebook.com/login/?next=https%3A%2F%2F%5Bx",
], ids=["brak", "obca-strona", "siec-domowa", "plik", "logowanie-do-sieci-domowej", "petla",
        "logowanie-bez-adresu", "zly-adres"])
def test_share_link_never_leaves_video_sites(internet, target):
    pages, visited = internet
    pages[SHARE] = (302 if target else 200, target)
    with pytest.raises(fetcher.FetchError, match="linku do filmu"):
        video.resolve_share_link(SHARE)
    assert set(visited) == {SHARE}  # niczego poza Facebookiem nie odwiedzamy


def test_share_link_without_internet(monkeypatch):
    def no_internet(request):
        raise httpx.ConnectTimeout("brak sieci")

    real_client = httpx.Client
    monkeypatch.setattr(fetcher, "ensure_internet_host", lambda host: None)
    monkeypatch.setattr(fetcher.httpx, "Client",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(no_internet), **kwargs))
    with pytest.raises(fetcher.FetchError, match="nie odpowiada"):
        video.resolve_share_link(SHARE)


def test_share_link_pointing_home_is_refused(internet, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))])
    with pytest.raises(fetcher.FetchError, match="sieci domowej"):
        video.resolve_share_link(SHARE)
    assert internet[1] == []


def test_ytdlp_gets_resolved_address(internet, monkeypatch):
    internet[0][SHARE] = (302, REEL)
    seen = []

    class FakeYdl:
        def __init__(self, options):
            assert "-generic" in options["allowed_extractors"]  # zabezpieczenie z 0.31.2 zostaje

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def extract_info(self, url, download):
            seen.append(url)
            return {"title": "Makaron", "description": "makaron 200 g"}

    monkeypatch.setattr(video.ytdlp_update.module(), "YoutubeDL", FakeYdl)
    page = video.read_video(SHARE)
    assert seen == [REEL]
    assert "makaron 200 g" in page.text
