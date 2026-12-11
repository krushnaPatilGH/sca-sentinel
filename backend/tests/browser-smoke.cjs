// Run from the project root after: npm install --prefix .test-tools --no-save playwright
const { chromium } = require('../../.test-tools/node_modules/playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

(async () => {
  const browser = await chromium.launch({channel: 'chrome', headless: true});
  const page = await browser.newPage({viewport: {width: 1280, height: 1000}});
  const errors = []; const checks = [];
  page.on('pageerror', error => errors.push(error.message));
  const report = {
    report_version: '1.0', generated_at: '2026-12-10T08:00:00+00:00',
    summary: {dependencies: 2, affected: 1, vulnerabilities: 1, unique_advisories: 1, skipped: 1, coverage: 'partial'},
    warnings: ['1 entry skipped; only exact versions are checked.'], manifests: ['requirements.txt'],
    dependencies: [
      {name: 'example-risk', version: '1.0', ecosystem: 'PyPI', source: 'requirements.txt', vulnerabilities: [{id: 'TEST-1', url: 'https://osv.dev/vulnerability/TEST-1'}]},
      {name: 'example-clear', version: '2.0', ecosystem: 'PyPI', source: '=formula,<img src=x onerror=alert(1)>', vulnerabilities: []},
    ],
  };
  let response = report; let code = 200;
  await page.route('**/api/v1/analyze', route => route.fulfill({status: code, json: response}));
  await page.goto('http://localhost:8000');
  async function scan() {
    await page.locator('#file').setInputFiles({name: 'requirements.txt', mimeType: 'text/plain', buffer: Buffer.from('example==1.0')});
    await page.locator('#scanButton').click();
    await page.waitForFunction(() => !document.getElementById('scanButton').disabled);
  }
  try {
    await scan();
    assert.equal(await page.locator('#rows tr').count(), 2); checks.push('Results render with warnings and package sources');
    assert.match(await page.locator('#coverage').textContent(), /partial/);
    assert.equal(await page.locator('#rows img').count(), 0); checks.push('Uploaded HTML is displayed as text');
    await page.locator('#filter').selectOption('affected');
    assert.equal(await page.locator('#rows tr').count(), 1);
    await page.locator('#filter').selectOption('clear');
    assert.match(await page.locator('#rows').textContent(), /example-clear/); checks.push('Both result filters work');
    await page.locator('#filter').selectOption('all');
    await page.locator('#search').fill('missing');
    assert.equal(await page.locator('#rows tr').count(), 0); checks.push('Search handles no matches');
    await page.locator('#search').fill('risk');
    assert.equal(await page.locator('#rows tr').count(), 1); checks.push('Package search works');
    for (const format of ['json', 'csv']) {
      const pending = page.waitForEvent('download');
      await page.locator(`#${format}Export`).click();
      const download = await pending;
      const file = `test-evidence/browser-export.${format}`; await download.saveAs(file);
      const content = fs.readFileSync(file, 'utf8');
      if (format === 'json') assert.equal(JSON.parse(content).dependencies.length, 2);
      else { assert.match(content, /example-clear/); assert.match(content, /"'=formula/); }
      checks.push(`${format.toUpperCase()} download includes full report despite active filter`);
    }
    await page.locator('#search').fill('');
    await page.screenshot({path: 'test-evidence/browser-desktop.png', fullPage: true});
    await page.setViewportSize({width: 390, height: 844});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path: 'test-evidence/browser-mobile.png', fullPage: true}); checks.push('Mobile layout has no page overflow');
    response = {...report, summary: {...report.summary, dependencies: 0, affected: 0, vulnerabilities: 0, unique_advisories: 0, coverage: 'none'}, warnings: ['No exact versions checked. This is not a clean scan.'], dependencies: []};
    await scan();
    assert.match(await page.locator('#status').textContent(), /without checking/); checks.push('Empty scans show incomplete coverage');
    code = 502; response = {detail: 'Vulnerability lookup failed: offline'};
    await scan();
    assert.equal(await page.locator('#results').isVisible(), false);
    assert.match(await page.locator('#status').textContent(), /offline/); checks.push('Service failures hide previous results and show error');
    assert.deepEqual(errors, []); checks.push('No browser JavaScript errors');
    fs.writeFileSync('test-evidence/browser-results.json', JSON.stringify({passed: checks.length, failed: 0, mode: 'Controlled API responses; real Chrome browser', checks}, null, 2));
    console.log(`${checks.length} browser checks passed`);
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
