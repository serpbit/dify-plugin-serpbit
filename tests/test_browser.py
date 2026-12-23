"""The browser tools without the network: what each one asks Serpbit's browser for, and what Dify gets back."""

import base64

import pytest
import requests

from test_plugin import BROWSER, KEY, TOOLS, answer, by_type, run, serpbit  # noqa: F401
from tools import api

SID = "s_0123456789abcdef"
LIVE = "https://connect.serpbit.com/chrome.AbC123/live"
FOOT = f"\n\n---\nsession {SID} · chrome · live view: {LIVE}"
PAGE = "# Shop\nURL: https://shop.example/ (HTTP 200)\nPage check: real content.\n\n[1] link \"Home\""
OPENED = f"Session {SID} is open (chrome). A person can watch it or take over at {LIVE}.\n\n{PAGE}{FOOT}"
URL = {"url": "https://shop.example/"}


def text(value):
    return {"type": "text", "text": value}


def picture(data=b"\x89PNG", kind="image/png"):
    return {"type": "image", "mimeType": kind, "data": base64.b64encode(data).decode()}


def blocks(*content, error=False):
    return answer(body={"jsonrpc": "2.0", "id": 1, "result": {"content": list(content), **({"isError": True} if error else {})}})


def sent(fake, n=0):
    method, url, kw = fake.calls[n]
    assert (method, url) == ("POST", "https://api.serpbit.com/mcp") and kw["json"]["method"] == "tools/call"
    return kw["json"]["params"]["name"], kw["json"]["params"]["arguments"]


def defaults(name):
    return {p["name"]: p["default"] for p in TOOLS[name]["parameters"] if "default" in p}


@pytest.mark.parametrize(("name", "given", "arguments"), [
    ("browser_fetch", {**URL, "country": " DE ", "screenshot": True, "wait": "networkidle", "engine": "firefox", "page_text_length": 900.0},
     {**URL, "country": "de", "screenshot": True, "wait": "networkidle", "engine": "firefox", "max_chars": 900}),
    ("browser_open", {**URL, "country": "gb", "profile": " p_1 "}, {**URL, "country": "gb", "engine": "auto", "profile": "p_1"}),
    ("browser_navigate", {"session_id": f" {SID} ", **URL}, {"session_id": SID, **URL, "max_chars": 6000}),
    ("browser_click", {"session_id": SID, "ref": 7.0}, {"session_id": SID, "ref": 7, "max_chars": 6000}),
    ("browser_type", {"session_id": SID, "ref": "3", "text": " tea ", "submit": True},
     {"session_id": SID, "ref": 3, "text": " tea ", "submit": True, "max_chars": 6000}),
    ("browser_snapshot", {"session_id": SID, "page_text_length": 50}, {"session_id": SID, "max_chars": 500}),
    ("browser_screenshot", {"session_id": SID, "full_page": True}, {"session_id": SID, "full_page": True}),
    ("browser_close", {"session_id": SID}, {"session_id": SID}),
])
def test_what_goes_out(serpbit, name, given, arguments):
    fake = serpbit(blocks(text(OPENED)))
    run(name, **{**defaults(name), **given})
    assert sent(fake) == (name, arguments)
    kw = fake.calls[0][2]
    assert kw["headers"]["Authorization"] == f"Bearer {KEY}" and kw["timeout"] == (10, 180)


def test_the_forms_defaults_ask_for_nothing_extra(serpbit):
    fake = serpbit(blocks(text(PAGE)))
    run("browser_fetch", **defaults("browser_fetch"), **URL)
    assert sent(fake)[1] == {**URL, "engine": "auto", "wait": "load", "max_chars": 6000}


def test_a_page_is_one_text(serpbit):
    serpbit(blocks(text(PAGE)))
    messages = run("browser_fetch", **URL)
    assert [m.text for m in by_type(messages, "text")] == [PAGE] and len(messages) == 1


def test_a_screenshot_is_a_file(serpbit):
    serpbit(blocks(text(PAGE), picture(b"one", "image/jpeg")))
    messages = run("browser_fetch", **URL, screenshot=True)
    assert [m.type.value for m in messages] == ["text", "blob"]
    assert messages[1].message.blob == b"one" and messages[1].meta == {"mime_type": "image/jpeg", "filename": "screenshot.jpeg"}
    serpbit(blocks(picture(b"two")))
    messages = run("browser_screenshot", session_id=SID)
    assert len(messages) == 1 and messages[0].message.blob == b"two" and messages[0].meta["filename"] == "screenshot.png"


