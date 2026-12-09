import { expect, test } from '@playwright/test';

/** A clinical system has nothing that belongs in a search index or an AI answer. */
test('search engines are told to stay out of every page', async ({ page, request }) => {
  const robots = await request.get('/robots.txt');
  expect(robots.ok()).toBe(true);
  expect((await robots.text()).trim().split('\n')).toEqual(['User-agent: *', 'Disallow: /']);

  for (const path of ['/', '/login', '/billing/some-invoice']) {
    await page.goto(path);
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex, nofollow, noarchive');
  }
});
