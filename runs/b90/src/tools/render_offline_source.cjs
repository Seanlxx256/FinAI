// Render embedded markup and inline scripts in a fresh, offline browser context.
const fs = require('node:fs');
const { chromium } = require('playwright');

(async () => {
  const input = fs.readFileSync(process.argv[2], 'utf8');
  const browser = await chromium.launch({
    executablePath: process.env.CA_EVIDENCE_CHROMIUM || undefined,
    chromiumSandbox: true,
    args: ['--disable-background-networking', '--disable-sync',
           '--host-resolver-rules=MAP * ~NOTFOUND', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp'],
  });
  try {
    const context = await browser.newContext({ offline: true, serviceWorkers: 'block', acceptDownloads: false });
    const page = await context.newPage();
    const origin = 'https://snapshot.invalid/';
    let blocked = 0;
    await context.routeWebSocket('**/*', ws => { blocked++; ws.close(); });
    await context.route('**/*', route => {
      if (route.request().isNavigationRequest() && route.request().url() === origin &&
          route.request().frame() === page.mainFrame()) {
        return route.fulfill({ body: input, contentType: 'text/html; charset=utf-8',
          headers: { 'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'" } });
      }
      blocked++;
      return route.abort('blockedbyclient');
    });
    await page.goto(origin, { timeout: 10000, waitUntil: 'load' });
    await page.waitForTimeout(750);
    const result = await page.evaluate(() => ({
      text: (document.body?.innerText || '').slice(0, 120000),
      truncated: (document.body?.innerText || '').length > 120000,
      links: Array.from(document.querySelectorAll('a[href]')).slice(0, 500)
        .map(a => ({href: (a.getAttribute('href') || '').slice(0, 1500), label: (a.innerText || '').slice(0, 240)})),
    }));
    process.stdout.write(JSON.stringify({ engine: 'chromium-offline', engine_revision: browser.version(),
      blocked_requests: blocked, ...result }));
  } finally { await browser.close(); }
})().catch(() => { process.stderr.write('Offline renderer unavailable or timed out.\n'); process.exitCode = 1; });
