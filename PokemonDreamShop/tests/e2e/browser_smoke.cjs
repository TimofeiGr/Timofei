const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
    const base = process.env.E2E_BASE_URL;
    if (!base) throw new Error('E2E_BASE_URL is required');
    const out = path.resolve('artifacts/browser');
    fs.mkdirSync(out, { recursive: true });
    const browser = await chromium.launch({ headless: true, channel: process.env.BROWSER_CHANNEL || 'msedge' });
    try {
        const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        const response = await page.goto(base);
        if (response.headers()['x-shop-environment'] !== 'e2e') throw new Error('Dedicated e2e server required');
        await page.locator('h2 a').filter({ hasText: 'Пикачу' }).click();
        await page.locator('.pokemon-photo img').evaluate(img => img.decode());
        await page.screenshot({ path: path.join(out, 'product-desktop.png'), fullPage: true });
        await page.locator('[data-photo-open]').click();
        if (!await page.locator('dialog').evaluate(d => d.open)) throw new Error('Zoom failed');
        await page.keyboard.press('Escape');
        await page.getByRole('button', { name: 'Добавить в корзину', exact: true }).click();
        await page.getByRole('link', { name: 'Перейти в корзину', exact: true }).click();
        await page.getByRole('link', { name: 'Оформить заказ', exact: true }).click();
        await page.locator('[name=customer_name]').fill('Browser Test Buyer');
        await page.locator('[name=phone]').fill('70000000000');
        await page.locator('[name=address]').fill('Fictional test address');
        await page.getByRole('button', { name: 'Подтвердить заказ', exact: true }).click();
        await page.getByRole('heading', { name: 'Мои заказы', exact: true }).waitFor();
        await page.getByRole('cell', { name: 'Browser Test Buyer', exact: true }).waitFor();
        await page.screenshot({ path: path.join(out, 'order.png'), fullPage: true });
        for (const width of [390, 320, 900]) {
            await page.setViewportSize({ width, height: 844 });
            await page.goto(base + '/products/1');
            if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error(`Overflow ${width}`);
            await page.screenshot({ path: path.join(out, `product-${width}.png`), fullPage: true });
        }
        await page.goto(base + '/products/7');
        if (await page.locator('.detail-purchase button').count()) throw new Error('Priceless can be purchased');
        if (errors.length) throw new Error(errors.join('\n'));
        console.log('PASS: browser checkout, images, zoom, 320/390/900/1440 layouts and priceless item.');
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
