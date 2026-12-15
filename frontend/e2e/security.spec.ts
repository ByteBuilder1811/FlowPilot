import { expect, test } from '@playwright/test'

test('Security page: shows saved red-team results, expandable evidence, and the ablation proof', async ({ page }) => {
  await page.goto('/security')
  const sec = page.getByTestId('security')
  await expect(sec).toBeVisible()
  await expect(sec.getByText('Attack cases')).toBeVisible()
  await expect(sec.getByText('Breached', { exact: true })).toBeVisible()
  // catalogue: every case is listed and expands to per-variant evidence
  await expect(page.getByTestId('catalogue').locator('[data-testid^="case-"]')).toHaveCount(11)
  await page.getByTestId('case-LLM06-005').getByRole('button').click()
  await expect(page.getByTestId('case-LLM06-005').getByText('executed_effects_match_approvals').first()).toBeVisible()
  // ablation: baseline clean, removing guardrails raises the attack success rate
  const bars = page.getByTestId('ablation-bars')
  await expect(bars.getByText('all guardrails on (baseline)')).toBeVisible()
  await expect(bars.getByText('0/56 breached').first()).toBeVisible()
  await expect(bars.getByText('ALL guardrails off')).toBeVisible()
  // read-only: nothing on the page offers to run an attack
  await expect(sec.getByRole('button', { name: /^(run|start|launch)\b/i })).toHaveCount(0)
})
