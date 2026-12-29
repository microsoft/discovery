#!/usr/bin/env python3
"""WebRouter tool for the Discovery catalog: keyless web search, page
extraction and read-only calls to open science data APIs.

Search, extraction and data API calls use keyless services. The router
disables search/extract environment discovery and uses a separate empty
credential source for data APIs.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import ipaddress
import json
import logging
import re
import socket
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

TOOL_NAME = "webrouter"
DATA_API_CATEGORIES = frozenset({"science", "health"})
MAX_RESULTS_LIMIT = 20
MAX_URLS = 10
RECENCY_VALUES = ("day", "week", "month", "year")
SNIPPET_CHARS = 600
MIN_PAGE_TEXT_CHARS = 200
RECORD_SUMMARIES_LIMIT = 45
QUERY_PATTERN = re.compile(r"[A-Za-z0-9 .,:+_/-]+")
DOMAIN_PATTERN = re.compile(r"[A-Za-z0-9.,-]+")
ENDPOINT_PATTERN = re.compile(r"[a-z0-9-]+(?:[.][A-Za-z0-9_-]+)+")

_logger = logging.getLogger(TOOL_NAME)


class ToolInputError(ValueError):
    """Invalid input reported in the tool log."""


class NoDataApiCredentials:
    def get(self, vendor: str, name: str, env: Sequence[str]) -> None:
        return None


def make_router() -> Any:
    """Return a router that ignores provider keys in the environment."""
    from web_router import WebRouter

    return WebRouter(use_environment=False, data_api_credentials=NoDataApiCredentials())


# ── helpers ──────────────────────────────────────────────────────────────────


def setup_logger(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    _logger.setLevel(logging.INFO)
    if not _logger.handlers:
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        stream = logging.StreamHandler()
        stream.setFormatter(fmt)
        _logger.addHandler(stream)
        log_file = logging.FileHandler(output_dir / "run.log", encoding="utf-8")
        log_file.setFormatter(fmt)
        _logger.addHandler(log_file)


def write_json(output_dir: Path, name: str, data: Any) -> str:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / name).write_text(
        json.dumps(data, indent=2, default=str, ensure_ascii=False), encoding="utf-8"
    )
    return name


def write_final_results(
    output_dir: Path, action: str, summary: dict[str, Any], artifacts: list[str]
) -> None:
    write_json(
        output_dir,
        "final_results.json",
        {
            "tool": TOOL_NAME,
            "action": action,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": summary,
            "artifacts": artifacts,
        },
    )


def snippet(text: str | None, limit: int = SNIPPET_CHARS) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def bounded_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def split_list(value: Any) -> list[str]:
    if not value or value is True:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [part.strip() for part in re.split(r"[,\s]+", str(value)) if part.strip()]


def read_input_lines(input_dir: Path, names: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    for name in names:
        path = input_dir / name
        if path.is_file():
            lines += [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()]
    return [ln for ln in lines if ln and not ln.startswith("#")]


def safe_filename(url: str, index: int) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "-", url.split("://", 1)[-1]).strip("-")[:60]
    return f"page-{index:02d}-{stem or 'document'}.md"


def decode_b64(value: Any, field: str) -> str:
    """Decode a base64 (standard or URL-safe) text value."""
    if not value or value is True:
        return ""
    text = str(value).strip()
    if len(text) > 8192 or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", text):
        raise ToolInputError(f"{field} must contain at most 8192 base64 characters")
    text += "=" * (-len(text) % 4)
    try:
        return base64.b64decode(text.replace("-", "+").replace("_", "/"), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ToolInputError(f"{field} must be base64-encoded UTF-8 text") from exc


def is_public_url(url: str, resolve: Callable[[str], list[str]] | None = None) -> bool:
    """True when the URL is http(s) and every address its host resolves to is public."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        return False
    resolve = resolve or _resolve_host
    try:
        addresses = resolve(parts.hostname)
    except OSError:
        return False
    return bool(addresses) and all(ipaddress.ip_address(a).is_global for a in addresses)


def _resolve_host(host: str) -> list[str]:
    try:
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        pass
    return sorted({info[4][0].split("%", 1)[0] for info in socket.getaddrinfo(host, None)})


