import { expect, test } from '@playwright/test'
import { unlink } from 'node:fs/promises'
import path from 'node:path'

const apiBase = 'http://localhost:8000'
const password = 'LocalE2Epass!5360'

async function registerInUi(page, email, name, role) {
  await page.getByRole('button', { name: 'Sign in' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Create an account' }).click()
  await dialog.getByLabel('Your name').fill(name)
  await dialog.getByLabel('SLU email').fill(email)
  await dialog.getByLabel('Password').fill(password)
  await dialog.getByLabel('Account type').selectOption(role)
  await dialog.getByRole('button', { name: 'Create account' }).click()
  await expect(dialog).toBeHidden()
}

test('seller posts, buyer filters, views recommendations, reserves, and checks out', async ({ page, request }) => {
  const suffix = Date.now()
  const sellerEmail = `e2e-seller-${suffix}@example.com`
  const buyerEmail = `e2e-buyer-${suffix}@example.com`
  const marker = `CampusE2E${suffix}`
  const firstTitle = `${marker} Physics Textbook`
  const secondTitle = `${marker} Physics Study Guide`
  const listingIds = []
  const uploadedImageNames = []

  try {
    const categoriesResponse = await request.get(`${apiBase}/categories`)
    expect(categoriesResponse.ok()).toBeTruthy()
    const categories = await categoriesResponse.json()
    const category = categories.find((item) => item.name === 'Textbooks') || categories[0]
    expect(category, 'Seed at least one category before running E2E tests').toBeTruthy()

    await page.goto('/')
    await expect(page.getByRole('heading', { name: /Good finds/i })).toBeVisible()
    await registerInUi(page, sellerEmail, `E2E Seller ${suffix}`, 'seller')

    async function publishListing(title, description, price, withPhoto = false) {
      await page.getByRole('button', { name: 'Post an item' }).first().click()
      const dialog = page.getByRole('dialog')
      await dialog.getByLabel('Item title').fill(title)
      await dialog.getByLabel('Description').fill(description)
      await dialog.getByLabel('Category').selectOption(String(category.id))
      await dialog.getByLabel('Price (USD)').fill(String(price))
      await dialog.getByLabel('Quantity').fill('1')
      if (withPhoto) {
        await dialog.locator('input[type="file"]').setInputFiles(path.resolve('src/assets/hero.png'))
      }
      const imageResponsePromise = withPhoto ? page.waitForResponse((response) =>
        /\/listings\/\d+\/image$/.test(new URL(response.url()).pathname)
          && response.request().method() === 'POST') : null
      const responsePromise = page.waitForResponse((response) =>
        response.url().endsWith('/listings') && response.request().method() === 'POST')
      await dialog.getByRole('button', { name: 'Publish listing' }).click()
      const response = await responsePromise
      expect(response.status()).toBe(201)
      const body = await response.json()
      listingIds.push(body.listing_id)
      if (imageResponsePromise) {
        const imageResponse = await imageResponsePromise
        expect(imageResponse.status()).toBe(200)
        const imageBody = await imageResponse.json()
        uploadedImageNames.push(path.basename(imageBody.image_url))
      }
      await expect(dialog).toBeHidden()
      if (withPhoto) await expect(page.getByRole('img', { name: title, exact: true })).toBeVisible()
    }

    await publishListing(firstTitle, 'Physics textbook for mechanics and calculus.', 18.5, true)
    await publishListing(secondTitle, 'Physics study guide with mechanics equations and examples.', 8.5)
    await page.getByRole('button', { name: 'Sign out' }).click()

    await registerInUi(page, buyerEmail, `E2E Buyer ${suffix}`, 'buyer')
    await page.getByRole('search').getByLabel('Search listings').fill(marker)
    await expect(page.getByRole('button', { name: firstTitle, exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: secondTitle, exact: true })).toBeVisible()

    await page.getByLabel('Minimum price').fill('15')
    await page.getByLabel('Maximum price').fill('20')
    await expect(page.getByRole('button', { name: firstTitle, exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: secondTitle, exact: true })).toBeHidden()
    await page.getByLabel('Minimum price').fill('')
    await page.getByLabel('Maximum price').fill('')
    await expect(page.getByRole('button', { name: secondTitle, exact: true })).toBeVisible()

    await page.getByRole('button', { name: firstTitle, exact: true }).click()
    const details = page.getByRole('dialog')
    await expect(details.getByRole('heading', { name: firstTitle })).toBeVisible()
    await expect(details.getByRole('heading', { name: 'Recommended for you' })).toBeVisible()
    await expect(details.getByRole('button', { name: new RegExp(secondTitle) })).toBeVisible()
    await details.getByRole('button', { name: 'Reserve this item' }).click()
    await expect(details.getByText('Held for you')).toBeVisible()
    await details.getByRole('button', { name: 'Confirm pickup' }).click()
    await expect(details.getByText('Reservation confirmed')).toBeVisible()

    await details.getByRole('button', { name: 'Close' }).click()
    await page.getByRole('button', { name: 'My reservations' }).click()
    const history = page.getByRole('dialog')
    await expect(history.getByRole('heading', { name: 'My reservations' })).toBeVisible()
    await expect(history.getByText(firstTitle)).toBeVisible()
    await expect(history.getByText('confirmed', { exact: true })).toBeVisible()
  } finally {
    if (listingIds.length > 0) {
      const tokenResponse = await request.post(`${apiBase}/auth/token`, {
        data: { email: sellerEmail, password },
      })
      if (tokenResponse.ok()) {
        const { access_token: token } = await tokenResponse.json()
        for (const listingId of listingIds) {
          await request.delete(`${apiBase}/listings/${listingId}`, {
            headers: { Authorization: `Bearer ${token}` },
          })
        }
      }
    }
    for (const imageName of uploadedImageNames) {
      await unlink(path.resolve('../backend/uploads', imageName)).catch(() => {})
    }
  }
})
