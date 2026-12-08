import io
from zipfile import ZipFile, ZipInfo

import pytest

from app.scanner import advisories, maintenance
from app.scanner.pipeline import analyze
from app.scanner.source import github_coordinates, read_archive


def test_pipeline_combines_scanners_without_exposing_secret_value(monkeypatch):
    monkeypatch.setattr(maintenance, 'metadata', lambda _: None)
    private_key = "-----BEGIN PRIVATE KEY-----"
    monkeypatch.setattr(advisories, "request_json", lambda path, payload=None: (
        {"results": [{"vulns": [{"id": "TEST-1"}]} for _ in payload["queries"]]}
        if payload else {"summary": "Test advisory", "database_specific": {"severity": "HIGH"}}
    ))
    report = analyze({
        "package-lock.json": """{"packages": {
            "": {"dependencies": {"express": "1.0.0"}},
            "node_modules/express": {"version": "1.0.0", "dependencies": {"child": "1.0.0"}},
            "node_modules/child": {"version": "1.0.0"}
        }}""",
        "requirements.txt": "Flask>=3\nthis is invalid\n",
        "pyproject.toml": '[project]\ndependencies = ["pydantic==2.0.0"]',
        "server.env": private_key,
        "Dockerfile": "FROM alpine:3\nEXPOSE 5432",
        ".github/workflows/test.yml": "on: push\npermissions: write-all\njobs: {}",
        "package.json": '{"scripts":{"postinstall":"curl https://example.test"}}',
    })
    assert private_key not in str(report)
    assert len(report["relationships"]) == 1
    assert len(report["packages"]) == 4
    assert {item["category"] for item in report["findings"]} == {
        "Advisory", "CI/CD", "Container", "Secret", "Supply chain",
    }
    assert report["risk_score"] == max(item["score"] for item in report["findings"])
    assert "unsupported requirement" in report["notes"][0]


@pytest.mark.parametrize("path", ["../outside.txt", "folder/../../outside.txt", "C:/outside.txt", "folder\\file"])
def test_archive_rejects_unsafe_paths(path):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        info = ZipInfo(path)
        info.filename = path
        archive.writestr(info, 'unused')
    with pytest.raises(ValueError, match="unsafe path"):
        read_archive(stream.getvalue())


@pytest.mark.parametrize("url", [
    "https://github.com.evil.test/owner/repo", "https://github.com/owner/repo?foo=bar",
    "http://github.com/owner/repo", "https://github.com/owner/repo/tree/main",
])
def test_ingestion_accepts_only_public_github_repository_urls(url):
    with pytest.raises(ValueError):
        github_coordinates(url)


def test_failed_advisory_service_keeps_static_results(monkeypatch):
    monkeypatch.setattr(maintenance, 'metadata', lambda _: None)

    def unavailable(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(advisories, "request_json", unavailable)
    result = analyze({"requirements.txt": "requests==2.0.0", "Dockerfile": "FROM alpine:latest"})
    assert result["advisory_status"] == "unavailable"
    assert result["findings"][0]["category"] == "Container"
