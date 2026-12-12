import { expect, test } from '@playwright/test';

test('offline edit survives a real reload and remains isolated by owner', async ({ page }) => {
  const value = (testId: string) => page.locator(`[data-testid="${testId}"]`);

  await page.goto('/');
  await expect(value('selected-owner')).toHaveText('Selected owner: browser-e2e-account-a');
  await expect(value('project-title')).toHaveText('Project title: Account A baseline');

  await page.getByTestId('create-offline-edit').click();
  await page.getByTestId('create-offline-edit').click();
  await expect(value('project-title')).toHaveText(
    'Project title: Account A offline edit survived reload',
  );
  await expect(value('pending-count')).toHaveText('Pending operations: 1');

  // Exercise the same-origin browser page reload boundary, not a database reopen.
  await page.reload();
  await expect(value('project-title')).toHaveText(
    'Project title: Account A offline edit survived reload',
  );
  await expect(value('pending-count')).toHaveText('Pending operations: 1');
  await expect(value('sync-cursor')).toHaveText('Sync cursor: 17');

  await page.getByTestId('switch-owner-b').click();
  await expect(value('selected-owner')).toHaveText('Selected owner: browser-e2e-account-b');
  await expect(value('project-title')).toHaveText('Project title: Account B private project');
  await expect(value('pending-count')).toHaveText('Pending operations: 0');
  await expect(value('sync-cursor')).toHaveText('Sync cursor: 29');

  await page.getByTestId('switch-owner-a').click();
  await expect(value('selected-owner')).toHaveText('Selected owner: browser-e2e-account-a');
  await expect(value('project-title')).toHaveText(
    'Project title: Account A offline edit survived reload',
  );
  await expect(value('pending-count')).toHaveText('Pending operations: 1');
});
