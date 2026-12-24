"""The plugin without the network: what each tool asks the API for, and what Dify gets back."""

import importlib
import json
import re
from pathlib import Path

import pytest
import requests
import yaml
from dify_plugin import Tool
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from provider.serpbit import SerpbitProvider
from tools import api

ROOT = Path(__file__).resolve().parent.parent
KEY = "sb_live_abcDEF123"
PROVIDER = yaml.safe_load((ROOT / "provider/serpbit.yaml").read_text(encoding="utf-8"))
TOOLS = {Path(p).stem: yaml.safe_load((ROOT / p).read_text(encoding="utf-8")) for p in PROVIDER["tools"]}
PATHS = {
    "google_search": ("/v1/search", "organic"),
    "google_news": ("/v1/news", "news"),
    "google_ai_mode": ("/v1/ai-mode", "references"),
    "google_shopping": ("/v1/shopping", "shopping"),
    "google_shopping_product": ("/v1/shopping/product", "sellers"),
    "google_maps": ("/v1/maps", "places"),
    "google_images": ("/v1/images", "images"),
    "google_videos": ("/v1/videos", "videos"),
    "google_autocomplete": ("/v1/autocomplete", "suggestions"),
}
BROWSER = {f"browser_{t}" for t in ("fetch", "open", "navigate", "click", "type", "snapshot", "screenshot", "close")}


def answer(status=200, body=None, text=None, headers=None):
    r = requests.Response()
    r.status_code = status
    r._content = (text if text is not None else json.dumps(body or {})).encode()
    r.headers.update(headers or {})
    return r


class Api:
    """requests.request, with answers given in order. The last one repeats."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, method, url, **kw):
        self.calls.append((method, url, kw))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


@pytest.fixture
def serpbit(monkeypatch):
    slept = []
    monkeypatch.setattr(api.time, "sleep", slept.append)

    def start(*answers):
        fake = Api(*answers)
        fake.slept = slept
        monkeypatch.setattr(api.requests, "request", fake)
        return fake

    return start


def tool(name):
    module = importlib.import_module(f"tools.{name}")
    classes = [c for c in vars(module).values() if isinstance(c, type) and issubclass(c, Tool) and c is not Tool]
    assert len(classes) == 1, "Dify loads a tool file only with one Tool class in it"
    return classes[0].from_credentials({"api_key": KEY})


def run(name, **p):
    return list(tool(name).invoke(p))


def by_type(messages, kind):
    return [m.message for m in messages if m.type.value == kind]


def test_every_tool_is_listed_and_has_a_file():
    on_disk = {p.stem for p in (ROOT / "tools").glob("*.yaml")}
    assert set(TOOLS) == on_disk == {*PATHS, "google_resolve_links", *BROWSER}
    for name, t in TOOLS.items():
        assert t["identity"]["name"] == name
        assert t["extra"]["python"]["source"] == f"tools/{name}.py"


@pytest.mark.parametrize("name", PATHS)
def test_markdown_is_one_text(serpbit, name):
    fake = serpbit(answer(text="# Résultats", headers={"Content-Type": "text/markdown"}))
    needs = "product_id" if name == "google_shopping_product" else "query"
    messages = run(name, **{needs: "42", "output": "markdown"})
    assert [m.text for m in by_type(messages, "text")] == ["# Résultats"] and len(messages) == 1
    method, url, kw = fake.calls[0]
    assert (method, url) == ("GET", "https://api.serpbit.com" + PATHS[name][0])
    assert kw["params"] == {("product_id" if needs == "product_id" else "q"): "42", "output": "md"}
    assert kw["headers"]["Authorization"] == f"Bearer {KEY}" and kw["headers"]["User-Agent"] == f"serpbit-dify/{api.VERSION}"


@pytest.mark.parametrize("name", PATHS)
def test_json_has_the_answer_and_its_list(serpbit, name):
    key = PATHS[name][1]
    fake = serpbit(answer(body={"request_id": "r1", key: [{"position": 1}]}))
    needs = "product_id" if name == "google_shopping_product" else "query"
    messages = run(name, **{needs: "42", "output": "json"})
    assert by_type(messages, "json")[0].json_object == {"request_id": "r1", key: [{"position": 1}]}
    variable = by_type(messages, "variable")[0]
    assert (variable.variable_name, variable.variable_value) == ("results", [{"position": 1}])
    assert "output" not in fake.calls[0][2]["params"]
    assert list(TOOLS[name]["output_schema"]["properties"]) == ["results"]


def test_defaults_of_the_form_are_what_the_api_takes(serpbit):
    """Dify sends each form field's default, so the defaults must be a valid call that reads and pays for one page."""
    for name in PATHS:
        given = {p["name"]: p["default"] for p in TOOLS[name]["parameters"] if "default" in p}
        needs = "product_id" if name == "google_shopping_product" else "query"
        fake = serpbit(answer(text="ok"))
        run(name, **{needs: "x", **given})
        sent = fake.calls[0][2]["params"]
        assert sent.get("pages", 1) == 1 and "content" not in sent and "content_chars" not in sent, name


