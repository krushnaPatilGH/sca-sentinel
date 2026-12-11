# Feature and test results — 10 December 2026

The updated application is available at http://localhost:8000 after rebuilding the local Docker API service. The PostgreSQL data volume was preserved. Automated API tests used isolated in-memory SQLite databases.

## Added features

- Search packages by name or manifest source; filter affected packages or packages with no known matches.
- Download the full scan report as JSON or CSV, regardless of the active filter. Reports include UTC timestamps, coverage, source files, and warnings. CSV exports neutralize spreadsheet formulas.
- Display complete, partial, or no coverage for supported entries in analyzed manifests. Empty and unpinned-only scans explicitly say that no versions were checked.
- Show unique advisory counts separately from package/advisory occurrences. Duplicate advisory IDs on a package are removed.
- Support Python extras on exact pins and normalize Python package names. Reject malformed dependency structures gracefully; avoid reading wildcard versions as exact pins. Correct npm lockfile precedence for root and Windows-style ZIP paths. Run network lookups outside the async event loop.

## Results

| Test group | Actual result | Outcome |
|---|---|---|
| Existing API regression suite | 12 tests passed before changes | PASS |
| Final API/scanner suite | 44 passed, 0 failed, 2.58 seconds | PASS |
| Chrome browser checks | 11 passed, 0 failed | PASS |
| Live OSV: lodash 4.17.20 | HTTP 200; 1 affected package, 4 advisories | Vulnerability-positive |
| Live OSV: is-number 7.0.0 | HTTP 200; 0 affected packages, 0 advisories | No known matches |
| Additional live check: lodash 4.17.21 | HTTP 200; 1 affected package, 2 advisories | Vulnerability-positive |
| Invalid JSON shape (`[]`) | HTTP 400 with explanatory message | Correct rejection |
| Unpinned-only requirements | HTTP 200; coverage `none`, warning, 0 versions checked | Correct incomplete result |
| Simulated OSV timeout/offline | HTTP 502; no clean-scan summary | Correct failure handling |
| Malformed OSV response | HTTP 502 | Correct failure handling |
| Unsupported file, corrupt ZIP, empty ZIP, oversized manifest | HTTP 400 | Correct rejection |
| Missing file | HTTP 422 | Correct rejection |
| More than 500 dependencies | HTTP 400 | Correct rejection |

Negative test cases passed because the application rejected or accurately described the problematic input. No failing tests remained. One third-party FastAPI/OpenTelemetry deprecation warning remains; it did not affect test outcomes.

API vulnerability cases use controlled OSV responses for reproducibility. Browser checks use controlled API responses in real headless Chrome, including deliberately hostile source text. Live OSV requests were separate checks against the running Docker application. Advisory counts can change as OSV changes. No known matches is not a guarantee of safety.

## Evidence

- [JUnit test results](backend/test-results.xml)
- [Browser check results](test-evidence/browser-results.json)
- [Desktop screenshot](test-evidence/browser-desktop.png) and [mobile screenshot](test-evidence/browser-mobile.png)
- [Live vulnerable result](test-evidence/live-vulnerable.json)
- [Live no-known-matches result](test-evidence/live-no-known-matches.json)
- [Additional lodash result](test-evidence/live-lodash-4.17.21.json)
- [Live invalid-input result](test-evidence/live-invalid.json)
- [Live unpinned result](test-evidence/live-no-pins.json)
- [Example JSON download](test-evidence/browser-export.json) and [CSV download](test-evidence/browser-export.csv), generated from browser test fixtures, not live findings.

## Reproduce

From the project root in PowerShell:

```powershell
docker compose up -d --build api
docker compose run --rm --no-deps -e DATABASE_URL=sqlite:// -v "${PWD}/backend:/workspace" -w /workspace api sh -c "pip install -r requirements-dev.txt && python -m pytest -v --junitxml=test-results.xml"
npm install --prefix .test-tools --no-save playwright
node backend/tests/browser-smoke.cjs
```

Browser checks require locally installed Google Chrome and the running application. Screenshots and downloads are saved under `test-evidence/`.

For a manual demonstration, upload each file from `examples/vulnerable/`, `examples/no-known-matches/`, `examples/unpinned/`, and `examples/invalid/` at http://localhost:8000. The vulnerable sample only declares a package version; it does not install or execute that package.

## Limits

Only supported exact pins are queried. Version ranges, environment markers, requirements includes, and unsupported syntax are skipped; package installation and source-code execution are not performed. Coverage refers to analyzed supported manifests, not the entire repository or unresolved transitive dependencies. Upload reports are not persisted on the server; download them to retain them. Tests do not establish production readiness, load capacity, authentication, or PostgreSQL migration coverage.
