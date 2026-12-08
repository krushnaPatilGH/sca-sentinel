import json
import posixpath
import re
import tomllib
from pathlib import PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

NPM_EXACT = re.compile(r"v?\d+\.\d+\.\d+(?:-[\w.-]+)?(?:\+[\w.-]+)?")
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")


def discover(files):
    packages = []
    links = set()
    messages = []
    for path, content in sorted(files.items()):
        filename = PurePosixPath(path).name
        root = posixpath.dirname(path)
        try:
            if filename == "package-lock.json":
                entries = json.loads(content)["packages"]
                if not isinstance(entries, dict):
                    raise ValueError
                direct = {name for section in SECTIONS for name in entries.get("", {}).get(section, {})}
                npm_paths = {}
                for npm_path, entry in entries.items():
                    if "/node_modules/" not in "/" + npm_path or entry.get("link"):
                        continue
                    name = entry.get("name") or npm_path.rsplit("node_modules/", 1)[-1]
                    version = entry.get("version", "")
                    if not NPM_EXACT.fullmatch(version):
                        continue
                    package_id = f"{path}:{npm_path}"
                    npm_paths[npm_path] = package_id
                    top_level = npm_path.count("node_modules/") == 1
                    declared_name = npm_path.rsplit("node_modules/", 1)[-1]
                    packages.append(package(package_id, name, version.removeprefix("v"), "npm", path,
                                            top_level and declared_name in direct, bool(entry.get("hasInstallScript"))))
                for npm_path, parent in npm_paths.items():
                    for section in ("dependencies", "optionalDependencies", "peerDependencies"):
                        for name in entries[npm_path].get(section, {}):
                            base = npm_path
                            while True:
                                target = npm_paths.get(posixpath.join(base, "node_modules", name))
                                if target:
                                    if target != parent:
                                        links.add((parent, target))
                                    break
                                if not base:
                                    break
                                base = base.rsplit("/node_modules/", 1)[0] if "/node_modules/" in base else ""
            elif filename == "package.json":
                document = json.loads(content)
                if posixpath.join(root, "package-lock.json") not in files:
                    for section in SECTIONS:
                        for name, version in document.get(section, {}).items():
                            resolved = version.removeprefix("v") if NPM_EXACT.fullmatch(version) else None
                            packages.append(package(f"{path}:{section}:{name}", name, resolved, "npm", path, True))
            elif filename in {"requirements.txt", "pyproject.toml"}:
                if filename == "pyproject.toml":
                    metadata = tomllib.loads(content)
                    project = metadata.get('project', {})
                    requirements = list(project.get("dependencies", []))
                    for group in project.get("optional-dependencies", {}).values():
                        requirements.extend(group)
                    poetry = metadata.get("tool", {}).get("poetry", {})
                    if not requirements and poetry:
                        sections = [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {})]
                        sections.extend(group.get("dependencies", {}) for group in poetry.get("group", {}).values())
                        for section in sections:
                            for name, constraint in section.items():
                                if name.lower() == "python":
                                    continue
                                version = constraint.get("version") if isinstance(constraint, dict) else constraint
                                try:
                                    requirements.append(name + "==" + str(Version(version)))
                                except (ValueError, TypeError):
                                    requirements.append(name)
                else:
                    joined = re.sub(r"\\\r?\n", " ", content)
                    requirements = [re.split(r"\s+#|\s+--hash=", line.strip(), maxsplit=1)[0]
                                    for line in joined.splitlines()]
                invalid = 0
                for index, line in enumerate(requirements):
                    if not line or line.startswith("#"):
                        continue
                    try:
                        entry = Requirement(line)
                        pins = list(entry.specifier)
                        version = str(Version(pins[0].version)) if len(pins) == 1 and pins[0].operator == "==" else None
                    except (ValueError, TypeError):
                        invalid += 1
                        continue
                    packages.append(package(f"{path}:{index}", canonicalize_name(entry.name), version, "PyPI", path, True))
                if invalid:
                    messages.append(f"{path}: {invalid} unsupported requirement entries.")
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            messages.append(f"{path}: could not parse the manifest or lockfile.")
    if len(packages) > 5000:
        raise ValueError("Dependency analysis supports up to 5,000 entries.")
    return packages, sorted(links), messages


def package(key, name, version, ecosystem, path, direct, install_script=False):
    return {"id": key, "name": name, "version": version, "ecosystem": ecosystem,
            "path": path, "direct": direct, "install_script": install_script}
