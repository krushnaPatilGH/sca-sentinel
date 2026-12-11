import io
import json
import urllib.error
import zipfile
from unittest.mock import patch

import pytest

from app.api.v1.analyze import query_osv
from app.scanner.manifest import MAX_MANIFEST_BYTES, parse_upload


def upload(client, name, data):
    return client.post('/api/v1/analyze', files={'file': (name, data)})


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        for name, content in files.items():
            z.writestr(name, content)
    return stream.getvalue()


def test_positive_vulnerable_scan(client):
    with patch('app.api.v1.analyze.query_osv', return_value=[{'vulns': [{'id': 'TEST-1'}, {'id': 'TEST-1'}]}, {'vulns': [{'id': 'TEST-1'}]}]):
        response = upload(client, 'requirements.txt', b'one==1.0\ntwo==2.0\nthree>=3')
    assert response.status_code == 200
    data = response.json()
    assert data['summary'] == {'dependencies': 2, 'affected': 2, 'vulnerabilities': 2, 'unique_advisories': 1, 'skipped': 1, 'coverage': 'partial'}
    assert data['warnings'] and data['generated_at']
    assert data['dependencies'][0]['vulnerabilities'][0]['url'].endswith('/TEST-1')


def test_negative_no_known_matches(client):
    with patch('app.api.v1.analyze.query_osv', return_value=[{}]):
        response = upload(client, 'package.json', b'{"dependencies":{"example":"1.2.3"}}')
    assert response.status_code == 200
    assert response.json()['summary']['affected'] == 0
    assert response.json()['summary']['coverage'] == 'complete'
    assert response.json()['warnings'] == []


@pytest.mark.parametrize('content', [b'', b'flask>=1\ndjango==4.*\n-r other.txt'])
def test_no_pins_is_not_clean(client, content):
    with patch('app.api.v1.analyze.query_osv') as lookup:
        response = upload(client, 'requirements.txt', content)
    assert response.status_code == 200
    assert response.json()['summary']['coverage'] == 'none'
    assert 'not a clean scan' in ' '.join(response.json()['warnings'])
    lookup.assert_not_called()


@pytest.mark.parametrize('name,content', [
    ('file.exe', b'anything'), ('project.zip', b'broken'),
    ('package.json', b'{'), ('package.json', b'[]'), ('package.json', b'null'),
    ('package.json', b'{"dependencies":[]}'),
    ('package-lock.json', b'{"packages":[]}'),
    ('package-lock.json', b'{"dependencies":{"x":{"version":"1.0.0","dependencies":null}}}'),
    ('requirements.txt', b'x' * (MAX_MANIFEST_BYTES + 1)),
    ('empty.zip', archive({'README.md': 'no manifests'})),
], ids=['unsupported', 'corrupt-zip', 'invalid-json', 'array-root', 'null-root', 'array-dependencies', 'array-packages', 'null-nested-dependencies', 'oversized-manifest', 'no-manifests'])
def test_invalid_upload_is_rejected(client, name, content):
    with patch('app.api.v1.analyze.query_osv') as lookup:
        response = upload(client, name, content)
    assert response.status_code == 400
    assert response.json()['detail']
    lookup.assert_not_called()


def test_missing_upload(client):
    assert client.post('/api/v1/analyze').status_code == 422


@pytest.mark.parametrize('prefix', ['', 'project/', 'project\\'])
def test_lockfile_precedence_and_vendor_exclusion(prefix):
    content = archive({
        prefix + 'package.json': '{"dependencies":{"example":"9.0.0"}}',
        prefix + 'package-lock.json': '{"packages":{"":{"name":"root"},"node_modules/example":{"version":"v1.2.3"}}}',
        prefix + 'node_modules/vendor/package.json': 'not json',
    })
    dependencies, skipped, manifests = parse_upload('project.zip', content)
    assert len(dependencies) == 1 and dependencies[0]['version'] == '1.2.3'
    assert skipped == 0 and len(manifests) == 1


def test_python_exact_pins_and_normalization():
    dependencies, skipped, _ = parse_upload('requirements.txt', b'My_Pkg[extra]==1.2.3 # comment\nmy.pkg==1.2.3\nwrong==1.2.*\nx==1.0; python_version>"3"\ny==1.0,!=1.0')
    assert len(dependencies) == 1
    assert dependencies[0]['name'] == 'my-pkg'
    assert skipped == 3


def test_legacy_npm_nested_dependencies():
    dependencies, _, _ = parse_upload('package-lock.json', json.dumps({'dependencies': {'a': {'version': '1.0.0', 'dependencies': {'b': {'version': '2.0.0'}}}}}).encode())
    assert {d['name'] for d in dependencies} == {'a', 'b'}


def test_dependency_limit(client):
    content = '\n'.join(f'package{i}==1.0' for i in range(501)).encode()
    assert upload(client, 'requirements.txt', content).status_code == 400


@pytest.mark.parametrize('payload', [[], {}, {'results': []}, {'results': [None]}, {'results': [{'vulns': None}]}, {'results': [{'vulns': [{}]}]}, {'results': [{'vulns': [{'id': 123}]}]}])
def test_malformed_upstream_returns_502(client, payload):
    with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
        response = upload(client, 'requirements.txt', b'example==1.0')
    assert response.status_code == 502


@pytest.mark.parametrize('error', [urllib.error.URLError('offline'), TimeoutError('timeout')])
def test_lookup_failure_is_not_clean(client, error):
    with patch('urllib.request.urlopen', side_effect=error):
        response = upload(client, 'requirements.txt', b'example==1.0')
    assert response.status_code == 502
    assert 'summary' not in response.json()


def test_osv_batching():
    dependencies = [{'name': f'example{i}', 'ecosystem': 'npm', 'version': '1.0.0'} for i in range(101)]
    with patch('urllib.request.urlopen', side_effect=[io.BytesIO(json.dumps({'results': [{}] * 100}).encode()), io.BytesIO(b'{"results":[{}]}')]) as request:
        assert len(query_osv(dependencies)) == 101
    assert [len(json.loads(call.args[0].data)['queries']) for call in request.call_args_list] == [100, 1]


def test_ui_assets(client):
    assert 'Download JSON' in client.get('/').text
    response = client.get('/static/scan.js')
    assert response.status_code == 200 and 'renderRows' in response.text