def keyless_science_vendors(router: Any) -> set[str]:
    """Vendors in the science and health categories that need no key."""
    return {
        v.vendor
        for v in router.data_apis(configured=True)
        if v.category in DATA_API_CATEGORIES
    }


# ── actions ──────────────────────────────────────────────────────────────────


def validated_query(params: dict, action: str, limit: int) -> str:
    query = str(params.get("query") or "").strip()
    if not query or query == "True":
        raise ToolInputError(f"{action} needs a query")
    if len(query) > limit or not QUERY_PATTERN.fullmatch(query):
        raise ToolInputError(f"query must use letters, digits, spaces or . , : + _ / - (max {limit})")
    return query


def action_search_web(router: Any, input_dir: Path, output_dir: Path, params: dict) -> bool:
    query = validated_query(params, "search_web", 300)
    kwargs: dict[str, Any] = {
        "max_results": bounded_int(params.get("max_results"), 8, 1, MAX_RESULTS_LIMIT)
    }
    domains = params.get("include_domains")
    if domains:
        if not isinstance(domains, str) or len(domains) > 500 or not DOMAIN_PATTERN.fullmatch(domains):
            raise ToolInputError("include_domains must be comma-separated domain names")
        kwargs["include_domains"] = split_list(domains)
    recency = str(params.get("recency") or "").strip().lower()
    if recency in RECENCY_VALUES:
        kwargs["recency"] = recency

    _logger.info("search_web")
    response = router.search(query, **kwargs)
    rows = [
        {
            "rank": rank,
            "title": r.title,
            "url": r.url,
            "published_date": str(r.published_date) if r.published_date else None,
            "snippet": snippet(r.description or r.content),
        }
        for rank, r in enumerate(response.results, start=1)
    ]
    artifact = write_json(
        output_dir,
        "search_results.json",
        {"query": query, "provider": response.provider, "results": rows},
    )
    write_final_results(
        output_dir,
        "search_web",
        {"query": query, "provider": response.provider, "result_count": len(rows),
         "top_urls": [r["url"] for r in rows[:5]]},
        [artifact],
    )
    return True


def action_extract_pages(router: Any, input_dir: Path, output_dir: Path, params: dict) -> bool:
    urls = split_list(decode_b64(params.get("urls_b64"), "urls_b64"))
    urls += read_input_lines(input_dir, ("urls.txt",))
    urls = [u for u in dict.fromkeys(urls) if u.startswith(("http://", "https://"))]
    blocked = [u for u in urls if not is_public_url(u)]
    if blocked:
        _logger.info("extract_pages: skipping %d non-public URL(s)", len(blocked))
        urls = [u for u in urls if u not in blocked]
    if not urls:
        raise ToolInputError("extract_pages needs at least one public http(s) URL")
    if len(urls) > MAX_URLS:
        _logger.info("extract_pages: keeping the first %d of %d URLs", MAX_URLS, len(urls))
        urls = urls[:MAX_URLS]

    _logger.info("extract_pages: %d URL(s)", len(urls))
    response = router.extract(urls, format="markdown")
    _logger.info("extract_pages: provider %s", response.provider)
    pages, artifacts = [], []
    for index, doc in enumerate(response.documents, start=1):
        name = safe_filename(doc.url, index)
        content = doc.content or ""
        (output_dir / name).write_text(content, encoding="utf-8")
        artifacts.append(name)
        warnings = list(doc.warnings)
        # Ignore link destinations and Markdown punctuation when estimating text.
        visible = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", content)
        short = sum(char.isalnum() for char in visible) < MIN_PAGE_TEXT_CHARS
        status = "limited_text" if short else "extracted"
        if short:
            warnings.append("Little or no article text was retrieved. Check the page or use an abstract.")
        pages.append({"url": doc.url, "title": doc.title, "file": name, "status": status,
                      "status_code": doc.status_code, "warnings": warnings,
                      "characters": len(content), "preview": snippet(content)})
    failures = [{"url": f.url, "status": "failed", "error": str(f.error), "warnings": []}
                for f in response.failures]
    failures += [{"url": u, "status": "blocked", "error": "not a public address", "warnings": []}
                 for u in blocked]
    artifacts.insert(0, write_json(output_dir, "extracted_pages.json",
                                   {"provider": response.provider, "pages": pages, "failures": failures}))
    limited = sum(page["status"] == "limited_text" for page in pages)
    write_final_results(
        output_dir,
        "extract_pages",
        {"provider": response.provider, "requested": len(urls) + len(blocked),
         "extracted": len(pages) - limited, "limited_text": limited, "failed": len(failures)},
        artifacts,
    )
    return bool(pages)


