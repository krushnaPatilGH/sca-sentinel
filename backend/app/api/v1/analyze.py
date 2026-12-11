"""One-shot upload analysis for the browser UI."""

import json
import urllib.error
import urllib.request
from urllib.parse import quote
from datetime import datetime, timezone
from starlette.concurrency import run_in_threadpool

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.scanner.manifest import MAX_UPLOAD_BYTES, ManifestError, parse_upload

router = APIRouter(tags=["Analysis"])
OSV_URL = "https://api.osv.dev/v1/querybatch"


def query_osv(dependencies):
    results = []
    for start in range(0, len(dependencies), 100):
        batch = dependencies[start:start + 100]
        queries = [{"package": {"name": dep["name"], "ecosystem": dep["ecosystem"]}, "version": dep["version"]} for dep in batch]
        request = urllib.request.Request(OSV_URL, data=json.dumps({"queries": queries}).encode(), headers={"Content-Type": "application/json", "User-Agent": "sca-sentinel-local/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Vulnerability lookup failed: {exc}") from exc
        batch_results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(batch_results, list) or len(batch_results) != len(batch):
            raise HTTPException(status_code=502, detail="Vulnerability service returned an incomplete response")
        for result in batch_results:
            if not isinstance(result, dict) or not isinstance(result.get("vulns", []), list):
                raise HTTPException(status_code=502, detail="Vulnerability service returned an invalid response")
            if any(not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"] for v in result.get("vulns", [])):
                raise HTTPException(status_code=502, detail="Vulnerability service returned an invalid advisory")
        results.extend(batch_results)
    return results


@router.post("/analyze")
async def analyze(file: UploadFile = File(...)):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        dependencies, skipped, manifests = parse_upload(file.filename or "", content)
    except ManifestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    matches = await run_in_threadpool(query_osv, dependencies) if dependencies else []
    for dep, result in zip(dependencies, matches):
        dep["vulnerabilities"] = [{"id": identifier, "url": f"https://osv.dev/vulnerability/{quote(identifier, safe='')}"} for identifier in sorted({v["id"] for v in result.get("vulns", [])})]
    affected = sum(bool(dep["vulnerabilities"]) for dep in dependencies)
    warnings = []
    if skipped:
        warnings.append(f"{skipped} entries skipped: only supported exact versions are checked. Ranges, markers, includes and unsupported syntax are not resolved.")
    if not dependencies:
        warnings.append("No exact dependency versions were checked. This is not a clean scan.")
    coverage = "none" if not dependencies else "partial" if skipped else "complete"
    return {
        "report_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {"dependencies": len(dependencies), "affected": affected,
                    "vulnerabilities": sum(len(dep["vulnerabilities"]) for dep in dependencies),
                    "unique_advisories": len({v["id"] for dep in dependencies for v in dep["vulnerabilities"]}),
                    "skipped": skipped, "coverage": coverage},
        "warnings": warnings, "manifests": manifests, "dependencies": dependencies,
    }
