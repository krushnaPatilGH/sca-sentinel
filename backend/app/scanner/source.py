import io
import re
import stat
from pathlib import PurePosixPath
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

MAX_UPLOAD = 16 * 1024 * 1024
MAX_TEXT = 4 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MANIFESTS = {"package.json", "package-lock.json", "requirements.txt", "pyproject.toml"}
IGNORED = {".git", "node_modules", ".venv", "vendor", "__pycache__"}
GITHUB = re.compile(r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})/?")


def clean_path(path: str) -> tuple[str, ...]:
    parts = path.split("/")
    if (any(part in {"", ".", ".."} for part in parts)
            or re.search(r"[\\:\x00-\x1f\x7f]", path) or len(path) > 500):
        raise ValueError("The repository contains an unsafe path.")
    return tuple(parts)


def eligible(parts: tuple[str, ...]) -> bool:
    return not IGNORED.intersection(parts)


def read_archive(data: bytes, strip_root: bool = False) -> dict[str, str]:
    files = {}
    total = 0
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 15_000:
                raise ValueError("The ZIP contains too many entries.")
            for entry in entries:
                parts = clean_path(entry.orig_filename.rstrip("/"))
                if entry.is_dir() or stat.S_ISLNK(entry.external_attr >> 16):
                    continue
                if strip_root:
                    parts = parts[1:]
                if not parts or not eligible(parts):
                    continue
                if entry.file_size > MAX_TEXT:
                    if PurePosixPath(parts[-1]).name in MANIFESTS:
                        raise ValueError("A manifest exceeds the 4 MB limit.")
                    continue
                total += entry.file_size
                if total > MAX_TOTAL:
                    raise ValueError("Uncompressed repository data exceeds 32 MB.")
                content = archive.read(entry)
                if b"\0" in content:
                    continue
                path = "/".join(parts)
                if path in files:
                    raise ValueError("The ZIP contains duplicate paths.")
                try:
                    files[path] = content.decode("utf-8-sig")
                except UnicodeDecodeError:
                    continue
    except (BadZipFile, RuntimeError, NotImplementedError, OSError) as exc:
        raise ValueError("Could not read the ZIP archive.") from exc
    return files


def github_coordinates(url: str) -> tuple[str, str]:
    match = GITHUB.fullmatch(url.strip())
    if not match:
        raise ValueError("Enter a GitHub repository URL in owner/repository format.")
    owner, repository = match.groups()
    return owner, repository.removesuffix(".git")


def github_files(url: str) -> dict[str, str]:
    owner, repository = github_coordinates(url)
    request = Request(f"https://api.github.com/repos/{owner}/{repository}/zipball",
                      headers={"User-Agent": "SCA-Sentinel", "Accept": "application/vnd.github+json"})
    try:
        with urlopen(request, timeout=18) as response:
            data = response.read(MAX_UPLOAD + 1)
    except OSError as exc:
        raise ValueError("GitHub could not provide the archive. Check that the repository is public and available.") from exc
    if len(data) > MAX_UPLOAD:
        raise ValueError("The GitHub archive exceeds 16 MB.")
    return read_archive(data, strip_root=True)
