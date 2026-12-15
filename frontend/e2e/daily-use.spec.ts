import { expect, test } from '@playwright/test'
import { E, N, makeWorkflow } from './helpers'

const simple = (name: string) => makeWorkflow(name, [N('start', 'start', 'Start', { trigger: 'manual', input_schema: { type: 'object', required: ['name'], properties: { name: { type: 'string', description: 'Who to greet' }, times: { type: 'integer' }, loud: { type: 'boolean' } } } }), N('end', 'end', 'End', { output: 'done' }, 300, 0)], [E('start', 'end')])

test('unsaved edits: leaving Studio asks Save / Discard / Stay and never loses work silently', async ({ page }) => {
  const wid = await simple('Guard me')
  await page.goto(`/workflows/${wid}`)
  await page.getByTestId('palette-transform').click()
  await expect(page.getByText('Unsaved changes')).toBeVisible()
  // Stay
  await page.getByRole('link', { name: 'Runs' }).first().click()
  const dlg = page.getByRole('dialog', { name: 'Leave without saving?' })
  await expect(dlg).toBeVisible()
  await expect(page.getByTestId('leave-stay')).toBeFocused()          // safest option has initial focus
  await page.getByTestId('leave-stay').click()
  await expect(page).toHaveURL(new RegExp(`/workflows/${wid}`))
  await expect(page.getByText('Unsaved changes')).toBeVisible()
  // Save and leave: work is persisted
  await page.getByRole('link', { name: 'Runs' }).first().click()
  await page.getByTestId('leave-save').click()
  await expect(page).toHaveURL(/\/runs$/)
  await page.goto(`/workflows/${wid}`)
  await expect(page.locator('.react-flow__node')).toHaveCount(3)
  // Discard: work is dropped
  await page.getByTestId('palette-http').click()
  await page.getByRole('link', { name: 'Runs' }).first().click()
  await page.getByTestId('leave-discard').click()
  await expect(page).toHaveURL(/\/runs$/)
  await page.goto(`/workflows/${wid}`)
  await expect(page.locator('.react-flow__node')).toHaveCount(3)
})

test('unsaved edits survive a refresh as a recoverable local draft', async ({ page }) => {
  const wid = await simple('Recover me')
  await page.goto(`/workflows/${wid}`)
  await page.getByTestId('palette-transform').click()
  await page.waitForTimeout(900)                                      // draft is backed up ~500ms after the last edit
  page.once('dialog', d => d.accept())                                // the browser's "leave site?" prompt
  await page.reload()
  await expect(page.getByTestId('recover-banner')).toBeVisible()
  await expect(page.locator('.react-flow__node')).toHaveCount(2)      // not applied silently
  await page.getByTestId('recover-restore').click()
  await expect(page.locator('.react-flow__node')).toHaveCount(3)
  await expect(page.getByText('Unsaved changes')).toBeVisible()
  await page.getByTestId('save').click()
  await expect(page.getByRole('status').first()).toContainText('Draft saved')
  await page.reload()
  await expect(page.getByTestId('recover-banner')).toHaveCount(0)     // saved: nothing left to recover
  await expect(page.locator('.react-flow__node')).toHaveCount(3)
})

test('validation never shows a stale "valid": failure is explicit and retryable', async ({ page }) => {
  const wid = await simple('Validate me')
  await page.goto(`/workflows/${wid}`)
  await expect(page.getByTestId('issues')).toContainText('Workflow is valid')
  await page.route('**/validate', r => r.abort())
  await page.getByTestId('palette-transform').click()
  await expect(page.getByTestId('issues')).toContainText("Couldn't validate this draft")
  await expect(page.getByTestId('issues')).not.toContainText('Workflow is valid')
  await page.unroute('**/validate')
  await page.getByTestId('validate-retry').click()
  await expect(page.getByTestId('issues')).toContainText(/valid|warning|error/)
  await expect(page.getByTestId('issues')).not.toContainText("Couldn't validate")
})