def test_parameters_go_out_under_the_apis_names():
    assert api.params({
        "query": "espresso", "country": "DE", "language": "de", "location": "Berlin,Germany", "time_range": "week",
        "pages": 2.0, "read_pages": "3", "page_text_length": 2000, "device": "mobile", "output": "json", "sort": "any",
    }) == {"q": "espresso", "gl": "de", "hl": "de", "location": "Berlin,Germany", "tbs": "qdr:w", "pages": 2,
           "content": 3, "content_chars": 2000, "device": "mobile"}


def test_a_query_goes_out_as_typed():
    assert api.params({"query": "best espresso "}) == {"q": "best espresso "}
    assert api.params({"query": "any", "size": "any", "time_range": "any"}) == {"q": "any"}


def test_a_later_page_is_asked_alone():
    assert api.params({"query": "x", "start": 10, "pages": 1}) == {"q": "x", "start": 10}
    assert api.params({"query": "x", "start": 0, "pages": 2}) == {"q": "x", "pages": 2}


def test_results_only_reads_the_desktop_page():
    assert api.params({"query": "x", "light": True, "device": "mobile", "pages": 2}) == {
        "q": "x", "light": 1, "device": "desktop", "pages": 2}
    assert api.params({"query": "x", "light": True, "start": 10}) == {"q": "x", "light": 1, "device": "desktop", "start": 10}
    assert api.params({"query": "x", "light": False, "device": "mobile"}) == {"q": "x", "device": "mobile"}


def test_the_readme_and_the_tools_name_the_same_prices():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    prices = {"google_search": 3, "google_news": 2, "google_ai_mode": 2, "google_shopping": 5, "google_shopping_product": 2,
              "google_maps": 2, "google_images": 4, "google_videos": 2, "google_autocomplete": 1}
    for name, credits in prices.items():
        t = TOOLS[name]
        row = re.search(rf"^\| {re.escape(t['identity']['label']['en_US'])} \|.*\| ([^|]+) \|$", readme, re.M)
        assert row and row[1].startswith(str(credits)), name
        human = t["description"]["human"]
        assert re.search(rf"\b{credits} credits?\b", human["en_US"]) and f"{credits} 积分" in human["zh_Hans"], name
        for p in t["parameters"]:
            if p["name"] == "pages":
                assert f"costs {credits} credits" in p["human_description"]["en_US"], name
                assert f"消耗 {credits} 积分" in p["human_description"]["zh_Hans"], name


def test_a_number_that_is_not_one():
    with pytest.raises(api.SerpbitError, match="pages must be a whole number"):
        api.params({"query": "x", "pages": "many"})


@pytest.mark.parametrize("p", [{}, {"query": ""}, {"query": "  "}, {"query": None}])
def test_an_empty_query_is_not_sent(serpbit, p):
    fake = serpbit(answer(text="ok"))
    with pytest.raises(api.SerpbitError, match="query is empty"):
        run("google_search", **p)
    assert fake.calls == []


def test_no_results_is_an_answer(serpbit):
    body = {"error": "no_results", "message": "Google showed no results.", "request_id": "r"}
    serpbit(answer(422, body))
    assert by_type(run("google_search", query="x"), "text")[0].text == "No results. Google showed no results."
    messages = run("google_search", query="x", output="json")
    assert by_type(messages, "json")[0].json_object == {**body, "organic": []}
    assert by_type(messages, "variable")[0].variable_value == []


def test_a_refusal_is_the_apis_words(serpbit):
    fake = serpbit(answer(400, {"error": "bad_request", "message": f"location is wrong {KEY} sb_live_other9", "request_id": "r9"}))
    with pytest.raises(api.SerpbitError) as e:
        run("google_maps", query="coffee", location="Nowhere")
    assert str(e.value) == "location is wrong [key] [key] (request ID r9)" and len(fake.calls) == 1


@pytest.mark.parametrize(("status", "words"), [(401, "did not accept the API key"), (402, "out of credits"), (500, "answered 500")])
def test_other_refusals(serpbit, status, words):
    serpbit(answer(status, text="<html>"))
    with pytest.raises(api.SerpbitError, match=words):
        run("google_search", query="x")


def test_a_busy_api_is_asked_again_under_one_idempotency_key(serpbit):
    fake = serpbit(answer(429, headers={"Retry-After": "3"}), answer(503), answer(text="ok"))
    assert by_type(run("google_search", query="x"), "text")[0].text == "ok"
    assert fake.slept == [3.0, 1] and len({c[2]["headers"]["Idempotency-Key"] for c in fake.calls}) == 1


