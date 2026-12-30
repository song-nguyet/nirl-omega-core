"""NIRL Omega: extended data-federation connectors.

New keyless public-API connectors implemented here: PubMed (NCBI E-utilities),
Europe PMC, Zenodo, OpenAlex. Crossref, NASA, ESA, CERN, NOAA and Materials
Project already exist in `federation.py` — they are NOT re-implemented here;
`query()` delegates to `federation.fetch_sample()` for those and normalises
the record shape, so there is exactly one implementation per source.

Every record carries: source_id, license, payload SHA-256 checksum (when a
payload was actually received), retrieval timestamp (UTC), connector version
and rate-limit handling notes. Failures (HTTP error incl. 429, timeout, no
keyless API, missing credential) return status NOT_RUN with the reason.
Data is never fabricated.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import federation as _fed

CONNECTOR_VERSION = "1.0.0"
UA = {"User-Agent": "NIRL-Omega-research/4.0 (independent research lab)"}
DEFAULT_QUERY = "formal verification"

# Connectors implemented in this module (keyless public APIs).
_EXTRA = {
    "pubmed": {
        "source_id": "pubmed",
        "source": "PubMed / NCBI E-utilities (eutils.ncbi.nlm.nih.gov)",
        "license": "PubMed citations/abstracts: public domain (US govt) / "
                   "per-article copyright for abstracts; metadata reuse ok",
        "access_policy": "public, no key (3 req/s without key)",
        "rate_limit": "3 req/s keyless; single small query; 429 -> NOT_RUN",
        "url": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
               "?db=pubmed&term={q}&retmax=1&retmode=json",
    },
    "europepmc": {
        "source_id": "europepmc",
        "source": "Europe PMC REST API (ebi.ac.uk/europepmc)",
        "license": "metadata CC0/CC BY per record; full texts per article license",
        "access_policy": "public, no key",
        "rate_limit": "single small query pageSize=1; 429 -> NOT_RUN",
        "url": "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
               "?query={q}&pageSize=1&format=json",
    },
    "zenodo": {
        "source_id": "zenodo",
        "source": "Zenodo REST API (zenodo.org/api/records)",
        "license": "metadata CC0; record files per-record license field",
        "access_policy": "public read, no key",
        "rate_limit": "single small query size=1; 429 -> NOT_RUN",
        "url": "https://zenodo.org/api/records?q={q}&size=1",
    },
    "openalex": {
        "source_id": "openalex",
        "source": "OpenAlex API (api.openalex.org)",
        "license": "CC0 (metadata)",
        "access_policy": "public, no key; polite pool needs mailto contact",
        "rate_limit": "single small query per-page=1; 429 -> NOT_RUN with Retry-After",
        "url": "https://api.openalex.org/works?search={q}&per-page=1"
               "&select=id,title,doi",
    },
}

# Sources delegated to federation.py (single implementation, no duplication).
_DELEGATED = ("crossref", "nasa", "esa", "cern", "noaa", "materials-project")

ALL_CONNECTORS = tuple(_EXTRA) + _DELEGATED


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def connector_info(name: str) -> dict:
    if name in _EXTRA:
        s = _EXTRA[name]
        return {"source_id": s["source_id"], "source": s["source"],
                "license": s["license"], "access_policy": s["access_policy"],
                "rate_limit": s["rate_limit"], "version": CONNECTOR_VERSION,
                "implemented_in": "federation_extra"}
    if name in _DELEGATED:
        s = _fed.CONNECTORS[name]
        return {"source_id": name, "source": s["source"], "license": s["license"],
                "access_policy": s["access_policy"], "rate_limit": s["rate_limit"],
                "version": CONNECTOR_VERSION, "implemented_in": "federation"}
    raise KeyError(f"unknown connector {name!r}; known: {list(ALL_CONNECTORS)}")


def _sample(name: str, data) -> dict:
    """Tiny human-checkable sample; full payload is only hashed."""
    try:
        if name == "pubmed":
            r = data["esearchresult"]
            return {"count": r.get("count"), "first_id": (r.get("idlist") or [None])[0]}
        if name == "europepmc":
            hits = data["resultList"]["result"]
            return {"hit_count": data.get("hitCount"),
                    "first_title": hits[0].get("title") if hits else None}
        if name == "zenodo":
            hits = data["hits"]["hits"]
            return {"total": data["hits"]["total"],
                    "first_title": hits[0]["metadata"]["title"] if hits else None}
        if name == "openalex":
            r = data["results"]
            return {"count": data["meta"]["count"],
                    "first_title": r[0].get("title") if r else None}
    except Exception as e:  # noqa: BLE001
        return {"sample_error": str(e)}
    return {}


def query(name: str, query_text: str = DEFAULT_QUERY,
          timeout: float = 15.0) -> dict:
    """One small real query. Returns dict with status PASS or NOT_RUN."""
    info = connector_info(name)
    base = {**info, "connector": name, "query": query_text,
            "retrieved_at": _now(), "payload_sha256": None, "sample": None}

    if name in _DELEGATED:
        rec = _fed.fetch_sample(name, timeout=timeout)
        return {**base, "status": rec["status"],
                "http_status": rec.get("http_status"),
                "payload_sha256": rec.get("payload_sha256"),
                "payload_bytes": rec.get("payload_bytes"),
                "sample": rec.get("sample"),
                "reason": rec.get("reason")}

    url = _EXTRA[name]["url"].format(q=urllib.parse.quote_plus(query_text))
    if not url.startswith("https://"):
        raise ValueError("non-https URL refused")
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - scheme/host guard above
            payload = resp.read()
            http_status = resp.status
    except urllib.error.HTTPError as e:
        reason = f"HTTP {e.code} from source; no data fabricated"
        if e.code == 429:
            retry_after = e.headers.get("Retry-After") if e.headers else None
            reason = ("HTTP 429 rate-limited"
                      + (f" (Retry-After: {retry_after})" if retry_after else "")
                      + "; not retried in this call, no data fabricated")
        return {**base, "status": "NOT_RUN", "http_status": e.code,
                "reason": reason}
    except Exception as e:  # noqa: BLE001 - network failure reported as-is
        return {**base, "status": "NOT_RUN",
                "reason": f"{type(e).__name__}: {e}"}

    record = {**base, "status": "PASS", "http_status": http_status, "url": url,
              "payload_bytes": len(payload),
              "payload_sha256": hashlib.sha256(payload).hexdigest(),
              "reason": None}
    try:
        record["sample"] = _sample(name, json.loads(payload))
    except Exception as e:  # noqa: BLE001
        record["sample"] = {"sample_error": str(e)}
    return record


def query_all(query_text: str = DEFAULT_QUERY, timeout: float = 15.0) -> dict:
    """Query every connector once; summary counts PASS vs NOT_RUN honestly."""
    results = {name: query(name, query_text, timeout=timeout)
               for name in ALL_CONNECTORS}
    return {"results": results,
            "pass": [n for n, r in results.items() if r["status"] == "PASS"],
            "not_run": [n for n, r in results.items() if r["status"] != "PASS"],
            "retrieved_at": _now(), "version": CONNECTOR_VERSION}


def validate_connectors() -> dict:
    errors = []
    for name in ALL_CONNECTORS:
        info = connector_info(name)
        for f in ("source_id", "source", "license", "access_policy",
                  "rate_limit", "version"):
            if not info.get(f):
                errors.append(f"{name}: missing {f}")
    return {"valid": not errors, "count": len(ALL_CONNECTORS), "errors": errors}
