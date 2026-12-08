import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.scanner.findings import finding

LIMIT = 16
MAX_METADATA = 4 * 1024 * 1024
REGISTRIES = {"npm": "https://registry.npmjs.org/", "PyPI": "https://pypi.org/pypi/"}
PACKAGE_NAME = re.compile(r"(?:@[A-Za-z0-9_.-]+/)?[A-Za-z0-9_.-]+")
STALE_AFTER = timedelta(days=3 * 365)


def metadata(package):
    name = package["name"]
    ecosystem = package["ecosystem"]
    if not PACKAGE_NAME.fullmatch(name) or name in {".", ".."}:
        return None
    endpoint = REGISTRIES[ecosystem] + quote(name, safe="")
    if ecosystem == "PyPI":
        endpoint += "/json"
    request = Request(endpoint, headers={"User-Agent": "SCA-Sentinel", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=4) as response:
            raw = response.read(MAX_METADATA + 1)
        if len(raw) > MAX_METADATA:
            return None
        registry = json.loads(raw)
        if ecosystem == "npm":
            version = registry.get("dist-tags", {}).get("latest")
            current = registry.get("versions", {}).get(version, {})
            published = registry.get("time", {}).get(version)
            deprecated = bool(current.get("deprecated"))
        else:
            published = max((file["upload_time_iso_8601"] for file in registry.get("urls", [])
                             if file.get("upload_time_iso_8601")), default=None)
            deprecated = False
        reviewed = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else None
        return reviewed, deprecated
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def scan(packages):
    direct = {(package["ecosystem"], package["name"]): package for package in packages if package["direct"]}
    selected = [direct[key] for key in sorted(direct)[:LIMIT]]
    results = []
    checked = 0
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for package, outcome in zip(selected, pool.map(metadata, selected), strict=True):
            if outcome is None:
                continue
            checked += 1
            published, deprecated = outcome
            if deprecated:
                title = "Current registry release is deprecated"
            elif published and published.tzinfo and now - published > STALE_AFTER:
                title = "Latest registry release is over three years old"
            else:
                continue
            results.append(finding(
                "Supply chain", title, "low", package["path"],
                "Check upstream support and release activity before deciding whether to replace the package.",
                impact="A low-maintenance dependency may take longer to receive security updates.",
                dependency=package["id"], confidence=.55,
            ))
    return results, checked, len(selected), len(direct)