def test_each_call_has_its_own_idempotency_key(serpbit):
    fake = serpbit(answer(text="ok"))
    run("google_search", query="x")
    run("google_search", query="y")
    assert len({c[2]["headers"]["Idempotency-Key"] for c in fake.calls}) == 2


def test_a_long_wait_is_given_to_the_user(serpbit):
    fake = serpbit(answer(429, {"message": "Wait."}, headers={"Retry-After": "600"}))
    with pytest.raises(api.SerpbitError, match="Wait."):
        run("google_search", query="x")
    assert len(fake.calls) == 1 and fake.slept == []


def test_a_call_over_the_plans_limit_waits_for_its_turn(serpbit):
    fake = serpbit(*[answer(429, headers={"Retry-After": "2"})] * 12, answer(text="ok"))
    assert by_type(run("google_search", query="x"), "text")[0].text == "ok"
    assert fake.slept == [2.0] * 12
    fake.slept.clear()
    fake = serpbit(answer(429, {"message": "Too fast."}, headers={"Retry-After": "0"}))
    with pytest.raises(api.SerpbitError, match="Too fast"):
        run("google_search", query="x")
    assert fake.slept == [1.0] * 60


def test_a_call_that_ran_out_of_time_is_not_asked_again(serpbit, monkeypatch):
    clock = iter([0, 100, 200, 300])
    fake = serpbit(requests.ReadTimeout())
    monkeypatch.setattr(api.time, "monotonic", lambda: next(clock))
    with pytest.raises(api.SerpbitError, match="did not answer"):
        run("google_ai_mode", query="x")
    assert len(fake.calls) == 1


def test_a_failed_call_with_a_long_wait_is_given_to_the_user(serpbit):
    fake = serpbit(answer(503, {"message": "Later."}, headers={"Retry-After": "30"}))
    with pytest.raises(api.SerpbitError, match="Later."):
        run("google_search", query="x")
    assert len(fake.calls) == 1 and fake.slept == []


def test_tries_end(serpbit):
    fake = serpbit(answer(503, {"message": "Google gave nothing in time."}))
    with pytest.raises(api.SerpbitError, match="Google gave nothing in time"):
        run("google_search", query="x")
    assert len(fake.calls) == 3
    fake = serpbit(requests.ConnectionError(f"https://x/?key={KEY}"))
    with pytest.raises(api.SerpbitError, match="did not answer") as e:
        run("google_search", query="x")
    assert KEY not in str(e.value) and len(fake.calls) == 3


def test_links_are_asked_until_all_are_there(serpbit):
    link = {"path": "organic[3].url", "link": "https://www.google.com/goto?url=C", "url": None}
    fake = serpbit(answer(202, {"status": "pending", "retry_after": 12, "links": [link]}),
                   answer(body={"status": "complete", "links": [{**link, "url": "https://a.example/"}]}))
    assert by_type(run("google_resolve_links", request_id=" r1 "), "text")[0].text == "- organic[3].url: https://a.example/"
    assert fake.calls[0][0] == "POST" and fake.calls[0][2]["json"] == {"request_id": "r1", "wait": True} and fake.slept == [12.0]


def test_links_still_held_back(serpbit, monkeypatch):
    monkeypatch.setattr(api, "RESOLVE_SECONDS", 0)
    serpbit(answer(202, {"status": "pending", "retry_after": 12, "links": [{"path": "p", "url": None}]}))
    text = by_type(run("google_resolve_links", request_id="r1"), "text")[0].text
    assert "- p: no address yet" in text and "Call again in a minute" in text


def test_the_key_check(serpbit):
    fake = serpbit(answer(body={"days": []}))
    SerpbitProvider().validate_credentials({"api_key": KEY})
    assert fake.calls[0][:2] == ("GET", "https://api.serpbit.com/v1/browser/usage")
    serpbit(answer(401, {"error": "unauthorized"}))
    with pytest.raises(ToolProviderCredentialValidationError, match="did not accept"):
        SerpbitProvider().validate_credentials({"api_key": KEY})
    with pytest.raises(ToolProviderCredentialValidationError, match="Add a Serpbit API key"):
        SerpbitProvider().validate_credentials({"api_key": " "})


def test_versions_agree():
    manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text(encoding="utf-8"))
    assert manifest["version"] == api.VERSION
    assert manifest["network"]["domains"] == [api.API_URL.removeprefix("https://")]


def test_texts_have_no_dashes_and_every_label_two_languages():
    for path in [ROOT / "README.md", ROOT / "PRIVACY.md", ROOT / "manifest.yaml", *(ROOT / "tools").glob("*.yaml"), ROOT / "provider/serpbit.yaml"]:
        assert not re.search("[\u2013\u2014]", path.read_text(encoding="utf-8")), path.name

    def walk(node):
        if isinstance(node, dict):
            if "en_US" in node:
                assert node.get("zh_Hans"), node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for t in TOOLS.values():
        walk(t)
