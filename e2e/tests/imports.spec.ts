import { expect, test } from '@playwright/test';

import { ORGANISATION, PASSWORD, signIn } from './support';

/**
 * A doctor imports an outside report for the demo patient, checks what was read, and files it.
 * Needs the API started with AAROGYA_DOCUMENT_EXTRACTOR=development, which invents a laboratory
 * report and a prescription and never reads the file. Demo clinic and invented patient only.
 */
const API = process.env.E2E_API_URL ?? 'http://localhost:8000/api/v1';
// A minimal PDF: the server checks the file is what it says it is, not what it contains.
const PDF = Buffer.from(`%PDF-1.4\n${'%'.padEnd(200, '0')}\n%%EOF\n`);

test.beforeAll(async ({ request }) => {
  // The patient's consent to AI processing, recorded at reception as a clinic would.
  const login = await request.post(`${API}/auth/login`, {
    data: { organisation_slug: ORGANISATION, email: 'reception@demo.example.com', password: PASSWORD },
  });
  const { access_token: token } = await login.json();
  const headers = { Authorization: `Bearer ${token}` };
  const found = await (await request.get(`${API}/patients/search?name=Demo%20Patient`, { headers })).json();
  for (const purpose of ['SPEECH_TRANSCRIPTION', 'AI_PROCESSING']) {
    const r = await request.post(`${API}/patients/${found[0].id}/consents`, { headers, data: { purpose, method: 'PAPER' } });
    expect([201, 409]).toContain(r.status()); // 409: already recorded by an earlier run
  }
});

test('a doctor imports an outside report and files what they checked', async ({ page, isMobile }) => {
  test.skip(isMobile, 'The same screens; run once on a wide screen.');
  await signIn(page, 'doctor');
  await page.getByRole('navigation').getByRole('link', { name: 'Patients', exact: true }).click();
  await page.getByLabel('Find a patient').fill('Demo Patient');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await page.getByText('Demo Patient').first().click();

  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'Import an outside report' }).click();
  await (await chooser).setFiles({ name: 'report.pdf', mimeType: 'application/pdf', buffer: PDF });

  await expect(page.getByText('Laboratory report, page 1')).toBeVisible();
  const hba1c = page.getByRole('checkbox', { name: /Hemoglobin A1c/ });
  await expect(hba1c).toHaveAttribute('aria-checked', 'true'); // the report names this patient
  await expect(page.getByText(/7\.2 % · range 4\.0–5\.6/)).toBeVisible();

  await page.getByRole('checkbox', { name: /Metformin/ }).click(); // leave the prescription out
  await page.getByRole('button', { name: 'Add 2 entries to the chart' }).click();

  await expect(page.getByText('Filed', { exact: true })).toBeVisible();
  await expect(page.getByText(/Added to Results/).first()).toBeVisible();
  await expect(page.getByText(/Left out/)).toBeVisible();
});
