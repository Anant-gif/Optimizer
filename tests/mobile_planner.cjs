// Run with Node and Playwright against the saved synthetic default demo.
const {chromium, devices} = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const html = fs.readFileSync(process.argv[2], "utf8");

async function check(browser, width, mode) {
  const page = await browser.newPage({...devices["iPhone 13"], viewport:{width, height:840},
    deviceScaleFactor:1, javaScriptEnabled:mode !== "disabled"});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(4000);
  let content = html;
  if (mode === "incomplete") content = html.replace('<script id="prepared" type="application/json">', '$&!');
  if (mode === "blocked") content = html.replace("<head>", '<head><meta http-equiv="Content-Security-Policy" content="script-src \'none\'">');
  if (mode === "interactive") await page.evaluate(() => { Array.prototype.at = undefined; });
  await page.setContent(content);
  const text = id => page.locator(id).innerText();
  if (mode === "interactive") {
    assert(await page.isHidden("#snapshot"));
    assert.match(await text("#summary"), /519.70/);
    assert.equal(await page.locator("#rows tbody tr").count(), 4);
    assert.equal(await page.locator("#retailer option").count(), 3);
    await page.tap("#shared");
    assert.match(await text("#summary"), /1,416.16/);
    await page.tap("#trial button");
    assert.match(await text("#summary"), /1,744.15/);
    await page.fill("#budget", "8000");
    assert.match(await text("#summary"), /1,416.16/);
    await page.tap("#compareBudgets");
    assert.equal(await page.locator("#steps tbody tr").count(), 12);
    await page.tap("#review button");
    assert.equal(await page.locator(".Keep").count(), 2);
  } else {
    assert(await page.isHidden("main"));
    assert(await page.isHidden("#tools"));
    assert.match(await text("#snapshot"), /519.70/);
    assert.match(await text("#snapshot"), /1,416.16/);
    await page.locator("summary").first().tap();
    assert.match(await page.locator("details").first().innerText(), /589.08/);
  }
  if (mode === "incomplete") assert.equal(errors.length, 1);
  else assert.deepEqual(errors, []);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.close();
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  try {
    for (const width of [320, 390, 768]) {
      for (const mode of ["disabled", "blocked", "incomplete", "interactive"]) {
        await check(browser, width, mode);
        console.log(width, mode, "passed");
      }
    }
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
