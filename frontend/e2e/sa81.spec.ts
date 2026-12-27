import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, request, test, type APIRequestContext, type Page } from "@playwright/test";

const API_URL = "http://localhost:8001";
const credentialPath = path.resolve(process.cwd(), ".playwright-sa81-credentials.json");
const credentials = JSON.parse(readFileSync(credentialPath, "utf8")) as {
  fixture_tag: string;
  formation_id: number;
  candidate: { email: string; password: string; user_id: number };
  responsable: { email: string; password: string; user_id: number };
};

let api: APIRequestContext;
let responsableToken = "";
let slotId = 0;
let slotLocation = "";

async function apiLogin(
  context: APIRequestContext,
  account: { email: string; password: string },
) {
  const response = await context.post("/api/auth/login", {
    form: { username: account.email, password: account.password },
  });
  expect(response.status()).toBe(200);
  return (await response.json()).access_token as string;
}

async function loginInBrowser(
  page: Page,
  account: { email: string; password: string },
  expectedPath: RegExp,
) {
  await page.goto("/login");
  await page.getByPlaceholder("nom@exemple.tn").fill(account.email);
  await page.getByPlaceholder("••••••••").fill(account.password);
  const loginResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/auth/login") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Se connecter" }).click();
  expect((await loginResponse).status()).toBe(200);
  await expect(page).toHaveURL(expectedPath);
}

test.beforeAll(async () => {
  api = await request.newContext({ baseURL: API_URL });
  const health = await api.get("/health/db");
  expect(health.status()).toBe(200);
  expect(await health.json()).toEqual({ database: "ok" });

  responsableToken = await apiLogin(api, credentials.responsable);
  const staffHeaders = { Authorization: `Bearer ${responsableToken}` };

  const questionsResponse = await api.get("/api/interview/questions?active=true", {
    headers: staffHeaders,
  });
  expect(questionsResponse.status()).toBe(200);
  const questions = (await questionsResponse.json()) as Array<{ id: number }>;
  if (questions.length === 0) {
    const created = await api.post("/api/interview/questions", {
      headers: staffHeaders,
      data: {
        text: `${credentials.fixture_tag}: décrivez votre objectif académique.`,
        category: "SA-81 test synthétique",
        type: "réponse libre",
        score_weight: 1,
        is_active: true,
      },
    });
    expect(created.status()).toBe(201);
  }

  const criteriaResponse = await api.get("/api/interview/criteria?active=true", {
    headers: staffHeaders,
  });
  expect(criteriaResponse.status()).toBe(200);
  const criteria = (await criteriaResponse.json()) as Array<{ id: number }>;
  if (criteria.length === 0) {
    const created = await api.post("/api/interview/criteria", {
      headers: staffHeaders,
      data: {
        name: `${credentials.fixture_tag} — communication`,
        description: "Critère synthétique pour l’essai Playwright SA-81.",
        max_score: 10,
        is_active: true,
      },
    });
    expect(created.status()).toBe(201);
  }

  const starts = new Date(Date.now() + 4 * 24 * 60 * 60 * 1000);
  starts.setMinutes(0, 0, 0);
  const ends = new Date(starts.getTime() + 45 * 60 * 1000);
  slotLocation = `${credentials.fixture_tag} — salle de test`;
  const slotResponse = await api.post("/api/appointments/slots", {
    headers: staffHeaders,
    data: {
      starts_at: starts.toISOString(),
      ends_at: ends.toISOString(),
      location: slotLocation,
    },
  });
  expect(slotResponse.status()).toBe(201);
  slotId = (await slotResponse.json()).id;
});

test.afterAll(async () => {
  await api?.dispose();
});

test("candidate login, dashboard, and server logout use the test API", async ({ page }) => {
  const loginResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/auth/login") && response.request().method() === "POST",
  );
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  expect((await loginResponse).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Votre assistant intelligent" })).toBeVisible();

  const profile = page.waitForResponse(
    (response) => response.url().endsWith("/api/auth/me") && response.request().method() === "GET",
  );
  await page.reload();
  expect((await profile).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Votre assistant intelligent" })).toBeVisible();

  const logoutResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/auth/logout") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Déconnexion" }).click();
  expect((await logoutResponse).status()).toBe(200);
  await expect(page).toHaveURL(/\/login(?:\?.*)?$/);
});

