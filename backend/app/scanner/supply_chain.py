import json
import re
from urllib.parse import urlsplit

from app.scanner.findings import finding

POPULAR = {
    "npm": {"react", "express", "lodash", "axios", "typescript", "webpack", "next", "vite", "eslint", "moment"},
    "PyPI": {"requests", "django", "flask", "numpy", "pandas", "urllib3", "pytest", "fastapi", "pydantic", "pillow"},
}
INSTALL_HOOK = re.compile(r"\b(?:curl|wget|Invoke-WebRequest|iwr|certutil)\b|\b(?:eval|base64)\b", re.I)


def one_edit(first, second):
    if len(first) > len(second):
        return one_edit(second, first)
    if len(second) - len(first) > 1:
        return False
    if len(first) == len(second):
        differences = [index for index, pair in enumerate(zip(first, second)) if pair[0] != pair[1]]
        return len(differences) == 1 or (
            len(differences) == 2 and differences[1] == differences[0] + 1
            and first[differences[0]:differences[1] + 1] == second[differences[0]:differences[1] + 1][::-1]
        )
    index = next((index for index, pair in enumerate(zip(first, second)) if pair[0] != pair[1]), len(first))
    return first[index:] == second[index + 1:]


def scan(files, packages):
    for item in packages:
        name = item["name"]
        popular = POPULAR[item["ecosystem"]]
        match = next((candidate for candidate in sorted(popular)
                      if len(candidate) >= 4 and one_edit(name, candidate)), None)
        if item["direct"] and name not in popular and match:
            yield finding("Supply chain", f"Package name resembles {match}", "medium", item["path"],
                          "Verify the package name, publisher, and source before use.",
                          impact="A similarly named package could be mistaken for the intended dependency.",
                          dependency=item["id"], confidence=.45)
        if item["install_script"]:
            yield finding("Supply chain", "Dependency declares an install hook", "low", item["path"],
                          "Review the dependency's install behavior before allowing lifecycle scripts.",
                          impact="Lifecycle hooks can execute during dependency installation.",
                          dependency=item["id"], confidence=.85)
    for path, content in files.items():
        if not path.endswith(("package.json", "package-lock.json")):
            continue
        try:
            document = json.loads(content)
            scripts = document.get("scripts") or {}
            entries = document.get("packages") or {}
        except (ValueError, AttributeError, RecursionError):
            continue
        for hook in ("preinstall", "install", "postinstall", "prepare"):
            command = scripts.get(hook, "") if isinstance(scripts, dict) else ""
            if isinstance(command, str) and INSTALL_HOOK.search(command):
                yield finding("Supply chain", f"{hook} hook contains a download or evaluation indicator", "high", path,
                              "Review the lifecycle hook and remove unnecessary downloads or evaluation.",
                              impact="Installing the project may execute code obtained at build time.", confidence=.7)
        for key, entry in entries.items() if isinstance(entries, dict) else []:
            if not key or not isinstance(entry, dict):
                continue
            resolved = entry.get("resolved", "")
            if isinstance(resolved, str) and resolved.startswith(("http:", "https:")):
                parsed = urlsplit(resolved)
                if parsed.scheme != "https" or not entry.get("integrity"):
                    yield finding("Supply chain", "Dependency download lacks HTTPS or an integrity hash", "medium", path,
                                  "Use HTTPS and regenerate the lockfile from a trusted registry with integrity metadata.",
                                  impact="Downloaded artifacts may be harder to verify.", dependency=f"{path}:{key}")
            if entry.get("deprecated"):
                yield finding("Supply chain", "Dependency is marked deprecated", "low", path,
                              "Check upstream maintenance status and plan a migration to a supported package.",
                              impact="A deprecated package may stop receiving updates.", dependency=f"{path}:{key}")
