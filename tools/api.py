"""Calls to Serpbit's API and the answers as Dify messages, shared by the tools."""

import re
import time
import uuid
from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

VERSION = "0.2.1"
API_URL = "https://api.serpbit.com"
KEYS_URL = "https://app.serpbit.com/keys?ref=dify"

# AI Mode, the slowest call, takes up to a minute.
TIMEOUT = (10, 100)
TRIES = 3
FAILED = (502, 503, 504)
LONGEST_PAUSE = 10

# A plan takes so many calls a minute and so many at once. A call over the limit waits this long for its turn.
TURN_SECONDS = 60

# Links Google holds back open up within 150 seconds of the results page.
RESOLVE_SECONDS = 170

# The tools' parameters whose name in the API is another one. The rest go out under their own names.
API_NAMES = {
    "query": "q",
    "country": "gl",
    "language": "hl",
    "time_range": "tbs",
    "read_pages": "content",
    "page_text_length": "content_chars",
}
TIME_RANGES = {"hour": "qdr:h", "day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}
CHOICES = ("time_range", "sort", "size", "type", "license", "duration")
WHOLE_NUMBERS = ("pages", "start", "read_pages", "page_text_length", "more_stores")

_KEY = re.compile(r"sb_live_[A-Za-z0-9]+")


class SerpbitError(Exception):
    """A call Serpbit refused or that got no answer. Its text is what Dify shows."""


def params(tool_parameters: dict[str, Any]) -> dict[str, Any]:
    """The API's parameters for a tool's. An empty value, and 'any' in a choice, is left out: the API's default applies."""
    out: dict[str, Any] = {}
    for name, value in tool_parameters.items():
        if name == "output" or value is None:
            continue
        if isinstance(value, str):
            if not value.strip() or (name in CHOICES and value == "any"):
                continue
            # A query keeps its spaces: Autocomplete answers "best espresso " with what follows it.
            if name != "query":
                value = value.strip()
        if name in WHOLE_NUMBERS:
            try:
                value = int(float(value))
            except (TypeError, ValueError):
                raise SerpbitError(f"{name} must be a whole number.") from None
        elif isinstance(value, bool):
            value = 1 if value else 0
        elif name == "time_range":
            value = TIME_RANGES.get(value, value)
        elif name in ("country", "device"):
            value = value.lower()
        out[API_NAMES.get(name, name)] = value
    if out.get("content") == 0:
        out.pop("content")
    if "content" not in out:
        out.pop("content_chars", None)
    # The results alone come from the desktop page only.
    if out.get("light"):
        out["device"] = "desktop"
    else:
        out.pop("light", None)
    # A later page alone and pages 1 to N don't combine: the later page is the one asked for.
    if out.get("start"):
        out.pop("pages", None)
    else:
        out.pop("start", None)
    return out


def google(tool: Tool, path: str, tool_parameters: dict[str, Any], results: str, needs: str = "query") -> Generator[ToolInvokeMessage, None, None]:
    """One of the API's Google endpoints. Markdown goes out as text. JSON goes out as json, with the answer's main list
    also as the variable 'results'."""
    query = params(tool_parameters)
    if not query.get(API_NAMES.get(needs, needs)):
        raise SerpbitError(f"{needs} is empty.")
    as_json = str(tool_parameters.get("output") or "").lower() == "json"
    if not as_json:
        query["output"] = "md"
    response = call(tool.runtime.credentials, "GET", path, params=query)
    if response.status_code == 422 and json_body(response).get("error") == "no_results":
        # Google has nothing for the query. That is an answer, and it is not billed.
        body = json_body(response)
        if as_json:
            yield tool.create_json_message({**body, results: []})
            yield tool.create_variable_message("results", [])
        else:
            yield tool.create_text_message(f"No results. {body.get('message') or ''}".strip())
        return
    refuse(response, tool.runtime.credentials)
    if not as_json:
        response.encoding = "utf-8"
        yield tool.create_text_message(response.text)
        return
    answer = json_body(response)
    yield tool.create_json_message(answer)
    yield tool.create_variable_message("results", answer.get(results) or [])


def resolve(tool: Tool, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    """The addresses of the links an answer left on Google's redirect, asked until all are there or time is up."""
    request_id = str(tool_parameters.get("request_id") or "").strip()
    if not request_id:
        raise SerpbitError("request_id is empty.")
    until = time.monotonic() + RESOLVE_SECONDS
    while True:
        response = call(tool.runtime.credentials, "POST", "/v1/resolve", json={"request_id": request_id, "wait": True})
        refuse(response, tool.runtime.credentials)
        answer = json_body(response)
        pause = _pause(answer.get("retry_after") or response.headers.get("Retry-After"), 5, 60)
        if answer.get("status") == "complete" or time.monotonic() + pause >= until:
            break
        time.sleep(pause)
    links = answer.get("links") or []
    if str(tool_parameters.get("output") or "").lower() == "json":
        yield tool.create_json_message(answer)
        yield tool.create_variable_message("results", links)
        return
    lines = [f"- {link.get('path')}: {link.get('url') or 'no address yet'}" for link in links]
    if answer.get("status") != "complete":
        lines.append("\nGoogle still holds some links back. Call again in a minute with the same request_id.")
    yield tool.create_text_message("\n".join(lines) or "The answer has no links left on Google's redirect.")


def check_key(credentials: dict[str, Any]) -> None:
    """Raise unless Serpbit accepts the key. The call is free."""
    refuse(call(credentials, "GET", "/v1/browser/usage"), credentials)


def call(
    credentials: dict[str, Any], method: str, path: str, *, once: bool = False, timeout: tuple[int, int] = TIMEOUT, **kwargs: Any
) -> requests.Response:
    """One API call. One over the plan's limit waits for its turn, and a failed one is tried again unless it must go out
    once. The Idempotency-Key stays the same, so a call is never billed twice."""
    key = str(credentials.get("api_key") or "").strip()
    if not key:
        raise SerpbitError(f"Add a Serpbit API key: {KEYS_URL}")
    headers = {
        "Authorization": f"Bearer {key}",
        "User-Agent": f"serpbit-dify/{VERSION}",
        "Idempotency-Key": str(uuid.uuid4()),
    }
    started, failures, waited = time.monotonic(), 0, 0.0
    while True:
        try:
            response = requests.request(method, API_URL + path, headers=headers, timeout=timeout, allow_redirects=False, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as e:
            if once:
                raise SerpbitError(f"Serpbit did not answer ({type(e).__name__}). The browser may have done what was asked.") from None
            failures += 1
            if failures == TRIES or time.monotonic() - started >= timeout[1]:
                raise SerpbitError(f"Serpbit did not answer ({type(e).__name__}). A failed call is not billed.") from None
            time.sleep(failures)
            continue
        if response.status_code == 429:
            pause = max(1.0, _pause(response.headers.get("Retry-After"), 2, None))
            waited += pause
            if waited > TURN_SECONDS:
                return response
        elif response.status_code in FAILED and not once:
            failures += 1
            pause = _pause(response.headers.get("Retry-After"), failures, None)
            if failures == TRIES or pause > LONGEST_PAUSE:
                return response
        else:
            return response
        time.sleep(pause)


def _pause(value: Any, default: float, cap: float | None) -> float:
    try:
        pause = max(0.0, float(value))
    except (TypeError, ValueError):
        pause = default
    return pause if cap is None else min(pause, cap)


def json_body(response: requests.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def refuse(response: requests.Response, credentials: dict[str, Any]) -> None:
    """Raise a refusal in the API's own words, with its request ID and never with the key."""
    if response.status_code < 300:
        return
    body = json_body(response)
    if response.status_code == 401:
        text = f"Serpbit did not accept the API key. Check it at {KEYS_URL}"
    elif response.status_code == 402:
        text = "The Serpbit account is out of credits. Add credits at https://app.serpbit.com/billing"
    else:
        text = str(body.get("message") or f"Serpbit answered {response.status_code}")
    if body.get("request_id"):
        text += f" (request ID {body['request_id']})"
    raise SerpbitError(masked(text, credentials))


def masked(text: str, credentials: dict[str, Any]) -> str:
    """An error's text without the key."""
    key = str(credentials.get("api_key") or "").strip()
    return _KEY.sub("[key]", text.replace(key, "[key]") if key else text)[:600]
