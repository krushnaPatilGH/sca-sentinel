import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from urllib.request import Request, urlopen

from cvss import CVSS2, CVSS3, CVSS4
from cvss.exceptions import CVSSError

from app.scanner.findings import finding

BASE = "https://api.osv.dev/v1"
SEVERITIES = {"CRITICAL": "critical", "HIGH": "high", "MODERATE": "medium", "MEDIUM": "medium", "LOW": "low"}


def request_json(path, payload=None):
    request = Request(f"{BASE}/{path}", data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=8) as response:
        return json.load(response)


def fetch_advisory(identifier):
    try:
        return identifier, request_json("vulns/" + quote(identifier, safe=""))
    except (OSError, ValueError):
        return identifier, {}


def advisory_metrics(detail, affected):
    scores = []
    for value in [*(detail.get("severity") or []), *(affected.get("severity") or [])]:
        vector = value.get("score", "")
        for prefix, parser in [("CVSS:4", CVSS4), ("CVSS:3", CVSS3), ("AV:", CVSS2)]:
            if vector.startswith(prefix):
                try:
                    scores.append(float(parser(vector).scores()[0]))
                except (CVSSError, ValueError):
                    pass
                break
    score = max(scores, default=None)
    if score is not None:
        return ("critical" if score >= 9 else "high" if score >= 7 else "medium" if score >= 4 else "low"), score
    database = detail.get("database_specific") or {}
    return SEVERITIES.get(database.get("severity"), "medium"), None


def scan(packages):
    queries = {}
    for package in packages:
        if package["version"]:
            key = (package["ecosystem"], package["name"], package["version"])
            queries.setdefault(key, []).append(package)
    keys = list(queries)
    matches = {}
    for start in range(0, len(keys), 500):
        pending = [(key, {"package": {"ecosystem": key[0], "name": key[1]}, "version": key[2]})
                   for key in keys[start:start + 500]]
        for _ in range(10):
            rows = request_json("querybatch", {"queries": [query for _, query in pending]})["results"]
            following = []
            for (key, query), row in zip(pending, rows, strict=True):
                matches.setdefault(key, set()).update(vuln["id"] for vuln in row.get("vulns", []))
                if row.get("next_page_token"):
                    following.append((key, {**query, "page_token": row["next_page_token"]}))
            pending = following
            if not pending:
                break
        if pending:
            raise ValueError("OSV batch result exceeds pagination limit.")
    all_ids = sorted({identifier for ids in matches.values() for identifier in ids})
    with ThreadPoolExecutor(max_workers=12) as pool:
        details = dict(pool.map(fetch_advisory, all_ids[:100]))
    results = []
    for key, identifiers in matches.items():
        for identifier in sorted(identifiers):
            detail = details.get(identifier, {})
            if detail.get("withdrawn"):
                continue
            affected = [entry for entry in detail.get("affected", [])
                        if entry.get("package", {}).get("name") == key[1]
                        and entry.get("package", {}).get("ecosystem") == key[0]]
            ranges = [item for entry in affected for item in entry.get("ranges", []) if item.get("type") != "GIT"]
            fixed = sorted({event["fixed"] for item in ranges for event in item.get("events", []) if event.get("fixed")})
            severity, cvss = advisory_metrics(detail, affected[0] if affected else {})
            for package in queries[key]:
                results.append(finding(
                    "Advisory", f"{package['name']} · {identifier}", severity, package["path"],
                    "Review the affected range and upgrade to a supported release outside it."
                    + (" Published fixes: " + ", ".join(fixed) + "." if fixed else " Consult upstream for a fix."),
                    impact=detail.get("summary") or "The installed version matches a published OSV advisory.",
                    dependency=package["id"], exploitability=(cvss / 10 if cvss is not None else .45),
                    reachability=.65 if package["direct"] else .45, exposure=.4,
                    confidence=.95, advisory=identifier, cvss=cvss, fixed=fixed, affected=ranges,
                ))
    missing = sum(not details.get(identifier) for identifier in all_ids)
    return results, missing