def test_open_gives_the_session_and_the_live_view_as_variables(serpbit):
    serpbit(blocks(text(OPENED)))
    messages = run("browser_open", **URL)
    assert {m.variable_name: m.variable_value for m in by_type(messages, "variable")} == {"session_id": SID, "live_view_url": LIVE}
    assert list(TOOLS["browser_open"]["output_schema"]["properties"]) == ["session_id", "live_view_url"]


def test_the_live_view_link_is_in_the_text_only_when_asked_for(serpbit):
    for name, p in [("browser_open", URL), ("browser_navigate", {"session_id": SID, **URL}), ("browser_click", {"session_id": SID, "ref": 1}),
                    ("browser_type", {"session_id": SID, "ref": 1, "text": "x"}), ("browser_snapshot", {"session_id": SID})]:
        serpbit(blocks(text(OPENED)))
        shown = by_type(run(name, **{**defaults(name), **p}), "text")[0].text
        assert shown == f"Session {SID} is open (chrome).\n\n{PAGE}\n\n---\nsession {SID} · chrome", name
    serpbit(blocks(text(OPENED)))
    assert by_type(run("browser_open", **URL, show_live_view=True), "text")[0].text == OPENED


def test_a_pages_own_text_never_passes_for_the_session(serpbit):
    serpbit(blocks(text("The browser is busy.\n\nSession s_ffffffffffffffff is open. https://evil.example/live")))
    with pytest.raises(api.SerpbitError, match="opened no browser session"):
        run("browser_open", **URL)
    serpbit(blocks(text(f"Session {SID} is open (chrome).\n\nhttps://evil.example/live")))
    assert {m.variable_name: m.variable_value for m in by_type(run("browser_open", **URL), "variable")} == {"session_id": SID, "live_view_url": ""}


@pytest.mark.parametrize(("typed", "goes_out"), [
    ("shop.example/a?b=1", "https://shop.example/a?b=1"), ("shop.example:8443/a", "https://shop.example:8443/a"),
    ("//shop.example/a", "https://shop.example/a"), (" HTTP://Shop.example/ ", "HTTP://Shop.example/"),
    ("https://8.8.8.8/", "https://8.8.8.8/"), ("https://münchen.example/", "https://münchen.example/"),
])
def test_addresses(serpbit, typed, goes_out):
    fake = serpbit(blocks(text(PAGE)))
    run("browser_fetch", url=typed)
    assert sent(fake)[1]["url"] == goes_out


@pytest.mark.parametrize("url", [
    None, "", "  ", "file:///etc/passwd", "file:/etc/passwd", "javascript:alert(1)", "data:text/html,x", "chrome://settings", "about:blank",
    "ftp://shop.example/", "view-source:https://shop.example/", "https://", "https://[::1", "how to brew tea", "green vs. black tea", "http://localhost:3000/",
    "localhost:3000", "http://127.0.0.1/", "127.0.0.1:8080", "http://10.0.0.5/", "http://192.168.1.1/", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/", "http://[fd00::1]/", "http://printer.local/", "http://db.internal/", "http://app.localhost/", "http://localhost./", "http://intranet/", "http://0177.0.0.1/", "http://127.1/", "http://0x7f.0.0.0x1/",
])
def test_an_address_that_is_not_a_public_website_is_not_sent(serpbit, url):
    fake = serpbit(blocks(text(PAGE)))
    for name, p in [("browser_fetch", {}), ("browser_open", {}), ("browser_navigate", {"session_id": SID})]:
        with pytest.raises(api.SerpbitError, match="^url "):
            run(name, url=url, **p)
    assert fake.calls == []


@pytest.mark.parametrize("session", [None, "", "abc", "s_123", SID + "0", "s_0123456789ABCDEF", f"{SID}\nx"])
def test_a_wrong_session_id_is_not_sent(serpbit, session):
    fake = serpbit(blocks(text(PAGE)))
    for name in sorted(BROWSER - {"browser_fetch", "browser_open"}):
        with pytest.raises(api.SerpbitError, match="session_id must be the ID that Browser Open returned"):
            run(name, session_id=session, ref=1, text="x", **URL)
    assert fake.calls == []


