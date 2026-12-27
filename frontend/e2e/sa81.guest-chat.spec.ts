import { expect, test } from "@playwright/test";

test("anonymous visitor starts, resumes, and can defer account creation", async ({ page }) => {
  const createSession = page.waitForResponse(
    (response) => response.url().endsWith("/api/chat/sessions") && response.request().method() === "POST",
  );
  await page.goto("/");
  const creationResponse = await createSession;
  if (creationResponse.status() === 429) {
    test.skip(true, "L’API a appliqué sa limite réelle de cinq sessions visiteur par jour pour cette IP.");
  }
  expect(creationResponse.status()).toBe(201);
  await expect(page.getByText(/Bonjour ! Je suis SmartCampus AI/)).toBeVisible();

  const originalSessionId = await page.evaluate(() => window.localStorage.getItem("guest_session_id"));
  expect(originalSessionId).toBeTruthy();
  expect(await page.evaluate(() => Boolean(window.localStorage.getItem("guest_token")))).toBe(true);

  const validateSession = page.waitForResponse(
    (response) => response.url().endsWith("/api/chat/sessions/me") && response.request().method() === "GET",
  );
  await page.reload();
  expect((await validateSession).status()).toBe(200);
  expect(await page.evaluate(() => window.localStorage.getItem("guest_session_id"))).toBe(originalSessionId);
  await expect(page.getByText(/Bonjour ! Je suis SmartCampus AI/)).toBeVisible();

  await page.getByRole("link", { name: "Formations" }).click();
  await expect(page).toHaveURL(/\/formations$/);
  const returnToChat = page.waitForResponse(
    (response) => response.url().endsWith("/api/chat/sessions/me") && response.request().method() === "GET",
  );
  await page.goto("/");
  expect((await returnToChat).status()).toBe(200);
  expect(await page.evaluate(() => window.localStorage.getItem("guest_session_id"))).toBe(originalSessionId);

  await page.getByRole("button", { name: "Préinscription" }).click();
  const prompt = page.getByRole("region", { name: "Connexion requise" });
  await expect(prompt).toContainText("Aucun rattachement n'a lieu sans votre accord.");
  await prompt.getByRole("button", { name: "Continuer sans compte" }).click();
  await expect(prompt).toHaveCount(0);
  expect(await page.evaluate(() => window.localStorage.getItem("guest_session_id"))).toBe(originalSessionId);

  await page.getByRole("button", { name: "Préinscription" }).click();
  await prompt.getByRole("link", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/login\?next=/);
});