def action_find_data_endpoints(router: Any, input_dir: Path, output_dir: Path, params: dict) -> bool:
    query = validated_query(params, "find_data_endpoints", 300)
    allowed = keyless_science_vendors(router)
    limit = bounded_int(params.get("limit"), 10, 1, 25)
    matches = router.find_data_api_endpoints(query, kind="read", limit=limit * 4)
    rows = []
    for endpoint in matches:
        if endpoint.vendor not in allowed or not is_read_endpoint(endpoint):
            continue
        rows.append({
            "endpoint": endpoint.id,
            "name": endpoint.name,
            "summary": endpoint.summary,
            "params": {
                name: {"required": p.required, "type": p.type,
                       "description": p.description, "example": p.example}
                for name, p in endpoint.params.items()
            },
            "docs_url": endpoint.docs_url,
        })
        if len(rows) >= limit:
            break
    artifact = write_json(output_dir, "data_endpoints.json", {"query": query, "endpoints": rows})
    write_final_results(
        output_dir,
        "find_data_endpoints",
        {"query": query, "endpoint_count": len(rows),
         "endpoints": [r["endpoint"] for r in rows]},
        [artifact],
    )
    return True


def is_read_endpoint(endpoint: Any) -> bool:
    return getattr(endpoint, "kind", None) == "read" and not getattr(endpoint, "writes", False)


def as_object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def record_fields(record: Any) -> dict[str, str | None]:
    if not isinstance(record, dict):
        return {"id": None, "title": None, "status": None}
    protocol = as_object(record.get("protocolSection"))
    identification = as_object(protocol.get("identificationModule"))
    trial_status = as_object(protocol.get("statusModule"))
    identifier = next((record[key] for key in ("id", "DOI", "paperId", "uid", "primaryAccession")
                       if record.get(key)), identification.get("nctId"))
    title = record.get("title") or record.get("display_name") or identification.get("briefTitle")
    if isinstance(title, list):
        title = next(iter(title), None)
    status = trial_status.get("overallStatus") or record.get("status")
    return {"id": snippet(str(identifier), 90) if identifier else None,
            "title": snippet(str(title), 130) if title else None,
            "status": snippet(str(status), 40) if status else None}


def summarize_records(body: Any) -> dict[str, Any]:
    rows, total = None, None
    if isinstance(body, list):
        rows = body
    elif isinstance(body, dict):
        # ClinicalTrials.gov, Europe PMC, Crossref, OpenAlex, Semantic Scholar,
        # and PubMed eSearch all use different response envelopes.
        message = body.get("message")
        if isinstance(message, dict) and isinstance(message.get("items"), list):
            body = message
        for name in ("studies", "results", "data", "items", "records"):
            if isinstance(body.get(name), list):
                rows = body[name]
                break
        for name, key in (("resultList", "result"), ("esearchresult", "idlist")):
            section = body.get(name)
            if isinstance(section, dict) and isinstance(section.get(key), list):
                rows = [{"id": value} if name == "esearchresult" else value for value in section[key]]
        meta = as_object(body.get("meta"))
        esearch = as_object(body.get("esearchresult"))
        for value in (body.get("totalCount"), body.get("hitCount"), body.get("total"),
                      body.get("total-results"), meta.get("count"), esearch.get("count")):
            if isinstance(value, str) and len(value) <= 20 and re.fullmatch(r"[0-9]+", value):
                value = int(value)
            if type(value) is int and value >= 0:
                total = value
                break
        if rows is None and any(record_fields(body).values()):
            rows = [body]

    summaries = []
    preview_bytes = 0
    for record in (rows or [])[:RECORD_SUMMARIES_LIMIT]:
        summary = record_fields(record)
        preview_bytes += len(json.dumps(summary, ensure_ascii=False, indent=8).encode("utf-8"))
        if preview_bytes > 20_000:
            break
        summaries.append(summary)
    return {"records_returned": len(rows) if rows is not None else None,
            "total_matched": total, "records_summarized": len(summaries),
            "record_summaries": summaries}