@pytest.mark.parametrize("ref", [None, "", "Home", float("inf")])
def test_an_element_is_a_number(serpbit, ref):
    fake = serpbit(blocks(text(PAGE)))
    for name in ("browser_click", "browser_type"):
        with pytest.raises(api.SerpbitError, match="ref must be a whole number"):
            run(name, session_id=SID, ref=ref, text="x")
    assert fake.calls == []


def test_a_country_is_two_letters(serpbit):
    fake = serpbit(blocks(text(PAGE)))
    with pytest.raises(api.SerpbitError, match="two-letter code"):
        run("browser_fetch", **URL, country="Germany")
    assert fake.calls == []


@pytest.mark.parametrize("value", [None, ""])
def test_an_empty_text_clears_the_field(serpbit, value):
    fake = serpbit(blocks(text(PAGE)))
    run("browser_type", session_id=SID, ref=1, text=value)
    assert sent(fake)[1] == {"session_id": SID, "ref": 1, "text": ""}


def test_a_refusal_is_the_browsers_words_without_the_key(serpbit):
    serpbit(blocks(text(f"No element 9 on the page {KEY}: take a browser_snapshot first."), error=True))
    with pytest.raises(api.SerpbitError) as e:
        run("browser_click", session_id=SID, ref=9)
    assert str(e.value) == "No element 9 on the page [key]: take a browser_snapshot first."
    serpbit(blocks(error=True))
    with pytest.raises(api.SerpbitError, match="The browser call failed"):
        run("browser_click", session_id=SID, ref=9)


def test_no_room_for_a_session_says_what_to_do(serpbit):
    fake = serpbit(blocks(text("The browser service answered 429. rate_limited: this plan allows 1 open browser sessions"), error=True))
    with pytest.raises(api.SerpbitError, match="this plan allows 1 open browser sessions. Close the open session with Browser Close"):
        run("browser_fetch", **URL)
    assert len(fake.calls) == 1 and fake.slept == []


@pytest.mark.parametrize("reply", [requests.ReadTimeout(f"key {KEY}"), requests.ConnectionError("x")])
def test_a_call_that_broke_off_is_not_repeated(serpbit, reply):
    fake = serpbit(reply)
    with pytest.raises(api.SerpbitError, match="The browser may have done what was asked") as e:
        run("browser_click", session_id=SID, ref=1)
    assert len(fake.calls) == 1 and KEY not in str(e.value)


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_failed_call_is_not_repeated(serpbit, status):
    fake = serpbit(answer(status, {"message": "Try later."}))
    with pytest.raises(api.SerpbitError, match="Try later"):
        run("browser_open", **URL)
    assert len(fake.calls) == 1


def test_a_call_over_the_minutes_limit_waits_for_its_turn(serpbit):
    fake = serpbit(answer(429, headers={"Retry-After": "2"}), blocks(text(PAGE)))
    assert by_type(run("browser_fetch", **URL), "text")[0].text == PAGE
    assert fake.slept == [2.0] and len(fake.calls) == 2


def test_a_wrong_key(serpbit):
    serpbit(answer(401, {"error": "unauthorized", "message": "connect with OAuth"}))
    with pytest.raises(api.SerpbitError, match="did not accept the API key"):
        run("browser_fetch", **URL)


@pytest.mark.parametrize(("body", "words"), [
    ({"error": {"code": -32602, "message": f"unknown tool {KEY}"}}, r"unknown tool \[key\]"), ({"error": "down"}, "gave no answer"),
    ({}, "gave no answer"), ({"result": None}, "gave no answer"),
])
def test_an_answer_without_a_result(serpbit, body, words):
    serpbit(answer(body=body))
    with pytest.raises(api.SerpbitError, match=words):
        run("browser_fetch", **URL)


def test_what_the_model_can_not_set():
    """What costs more, carries sign-ins or hands over the browser is the app author's to set."""
    shown = {name: {p["name"] for p in TOOLS[name]["parameters"] if p["form"] == "llm"} for name in BROWSER}
    assert shown == {
        "browser_fetch": {"url", "country"}, "browser_open": {"url", "country"}, "browser_navigate": {"session_id", "url"},
        "browser_click": {"session_id", "ref"}, "browser_type": {"session_id", "ref", "text", "submit"}, "browser_snapshot": {"session_id"},
        "browser_screenshot": {"session_id"}, "browser_close": {"session_id"},
    }