test('Studio offers Retry when its metadata fails to load', async ({ page }) => {
  const wid = await simple('Retry me')
  let fail = true
  await page.route('**/api/meta', r => (fail ? r.abort() : r.continue()))
  await page.goto(`/workflows/${wid}`)
  await expect(page.getByRole('alert')).toBeVisible()
  fail = false
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByTestId('run-open')).toBeVisible()
})

test('Workflows: a failed Create is reported inline and the button unlocks', async ({ page }) => {
  await page.goto('/workflows')
  await page.route('**/api/workflows', r => (r.request().method() === 'POST' ? r.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":{"code":"boom","message":"server exploded"}}' }) : r.continue()))
  await page.getByLabel('Workflow name').fill('will fail')
  const create = page.getByRole('button', { name: 'Create' })
  await create.click()
  await expect(page.getByTestId('action-error')).toContainText("Couldn't create the workflow")
  await expect(page.getByTestId('action-error')).toContainText('server exploded')
  await expect(create).toBeEnabled()
})

test('Run dialog: form from the input schema, raw JSON under Advanced, focus trapped and returned', async ({ page }) => {
  const wid = await simple('Form me')
  await page.goto(`/workflows/${wid}`)
  const opener = page.getByTestId('run-open')
  await opener.focus()
  await opener.click()
  const dlg = page.getByRole('dialog', { name: 'Run workflow' })
  await expect(dlg).toBeVisible()
  await expect(dlg.getByLabel('name')).toBeFocused()                  // initial focus lands on the first field
  await expect(page.getByTestId('run-form')).toContainText('Who to greet')
  await expect(dlg.getByLabel('times')).toHaveAttribute('type', 'number')
  await expect(dlg.getByLabel('loud')).toHaveAttribute('type', 'checkbox')
  await dlg.getByLabel('name').fill('ada')
  await dlg.getByLabel('times').fill('3')
  await dlg.getByTestId('run-advanced').click()
  await expect(dlg.getByLabel('Run input')).toHaveValue(/"name": "ada"[\s\S]*"times": 3/)   // the form and the JSON are the same input
  // Tab never leaves the dialog
  for (let i = 0; i < 12; i++) { await page.keyboard.press('Tab'); expect(await dlg.evaluate((d, a) => d.contains(a), await page.evaluateHandle(() => document.activeElement))).toBe(true) }
  await page.keyboard.press('Escape')
  await expect(dlg).toHaveCount(0)
  await expect(opener).toBeFocused()                                  // focus returns to what opened it
})

test('Overview drill-downs open the list the card counts (live runs, both failure statuses)', async ({ page }) => {
  await page.goto('/')
  await expect(page.locator('a[href="/runs?mode=live"]').first()).toBeVisible()
  const failed = page.locator('a[href="/runs?status=failed,timed_out&mode=live"]')
  await expect(failed).toHaveCount(1)
  await failed.click()
  await expect(page.getByLabel('Filter status')).toHaveValue('failed,timed_out')
  await expect(page.getByLabel('Filter mode')).toHaveValue('live')
})

test('phone: four labelled destinations plus More', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Primary' })
  for (const l of ['Overview', 'Workflows', 'Runs', 'Agents', 'More']) await expect(nav.getByText(l, { exact: true }).locator('visible=true')).toHaveCount(1)
  await expect(nav.getByText('Insights', { exact: true }).locator('visible=true')).toHaveCount(0)   // the old icon-only strip is gone
  await nav.getByRole('button', { name: 'More' }).click()
  const more = page.getByRole('dialog', { name: 'More destinations' })
  await expect(more.getByText('Security')).toBeVisible()
  await more.getByText('Security').click()
  await expect(page).toHaveURL(/\/security$/)
  await expect(more).toHaveCount(0)
})

test('Security shows the test date and an honest headline beside the metrics', async ({ page }) => {
  await page.goto('/security')
  await expect(page.getByTestId('provenance')).toContainText('Scripted compromised model')
  await expect(page.getByTestId('provenance')).toContainText(/tested \d{4}-\d{2}-\d{2}/)
  await expect(page.getByTestId('security')).toContainText('0 observed breaches in this test set')
})
