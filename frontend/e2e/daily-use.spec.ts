import { expect, test } from '@playwright/test'
import { E, N, apiCtx, makeWorkflow } from './helpers'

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
  for (const l of ['Overview', 'Workflows', 'Runs', 'Failure Lab', 'More']) await expect(nav.getByText(l, { exact: true }).locator('visible=true')).toHaveCount(1)
  await expect(nav.getByText('Insights', { exact: true }).locator('visible=true')).toHaveCount(0)   // secondary pages live under More, not in a scrolling icon strip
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

test('Studio toolbar: Run is primary, Save stands out only with unsaved changes, Export lives in the overflow menu', async ({ page }) => {
  const wid = await makeWorkflow('Toolbar', [N('start', 'start', 'Start', { trigger: 'manual' }), N('end', 'end', 'End', { output: 'x' }, 300, 0)], [E('start', 'end')])
  await page.goto(`/workflows/${wid}`)
  const save = page.getByTestId('save')
  await expect(save).toContainText('Saved')                                   // clean: quiet
  await expect(page.getByRole('button', { name: 'Export workflow' })).toHaveCount(0)
  await page.getByTestId('palette-transform').click()
  await expect(save).toContainText('Save changes')                            // dirty: amber attention
  await page.getByTestId('more-actions').click()
  await expect(page.getByRole('menuitem', { name: 'Export as JSON' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menuitem', { name: 'Export as JSON' })).toHaveCount(0)
  await save.click()
  await expect(save).toContainText('Saved')
})

test('sidebar: four daily destinations first, the rest grouped by intent', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Primary' })
  const links = await nav.getByRole('link').allInnerTexts()
  expect(links.slice(0, 4).map(t => t.trim())).toEqual(['Overview', 'Workflows', 'Runs', 'Failure Lab'])
  for (const g of ['Build', 'Evaluate', 'Settings']) await expect(nav.getByText(g, { exact: true }).first()).toBeVisible()
})

test('Needs your decision sits above the telemetry and is amber, with a specific action label', async ({ page }) => {
  const c = await apiCtx()
  const wid = await makeWorkflow('Needs approval', [N('start', 'start', 'Start', { trigger: 'manual' }), N('m', 'tool', 'Charge', { tool: 'mock.charge_card', args: { amount: 5, customer: 'dash' } }), N('end', 'end', 'End', { output: 'ok' }, 600, 0)], [E('start', 'm'), E('m', 'end')])
  await c.post(`/api/workflows/${wid}/run`, { data: { input: {} } })
  await page.goto('/')
  const needs = page.getByTestId('needs-decision')
  await expect(needs).toBeVisible({ timeout: 20000 })
  await expect(needs.getByRole('link', { name: /Review approval/ }).first()).toBeVisible()
  const [needsY, statY] = await Promise.all([needs.boundingBox(), page.getByText('Live runs', { exact: true }).boundingBox()])
  expect(needsY!.y).toBeLessThan(statY!.y)                                    // above the KPI row
})
