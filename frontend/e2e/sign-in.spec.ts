import { expect, test } from '@playwright/test'

// The e2e server runs in local mode, so team mode is simulated at the network edge to test the UI's side of the contract.
test('team mode shows a sign-in form, reports bad credentials, and sends the CSRF token on writes', async ({ page }) => {
  let signedIn = false
  await page.route('**/api/auth/status', r => r.fulfill({ json: { mode: 'users', has_users: true, user: signedIn ? { id: 'u1', email: 'a@example.com', name: 'Ada', role: 'admin' } : null, csrf: signedIn ? 'csrf-123' : null } }))
  await page.route('**/api/auth/login', async r => {
    if (r.request().postDataJSON().password !== 'right-password') return r.fulfill({ status: 401, json: { detail: { code: 'bad_credentials', message: 'Invalid email or password' } } })
    signedIn = true
    return r.fulfill({ json: { user: {}, csrf: 'csrf-123' } })
  })
  await page.goto('/workflows')
  await expect(page.getByTestId('sign-in')).toBeVisible()
  await page.getByLabel('Email').fill('a@example.com')
  await page.getByLabel('Password').fill('wrong-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toContainText('Invalid email or password')
  await page.getByLabel('Password').fill('right-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByTestId('sign-out')).toBeVisible()
  const write = page.waitForRequest(q => q.method() === 'POST' && q.url().endsWith('/api/workflows'))
  await page.getByLabel('Workflow name').fill('csrf check')
  await page.getByRole('button', { name: 'Create' }).click()
  const headers = (await write).headers()
  expect(headers['x-flowpilot-csrf']).toBe('csrf-123')
  expect(headers['x-flowpilot-token']).toBeUndefined()
})
