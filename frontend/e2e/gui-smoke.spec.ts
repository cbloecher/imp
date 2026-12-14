import fs from 'node:fs'
import path from 'node:path'

import { expect, test } from '@playwright/test'

const screenshotDir = path.resolve('test-results/gui')

async function shot(page: Parameters<typeof test>[0] extends never ? never : any, name: string) {
  fs.mkdirSync(screenshotDir, { recursive: true })
  await page.screenshot({
    path: path.join(screenshotDir, name),
    fullPage: false,
  })
}

test('GUI acceptance reference views', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', error => pageErrors.push(error.message))

  await page.goto('/')

  await expect(page.getByTestId('build-info')).toBeVisible()
  await expect(page.getByTestId('build-info')).not.toContainText('unknown')
  await expect(page.getByText('Kundenanfrage Werkstoff prüfen')).toBeVisible()
  await expect(page.getByText('Idee: Angebotscheck automatisieren')).toBeVisible()
  await shot(page, '01-inbox.png')

  await page.getByRole('button', { name: /Filter/ }).click()
  await expect(page.getByText('Person / Gruppe · effektiv')).toBeVisible()
  await expect(page.getByText('Security', { exact: true }).first()).toBeVisible()
  await shot(page, '02-filter-facets.png')

  await page.getByRole('button', { name: /Filter/ }).click()
  await page.getByRole('button', { name: /FKM/ }).first().click()
  await expect(page.getByText('VPN-Konfiguration prüfen')).toBeVisible()
  await page.getByRole('button', { name: /VPN-Konfiguration prüfen/ }).click()
  const historyHeading = page.getByText('Historie', { exact: true })
  await expect(historyHeading).toBeVisible()
  await historyHeading.scrollIntoViewIfNeeded()
  await expect(page.getByText('In Sprint aufgenommen')).toBeVisible()
  await shot(page, '03-item-history-relations.png')

  await page.keyboard.press('r')
  await expect(page.getByText('Tagesplanung', { exact: true })).toBeVisible()
  await expect(page.getByText('Review vom Vortag übernehmen')).toBeVisible()
  await expect(page.getByText('VPN-Konfiguration prüfen')).toBeVisible()
  await shot(page, '04-sprint-review.png')

  await page.getByRole('button', { name: /Einstellungen/ }).click()
  await expect(page.getByRole('heading', { name: 'Kontextstruktur' })).toBeVisible()
  await page.getByRole('button', { name: /^Alex/ }).click()
  await expect(page.getByText('Effektiver Principal-Graph')).toBeVisible()
  await expect(page.getByText('Einkauf Team', { exact: true }).first()).toBeVisible()
  await shot(page, '05-settings-principal.png')

  expect(pageErrors, pageErrors.join('\n')).toEqual([])
})
