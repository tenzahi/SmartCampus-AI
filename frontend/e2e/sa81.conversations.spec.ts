import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const credentialPath = path.resolve(process.cwd(), ".playwright-sa81-credentials.json");
const credentials = JSON.parse(readFileSync(credentialPath, "utf8")) as {
  candidate: { email: string; password: string };
};

async function loginCandidate(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder("nom@exemple.tn").fill(credentials.candidate.email);
  await page.getByPlaceholder("••••••••").fill(credentials.candidate.password);
  const response = page.waitForResponse(
    (item) => item.url().endsWith("/api/auth/login") && item.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Se connecter" }).click();
  expect((await response).status()).toBe(200);
  await expect(page).toHaveURL(/\/candidate\/dashboard$/);
}

test("candidate conversation history request is authenticated and succeeds", async ({ page }) => {
  await loginCandidate(page);
  const historyResponse = page.waitForResponse(
    (item) => item.url().endsWith("/api/conversations") && item.request().method() === "GET",
  );
  await page.goto("/candidate/conversations");
  expect((await historyResponse).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Mes conversations" }).first()).toBeVisible();
  await expect(page.getByRole("main").getByText("Conversations enregistrées", { exact: true }).first())
    .toBeVisible();
});

test("expired candidate token is rejected and clears the protected session", async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem("jwt_token", "synthetic-invalid-token"));
  const profileResponse = page.waitForResponse(
    (item) => item.url().endsWith("/api/auth/me") && item.request().method() === "GET",
  );
  await page.goto("/candidate/conversations");
  expect((await profileResponse).status()).toBe(401);
  await expect(page).toHaveURL(/\/login(?:\?.*)?$/);
  expect(await page.evaluate(() => window.localStorage.getItem("jwt_token"))).toBeNull();
});
