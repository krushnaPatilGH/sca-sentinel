"""Read supported dependency manifests without extracting uploaded archives."""

import io
import json
import re
import zipfile

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 2000
MAX_DEPENDENCIES = 500

PINNED_PYTHON = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[A-Za-z0-9_,. -]+\])?\s*==\s*([A-Za-z0-9][A-Za-z0-9._+!-]*)\s*(?:#.*)?$")
EXACT_NPM = re.compile(r"^v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$")


class ManifestError(ValueError):
    pass


def _requirements(raw, source):
    result = []
    skipped = 0
    for line in raw.decode("utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = PINNED_PYTHON.match(line)
        if match:
            result.append(("PyPI", re.sub(r"[-_.]+", "-", match.group(1).lower()), match.group(2), source))
        else:
            skipped += 1
    return result, skipped


def _npm(raw, source, locked):
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ManifestError(f"Invalid JSON in {source}") from exc
    if not isinstance(data, dict):
        raise ManifestError(f"Expected a JSON object in {source}")
    def mapping(value):
        if not isinstance(value, dict):
            raise ManifestError(f"Expected a dependency object in {source}")
        return value
    result = []
    skipped = 0
    if locked:
        packages = mapping(data.get("packages", {}))
        if packages:
            for path, item in packages.items():
                if not path or "node_modules/" not in path or not isinstance(item, dict):
                    continue
                name = item.get("name") or path.rsplit("node_modules/", 1)[-1]
                version = item.get("version")
                if isinstance(name, str) and isinstance(version, str) and EXACT_NPM.fullmatch(version):
                    result.append(("npm", name, version.lstrip("v"), source))
                else:
                    skipped += 1
        else:
            def walk(deps, depth=0):
                nonlocal skipped
                if depth > 50:
                    raise ManifestError("Dependency nesting exceeds 50 levels")
                for name, item in mapping(deps).items():
                    if not isinstance(item, dict):
                        skipped += 1
                        continue
                    version = item.get("version")
                    if isinstance(version, str) and EXACT_NPM.fullmatch(version):
                        result.append(("npm", name, version.lstrip("v"), source))
                    else:
                        skipped += 1
                    walk(item.get("dependencies", {}), depth + 1)
            walk(data.get("dependencies", {}))
    else:
        for section in ("dependencies", "devDependencies"):
            for name, version in mapping(data.get(section, {})).items():
                if isinstance(version, str) and EXACT_NPM.fullmatch(version):
                    result.append(("npm", name, version.lstrip("v"), source))
                else:
                    skipped += 1
    return result, skipped


def parse_upload(filename: str, content: bytes):
    """Return dependencies, skipped count, and analyzed manifest names."""
    if len(content) > MAX_UPLOAD_BYTES:
        raise ManifestError("Upload exceeds 20 MB")
    name = filename.lower()
    if name.endswith(".zip"):
        try:
            archive = zipfile.ZipFile(io.BytesIO(content))
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise ManifestError("ZIP has too many files")
            manifests = []
            for item in entries:
                basename = item.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
                if basename not in ("requirements.txt", "package-lock.json", "package.json"):
                    continue
                if "/node_modules/" in f"/{item.filename.lower().replace(chr(92), '/')}/":
                    continue
                if item.file_size > MAX_MANIFEST_BYTES:
                    raise ManifestError(f"Manifest exceeds 2 MB: {item.filename}")
                with archive.open(item) as stream:
                    raw = stream.read(MAX_MANIFEST_BYTES + 1)
                if len(raw) > MAX_MANIFEST_BYTES:
                    raise ManifestError(f"Manifest exceeds 2 MB: {item.filename}")
                manifests.append((item.filename.replace("\\", "/"), raw))
            archive.close()
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise ManifestError("Invalid ZIP file") from exc
    elif name.rsplit("/", 1)[-1] in ("requirements.txt", "package-lock.json", "package.json"):
        if len(content) > MAX_MANIFEST_BYTES:
            raise ManifestError("Manifest exceeds 2 MB")
        manifests = [(filename, content)]
    else:
        raise ManifestError("Upload a ZIP, requirements.txt, package-lock.json, or package.json")

    lock_dirs = {path.rpartition("/")[0] for path, _ in manifests if path.lower().endswith("package-lock.json")}
    dependencies = {}
    skipped = 0
    analyzed = []
    for path, raw in manifests:
        lower = path.lower()
        if lower.endswith("package.json") and path.rpartition("/")[0] in lock_dirs:
            continue
        if lower.endswith("requirements.txt"):
            found, count = _requirements(raw, path)
        else:
            found, count = _npm(raw, path, lower.endswith("package-lock.json"))
        analyzed.append(path)
        skipped += count
        for ecosystem, package, version, source in found:
            key = (ecosystem, package.lower(), version)
            dependencies.setdefault(key, {"ecosystem": ecosystem, "name": package, "version": version, "source": source})
            if len(dependencies) > MAX_DEPENDENCIES:
                raise ManifestError("More than 500 dependencies; upload a smaller project")
    if not analyzed:
        raise ManifestError("No supported manifests found in the upload")
    return list(dependencies.values()), skipped, analyzed
