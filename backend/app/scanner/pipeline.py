from pathlib import PurePosixPath

from app.scanner import advisories, configuration, dependencies, maintenance, secrets, supply_chain
from app.scanner.source import MANIFESTS


def analyze(files):
    notes = []
    findings = []
    packages, relationships, messages = dependencies.discover(files)
    notes.extend(messages)
    for label, run in [
        ("Secret detection", lambda: secrets.scan(files)),
        ("Container analysis", lambda: configuration.docker(files)),
        ("CI/CD analysis", lambda: configuration.workflows(files)),
        ("Supply-chain indicators", lambda: supply_chain.scan(files, packages)),
    ]:
        try:
            findings.extend(run())
        except (ValueError, TypeError, AttributeError, RecursionError) as exc:
            notes.append(f"{label} returned partial results ({type(exc).__name__}).")
        except configuration.yaml.YAMLError:
            notes.append(f"{label} returned partial results because a workflow could not be parsed.")
    if packages:
        signals, checked, selected, direct = maintenance.scan(packages)
        findings.extend(signals)
        notes.append(f'Registry maintenance metadata available for {checked} of {selected} sampled direct packages ({direct} total).')
        unresolved = sum(not package['version'] for package in packages)
        if unresolved:
            notes.append(f'{unresolved} dependency entries have no exact version and were left out of OSV matching.')
    advisory_status = "complete"
    if not any(package["version"] for package in packages):
        advisory_status = "skipped"
        notes.append("No exact dependency versions were available for advisory matching.")
    else:
        try:
            matched, partial = advisories.scan(packages)
            findings.extend(matched)
            if partial:
                advisory_status = "partial"
                notes.append(f"{partial} advisory records have matches but lack enrichment details.")
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            advisory_status = "unavailable"
            notes.append("OSV lookup failed. Static scanner results are available.")
    unique = {(item["category"], item["title"], item["path"], item["line"], item["dependency"]): item
              for item in findings}
    findings = sorted(unique.values(), key=lambda item: (-item["score"], item["path"], item["title"]))
    return {
        "files": len(files),
        "manifests": sorted(path for path in files if PurePosixPath(path).name in MANIFESTS),
        "platforms": sorted({package["ecosystem"] for package in packages}),
        "packages": packages, "relationships": relationships, "findings": findings,
        "notes": notes, "advisory_status": advisory_status,
        "risk_score": max((item["score"] for item in findings), default=0 if advisory_status == "complete" else None),
    }
