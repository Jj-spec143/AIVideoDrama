import { expect, test } from '@playwright/test';

test('offline edit survives a real reload and remains isolated by owner', async ({ page }) => {
  await page.goto('/');
  // Flutter Web exposes its accessibility semantics as aria-labelled nodes,
  // not ordinary text nodes in the DOM.
  await page.keyboard.press('Tab');
  await expect(page.locator('[aria-label="Selected owner: browser-e2e-account-a"]')).toBeVisible();
  await expect(page.locator('[aria-label="Project title: Account A baseline"]')).toBeVisible();

  await page.getByRole('button', { name: 'Create offline edit for Account A' }).click();
  await page.getByRole('button', { name: 'Create offline edit for Account A' }).click();
  await expect(page.locator('[aria-label="Project title: Account A offline edit survived reload"]')).toBeVisible();
  await expect(page.locator('[aria-label="Pending operations: 1"]')).toBeVisible();

  // Exercise the same-origin browser page reload boundary, not a database reopen.
  await page.reload();
  await expect(page.locator('[aria-label="Project title: Account A offline edit survived reload"]')).toBeVisible();
  await expect(page.locator('[aria-label="Pending operations: 1"]')).toBeVisible();
  await expect(page.locator('[aria-label="Sync cursor: 17"]')).toBeVisible();

  await page.getByRole('button', { name: 'Switch to Account B' }).click();
  await expect(page.locator('[aria-label="Project title: Account B private project"]')).toBeVisible();
  await expect(page.locator('[aria-label="Pending operations: 0"]')).toBeVisible();
  await expect(page.locator('[aria-label="Sync cursor: 29"]')).toBeVisible();

  await page.getByRole('button', { name: 'Switch to Account A' }).click();
  await expect(page.locator('[aria-label="Project title: Account A offline edit survived reload"]')).toBeVisible();
  await expect(page.locator('[aria-label="Pending operations: 1"]')).toBeVisible();
});
