import { accessSync, constants, readFileSync } from 'node:fs';
import { chromium } from 'playwright';

const packageMetadata = JSON.parse(
  readFileSync(new URL('./node_modules/playwright/package.json', import.meta.url), 'utf8'),
);
const executablePath = chromium.executablePath();
accessSync(executablePath, constants.X_OK);
const revision = executablePath.match(/chromium[^/]*?-(\d+)/)?.[1];
if (!revision) throw new Error('Playwright returned an unrecognized Chromium path');

const launchOptions = {
  headless: true,
  args: [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--disable-extensions',
    '--ignore-certificate-errors',
    '--host-resolver-rules=MAP consent.trustarc.com 127.0.0.1',
    '--proxy-bypass-list=localhost;127.0.0.1;::1',
  ],
};
if (process.env.UI_BROWSER_PROXY) {
  launchOptions.proxy = { server: process.env.UI_BROWSER_PROXY };
}

let browser;
try {
  browser = await chromium.launch(launchOptions);
  const page = await browser.newPage();
  await page.setContent('<title>UI test agent browser smoke check</title>');
  if ((await page.title()) !== 'UI test agent browser smoke check') {
    throw new Error('Chromium did not complete the local page smoke check');
  }
} finally {
  await browser?.close();
}

console.log(JSON.stringify({
  playwright_version: packageMetadata.version,
  chromium_revision: revision,
}));
