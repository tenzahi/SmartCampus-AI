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

function syntheticPdf(): Buffer {
  const content = "BT /F1 12 Tf 50 150 Td (Synthetic SA81 test document) Tj ET\n";
  const objects = [
    "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>\nendobj\n",
    `4 0 obj\n<< /Length ${Buffer.byteLength(content, "ascii")} >>\nstream\n${content}endstream\nendobj\n`,
    "5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
  ];
  let document = "%PDF-1.4\n";
  const offsets = [0];
  for (const object of objects) {
    offsets.push(Buffer.byteLength(document, "ascii"));
    document += object;
  }
  const xrefOffset = Buffer.byteLength(document, "ascii");
  document += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) {
    document += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  document += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return Buffer.from(document, "ascii");
}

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
  const accessLink = page.getByRole("link", { name: "Accéder à mon espace" });
  if (await accessLink.isVisible().catch(() => false)) await accessLink.click();
  await expect(page).toHaveURL(expectedPath);
}

test.beforeAll(async () => {
  api = await request.newContext({ baseURL: API_URL });
  const health = await api.get("/health/db");
  expect(health.status()).toBe(200);
  expect(await health.json()).toEqual({ database: "ok" });

  responsableToken = await apiLogin(api, credentials.responsable);
  const staffHeaders = { Authorization: `Bearer ${responsableToken}` };

  const academicPrograms = await api.get(
    `/api/programmes-pedagogiques?programme_id=${credentials.formation_id}&q=${encodeURIComponent(credentials.fixture_tag)}`,
  );
  expect(academicPrograms.status()).toBe(200);
  const programs = (await academicPrograms.json()) as Array<{ id: number; nom: string }>;
  if (!programs.some((item) => item.nom.includes(credentials.fixture_tag))) {
    const created = await api.post("/api/programmes-pedagogiques", {
      headers: staffHeaders,
      data: {
        programme_id: credentials.formation_id,
        nom: `${credentials.fixture_tag} Programme Licence synthétique`,
        annee_academique: "2026-2027",
        niveau_etude: "Licence",
        description: "Programme pédagogique fictif réservé aux tests SA-81.",
        actif: true,
      },
    });
    expect(created.status()).toBe(201);
  }

  const admissionConditions = await api.get(
    `/api/conditions-admission?programme_id=${credentials.formation_id}&q=${encodeURIComponent(credentials.fixture_tag)}`,
  );
  expect(admissionConditions.status()).toBe(200);
  const conditions = (await admissionConditions.json()) as Array<{ id: number; description: string }>;
  if (!conditions.some((item) => item.description.includes(credentials.fixture_tag))) {
    const created = await api.post("/api/conditions-admission", {
      headers: staffHeaders,
      data: {
        programme_id: credentials.formation_id,
        type_condition: "diplome",
        description: `${credentials.fixture_tag}: Baccalauréat requis pour le test.`,
        valeur: "Baccalauréat",
        obligatoire: true,
        actif: true,
        statut_publication: "publie",
      },
    });
    expect(created.status()).toBe(201);
  }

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
  slotLocation = `${credentials.fixture_tag}-${Date.now()} — salle de test`;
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
  await page.getByLabel("Spécialité").fill("Informatique");
  await page.getByLabel("Niveau d'études").selectOption("Licence (Bac+3)");
  await page.getByLabel("Établissement d'origine").fill("Établissement synthétique");
  await page.getByLabel("Compétences ou expériences pertinentes").fill("Programmation et analyse");
  await page.getByLabel("Objectifs académiques").fill("Réussir une licence en informatique");
  await page.getByLabel("Objectifs professionnels").fill("Devenir développeur");
  await page.getByLabel("Formation ou domaine souhaité").fill("informatique");
  const response = page.waitForResponse(
    (item) => item.url().endsWith("/api/orientation/recommendations") && item.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Obtenir mes recommandations" }).click();
  expect((await response).status()).toBe(200);
  await expect(page.getByText(`${credentials.fixture_tag} Licence informatique`).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pourquoi cette formation" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Prérequis et conditions publiés" })).toBeVisible();
  const recommendationCard = page.getByTestId("orientation-results").locator("ol > li").first();
  await expect(
    recommendationCard
      .locator("h4", { hasText: "Pourquoi cette formation" })
      .locator("xpath=./following-sibling::ul[1]/li")
      .first(),
  ).toBeVisible();
});

test("candidate creates and persists a pre-registration draft", async ({ page }) => {
  await loginInBrowser(page, credentials.candidate, /\/candidate\/dashboard$/);
  await page.goto("/candidate/pre-registration");
  await expect(page.getByText("Chargement de votre préinscription…").first()).toBeHidden();
  const formation = page.getByLabel(/Formation \*/);
  if (await formation.isDisabled()) {
    const requestList = page.locator("section").filter({ has: page.getByLabel("Mes demandes") }).first();
    await requestList.getByRole("button", { name: "Nouvelle demande", exact: true }).click();
    await expect(page.getByRole("status")).toContainText("Nouvelle demande : choisissez une formation");
  }
  await expect(formation).toBeEnabled();
  await formation.selectOption(String(credentials.formation_id));
  const startYear = 2100 + (Date.now() % 7000);
  const academicYear = `${startYear}-${startYear + 1}`;
  await page.getByLabel("Année académique *").fill(academicYear);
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
  const saved = (await persisted.json()).find(
    (item: { programme_id: number; academic_year: string; status: string }) =>
      item.programme_id === credentials.formation_id && item.academic_year === academicYear,
  );
  expect(saved?.status).toBe("draft");

  await page.getByRole("button", { name: "Vérifier avant soumission" }).click();
  await expect(page.getByRole("heading", { name: "Récapitulatif avant soumission" })).toBeVisible();
  const submitResponse = page.waitForResponse(
    (response) => /\/api\/preinscriptions\/\d+\/submit$/.test(response.url()) && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Confirmer la soumission" }).click();
  expect((await submitResponse).status()).toBe(200);
  await expect(page.getByRole("region", { name: "Confirmation de soumission" })).toContainText("Soumise");

  const afterSubmit = await api.get("/api/preinscriptions", {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(afterSubmit.status()).toBe(200);
  expect(
    (await afterSubmit.json()).some(
      (item: { programme_id: number; academic_year: string; status: string }) =>
        item.programme_id === credentials.formation_id && item.academic_year === academicYear && item.status === "submitted",
    ),
  ).toBe(true);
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
  const requestsResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/equivalences") && response.request().method() === "GET",
  );
  await page.goto("/candidate/equivalence");
  expect((await requestsResponse).status()).toBe(200);
  await page.getByRole("button", { name: "Créer un dossier", exact: true }).click();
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
    buffer: syntheticPdf(),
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
  const appointments = (await persisted.json()) as Array<{ id: number; slot_id: number }>;
  const appointment = appointments.find((item) => item.slot_id === slotId);
  expect(appointment).toBeTruthy();

  const duplicateBooking = await api.post("/api/appointments", {
    headers: { Authorization: `Bearer ${token}` },
    data: { slot_id: slotId, notes: "Deuxième réservation synthétique interdite." },
  });
  expect(duplicateBooking.status()).toBe(409);

  const cancellation = await api.post(`/api/appointments/${appointment!.id}/cancel`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(cancellation.status()).toBe(200);
  expect((await cancellation.json()).status).toBe("cancelled");

  await page.reload();
  await expect(page.getByText(slotLocation, { exact: true }).first()).toBeVisible();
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