test("candidate sees the seeded formation and published tariff", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/formations");
  await expect(page.getByText(`${credentials.fixture_tag} Licence informatique`).first()).toBeVisible();
  await page.goto("/candidate/tarifs");
  await expect(page.getByText(credentials.fixture_tag, { exact: true })).toBeVisible();
  await expect(page.getByText(/1\s?250,000\s?TND/)).toBeVisible();
});

test("candidate submits an orientation profile and receives catalogue results", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/orientation");
  await page.getByLabel("Diplôme obtenu ou préparé").fill("Baccalauréat synthétique");
  await page.getByLabel("Formation ou domaine souhaité").fill("informatique");
  const response = page.waitForResponse(
    (item) => item.url().endsWith("/api/orientation/recommendations") && item.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Obtenir mes recommandations" }).click();
  expect((await response).status()).toBe(200);
  await expect(page.getByText(`${credentials.fixture_tag} Licence informatique`).first()).toBeVisible();
});

test("candidate creates and persists a pre-registration draft", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/pre-registration");
  const newRequest = page.getByRole("button", { name: "Nouvelle demande" });
  if (await newRequest.isVisible().catch(() => false)) await newRequest.click();
  await page.getByLabel(/Formation \*/).selectOption(String(credentials.formation_id));
  await page.getByLabel("Prénom").fill("Candidat");
  await page.getByLabel("Nom", { exact: true }).fill("Synthétique SA-81");
  await page.getByLabel("Adresse e-mail").fill(credentials.candidate.email);
  await page.getByLabel("Téléphone").fill("00000000");
  await page.getByLabel("Nationalité").fill("Test");
  await page.getByLabel("Niveau d’étude").fill("Licence");
  await page.getByLabel("Établissement d’origine").fill("Établissement synthétique");

  const createResponse = page.waitForResponse(
    (response) => response.url().includes("/api/preinscriptions") && ["POST", "PATCH"].includes(response.request().method()),
  );
  await page.getByRole("button", { name: "Enregistrer le brouillon" }).click();
  expect([200, 201]).toContain((await createResponse).status());
  await expect(page.getByRole("status")).toContainText("Brouillon enregistré");

  const token = await apiLogin(api, credentials.candidate);
  const persisted = await api.get("/api/preinscriptions", {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(persisted.status()).toBe(200);
  expect((await persisted.json()).some((item: { programme_id: number }) => item.programme_id === credentials.formation_id)).toBe(true);
});

test("assistant companion browser test uses a deterministic test-only mock", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.route("**/api/companion/chat", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        conversation_id: "11111111-1111-4111-8111-111111111111",
        state: "collecting",
        reply: "Réponse déterministe de test SA-81.",
        collected_data: {},
        missing_fields: ["programme_id"],
        summary: null,
        confirmation_token: null,
        preinscription_id: null,
        available_slots: [],
        selected_slot: null,
        appointment_id: null,
        appointment: null,
        programme_name: null,
        programme_candidates: [],
      }),
    });
  });
  await page.goto("/candidate/pre-registration");
  await page.getByPlaceholder("Écrivez votre message...").fill("Aidez-moi à préparer mon dossier.");
  const mockResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/companion/chat") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Envoyer" }).click();
  expect((await mockResponse).status()).toBe(200);
  await expect(page.getByText("Réponse déterministe de test SA-81.")).toBeVisible();
});

