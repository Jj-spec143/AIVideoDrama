import { expect, test } from '@playwright/test';

test('offline edit survives a real reload and remains isolated by owner', async ({ page }) => {
  await page.goto('/');
  // Focusing the Flutter page activates its accessibility semantics tree.
  await page.keyboard.press('Tab');
  await expect(page.getByText('Selected owner: browser-e2e-account-a')).toBeVisible();
  await expect(page.getByText('Project title: Account A baseline')).toBeVisible();

  await page.getByRole('button', { name: 'Create offline edit for Account A' }).click();
  await page.getByRole('button', { name: 'Create offline edit for Account A' }).click();
  await expect(page.getByText('Project title: Account A offline edit survived reload')).toBeVisible();
  await expect(page.getByText('Pending operations: 1')).toBeVisible();

  // Exercise the same-origin browser page reload boundary, not a database reopen.
  await page.reload();
  await expect(page.getByText('Project title: Account A offline edit survived reload')).toBeVisible();
  await expect(page.getByText('Pending operations: 1')).toBeVisible();
  await expect(page.getByText('Sync cursor: 17')).toBeVisible();

  await page.getByRole('button', { name: 'Switch to Account B' }).click();
  await expect(page.getByText('Project title: Account B private project')).toBeVisible();
  await expect(page.getByText('Pending operations: 0')).toBeVisible();
  await expect(page.getByText('Sync cursor: 29')).toBeVisible();

  await page.getByRole('button', { name: 'Switch to Account A' }).click();
  await expect(page.getByText('Project title: Account A offline edit survived reload')).toBeVisible();
  await expect(page.getByText('Pending operations: 1')).toBeVisible();
});