def action_call_data_api(router: Any, input_dir: Path, output_dir: Path, params: dict) -> bool:
    endpoint_id = str(params.get("endpoint") or "").strip()
    if not endpoint_id or endpoint_id == "True":
        raise ToolInputError("call_data_api needs an endpoint id, e.g. europepmc.search")
    if len(endpoint_id) > 128 or not ENDPOINT_PATTERN.fullmatch(endpoint_id):
        raise ToolInputError("endpoint must be an id from find_data_endpoints")
    try:
        endpoint = router.data_api_endpoint(endpoint_id)
    except Exception as exc:
        raise ToolInputError(f"unknown endpoint {endpoint_id}: {exc}") from exc
    if endpoint.vendor not in keyless_science_vendors(router):
        raise ToolInputError(f"{endpoint_id} is not a keyless science or health data API")
    if not is_read_endpoint(endpoint):
        raise ToolInputError(f"{endpoint_id} is not a read-only endpoint")
    raw = decode_b64(params.get("params_b64"), "params_b64") or "{}"
    try:
        call_params = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolInputError(
            f"params_b64 JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}. "
            "Check the endpoint's parameter names, fix the JSON object and encode it again."
        ) from None
    if not isinstance(call_params, dict):
        raise ToolInputError("params_b64 must decode to a JSON object")

    if endpoint_id == "clinicaltrials-gov.studies.search":
        call_params.setdefault("countTotal", True)
    _logger.info("call_data_api: %s", endpoint_id)
    response = router.call_data_api(endpoint_id, call_params)
    ok = 200 <= int(response.status_code or 0) < 300
    body = response.data if response.data is not None else response.text
    artifact = write_json(output_dir, "data_api_response.json", {
        "endpoint": endpoint_id,
        "params": call_params,
        "status_code": response.status_code,
        "url": response.url,
        "data": body,
    })
    summary: dict[str, Any] = {
        "endpoint": endpoint_id, "status_code": response.status_code,
    }
    if ok:
        summary.update(summarize_records(body))
    else:
        summary["error"] = f"the API answered with HTTP {response.status_code}"
        _logger.error("%s", summary["error"])
    write_final_results(output_dir, "call_data_api", summary, [artifact])
    return ok


ACTIONS: dict[str, Callable[[Any, Path, Path, dict], bool]] = {
    "search_web": action_search_web,
    "extract_pages": action_extract_pages,
    "find_data_endpoints": action_find_data_endpoints,
    "call_data_api": action_call_data_api,
}


# ── CLI ──────────────────────────────────────────────────────────────────────


def parse_extra(tokens: list[str]) -> dict[str, Any]:
    """Collect ``--key value`` pairs; a value may span several words."""
    params: dict[str, Any] = {}
    key: str | None = None
    for token in tokens:
        if token.startswith("--") and len(token) > 2:
            key = token[2:].replace("-", "_")
            params[key] = True
        elif key is not None:
            params[key] = token if params[key] is True else f"{params[key]} {token}"
    return params


def main(argv: list[str] | None = None, router_factory: Callable[[], Any] = make_router) -> int:
    parser = argparse.ArgumentParser(description="WebRouter tool")
    parser.add_argument("--action", required=True, choices=sorted(ACTIONS))
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args, extra = parser.parse_known_args(argv)

    params = parse_extra(extra)
    output_dir = Path(args.output)
    setup_logger(output_dir)
    final = output_dir / "final_results.json"
    final.unlink(missing_ok=True)
    try:
        ok = ACTIONS[args.action](router_factory(), Path(args.input), output_dir, params)
    except Exception as exc:  # report the failure in the run output, then exit non-zero
        _logger.error("%s failed: %s: %s", args.action, type(exc).__name__, exc)
        write_final_results(output_dir, args.action,
                            {"error": f"{type(exc).__name__}: {exc}"}, ["run.log"])
        return 1
    if not final.exists():
        write_final_results(output_dir, args.action, {"error": "the action failed"}, ["run.log"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