test("candidate creates an equivalence dossier and uploads a synthetic document", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/equivalence");
  const institution = page.getByLabel("Établissement d’origine");
  if (!(await institution.isVisible().catch(() => false))) {
    await page.getByRole("button", { name: "Créer un dossier", exact: true }).click();
  }
  const institutionInput = page.getByLabel("Établissement d’origine");
  await expect(institutionInput).toBeVisible();
  await institutionInput.fill("Établissement synthétique SA-81");
  await page.getByLabel("Pays d’origine").fill("Tunisie");
  await page.getByLabel("Diplôme obtenu").fill("Diplôme synthétique");
  await page.getByLabel("Niveau d’études").fill("Licence");
  const createResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/equivalences") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Créer le dossier" }).click();
  const createdResponse = await createResponse;
  expect(createdResponse.status()).toBe(201);
  const dossier = await createdResponse.json();

  await page.getByLabel("Choisir un fichier").setInputFiles({
    name: "sa81-document-synthetique.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\n% SA-81 synthetic fixture, no personal data\n%%EOF\n"),
  });
  const uploadResponse = page.waitForResponse(
    (response) => response.url().includes(`/api/equivalences/${dossier.id}/documents`) && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Déposer" }).click();
  expect((await uploadResponse).status()).toBe(201);
  await expect(page.getByText("sa81-document-synthetique.pdf")).toBeVisible();

  const token = await apiLogin(api, credentials.candidate);
  const persisted = await api.get(`/api/equivalences/${dossier.id}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(persisted.status()).toBe(200);
});

test("candidate books a slot and sees the persisted appointment", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/appointments");
  const bookButton = page.getByRole("button", { name: "Réserver ce créneau" }).last();
  await expect(bookButton).toBeVisible();
  const bookResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/appointments") && response.request().method() === "POST",
  );
  await bookButton.click();
  await page.getByRole("button", { name: "Confirmer la réservation" }).click();
  expect((await bookResponse).status()).toBe(201);
  await expect(page.getByRole("heading", { name: "Réservation enregistrée" })).toBeVisible();

  const token = await apiLogin(api, credentials.candidate);
  const persisted = await api.get("/api/appointments", {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(persisted.status()).toBe(200);
  expect((await persisted.json()).some((item: { slot_id: number }) => item.slot_id === slotId)).toBe(true);
});

test("candidate completes an interview and responsable evaluates and opens the report", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/interview");
  const sessionResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/interview/session") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: /Commencer l'entretien/ }).click();
  const createdSession = await sessionResponse;
  expect(createdSession.status()).toBe(201);
  const sessionId = (await createdSession.json()).id as number;
  await expect(page.getByPlaceholder("Tapez votre réponse ici...")).toBeVisible();

  const answerResponse = page.waitForResponse(
    (response) => response.url().includes("/api/interview/session/") && response.url().endsWith("/answers"),
  );
  await page.getByPlaceholder("Tapez votre réponse ici...").fill("Réponse synthétique pour le test SA-81.");
  await page.getByRole("button", { name: "Répondre et continuer" }).click();
  expect((await answerResponse).status()).toBe(200);
  await expect(page).toHaveURL(/\/candidate\/interview\/complete$/);

  await page.goto("/candidate/interview/reports");
  await expect(page.getByText(/En attente d'évaluation/).first()).toBeVisible();
  await expect(page.locator(`a[href="/candidate/interview/reports/${sessionId}"]`)).toBeVisible();

  await page.getByRole("button", { name: "Déconnexion" }).click();
  await expect(page).toHaveURL(/\/login(?:\?.*)?$/);
  await loginInBrowser(page, credentials.responsable, /\/responsable\/dashboard$/);
  await page.goto("/responsable/evaluations");
  await expect(page.getByText(credentials.candidate.email).first()).toBeVisible();
  await page.locator(`a[href="/responsable/evaluations/${sessionId}"]`).click();
  await expect(page.getByRole("heading", { name: "Résumé" })).toBeVisible();
  const evaluationResponse = page.waitForResponse(
    (response) => response.url().includes("/api/interview/evaluations/session/") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Évaluer" }).click();
  expect((await evaluationResponse).status()).toBe(201);
  await expect(page).toHaveURL(/\/responsable\/reports\/\d+$/);

  const reportUrl = page.url();
  const reportDetail = page.waitForResponse(
    (response) => response.url().includes("/api/interview/reports/") && response.request().method() === "GET",
  );
  await page.goto(reportUrl);
  expect((await reportDetail).status()).toBe(200);
  await expect(page.getByText("Rapport de compétences")).toBeVisible();
});

test("candidate is redirected away from Responsable protected routes", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/responsable/evaluations");
  await expect(page).toHaveURL(/\/candidate\/dashboard$/);
});

test("responsable can open interview management", async ({ page }) => {
  await loginInBrowser(page, credentials.responsable, /\/responsable\/dashboard$/);
  await page.goto("/responsable/evaluations");
  await expect(page.getByRole("heading", { name: "Évaluations des entretiens" })).toBeVisible();
  await expect(page.getByText("Évaluations réalisées")).toBeVisible();
});
