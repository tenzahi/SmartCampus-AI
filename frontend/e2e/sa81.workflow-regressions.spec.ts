import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const API_URL = "http://localhost:8001";
const credentials = JSON.parse(
  readFileSync(path.resolve(process.cwd(), ".playwright-sa81-credentials.json"), "utf8"),
) as {
  candidate: { email: string; password: string; user_id: number };
  formation_id: number;
};

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder("nom@exemple.tn").fill(credentials.candidate.email);
  await page.getByPlaceholder("••••••••").fill(credentials.candidate.password);
  const response = page.waitForResponse(
    (item) => item.url().endsWith("/api/auth/login") && item.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Se connecter" }).click();
  expect((await response).status()).toBe(200);
  const accessLink = page.getByRole("link", { name: "Accéder à mon espace" });
  if (await accessLink.isVisible().catch(() => false)) await accessLink.click();
  await expect(page).toHaveURL(/\/candidate\/dashboard$/);
}

async function openMockedCandidateChat(page: Page) {
  await login(page);
  await page.evaluate((candidateId) => {
    localStorage.setItem(
      `candidate_claimed_session_${candidateId}`,
      JSON.stringify({
        sessionId: "synthetic-sa81-chat-session",
        guestToken: "synthetic-sa81-guest-token",
        candidateId,
      }),
    );
  }, credentials.candidate.user_id);
  await page.goto("/candidate/chat");
  await expect(page.getByText("Session active", { exact: true })).toBeVisible();
}

function mockConversationDetail(page: Page) {
  return page.route(`${API_URL}/api/conversations/synthetic-sa81-conversation`, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "synthetic-sa81-conversation",
        title: "Conversation de test SA-81",
        messages: [
          { id: 1, role: "user", content: "Quelles formations sont possibles ?", created_at: new Date().toISOString() },
          {
            id: 2,
            role: "assistant",
            content: "Réponse UI déterministe; intégration LLM non testée.",
            created_at: new Date().toISOString(),
            sources: [
              {
                numero: 1,
                document: "catalogue-synthetique.pdf",
                page: 2,
                etablissement: "SmartCampus test",
                programme: "Formation synthétique",
                score: 0.9,
                extrait: "Extrait synthétique réservé au test de rendu.",
              },
            ],
            clarification_questions: ["Quel niveau d’étude recherchez-vous ?"],
            degraded: false,
          },
        ],
      }),
    }),
  );
}

test("candidate chat shows loading, source, clarification, and retries a network failure", async ({ page }) => {
  await openMockedCandidateChat(page);
  let attempts = 0;
  await page.route(`${API_URL}/api/chat`, async (route) => {
    attempts += 1;
    if (attempts === 1) {
      await route.abort("failed");
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        conversation_id: "synthetic-sa81-conversation",
        answer: "Réponse UI déterministe; intégration LLM non testée.",
        sources: [],
        rag_used: false,
        needs_clarification: true,
        clarification_questions: ["Quel niveau d’étude recherchez-vous ?"],
        degraded: false,
      }),
    });
  });
  await mockConversationDetail(page);

  const input = page.getByLabel("Votre message");
  await input.fill("Quelles formations sont possibles ?");
  await page.getByRole("button", { name: "Envoyer le message" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Impossible de contacter" })).toBeVisible();
  await expect(input).toHaveValue("Quelles formations sont possibles ?");

  const retry = page.waitForResponse(
    (response) => response.url().endsWith("/api/chat") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.getByText("SmartCampus AI prépare une réponse")).toBeVisible();
  expect((await retry).status()).toBe(200);
  await expect(page.getByText("catalogue-synthetique.pdf")).toBeVisible();
  await expect(page.getByText("Quel niveau d’étude recherchez-vous ?")).toBeVisible();
  await page.getByRole("button", { name: "Répondre" }).click();
  await expect(input).toHaveValue("À la question « Quel niveau d’étude recherchez-vous ? » : ");
  expect(attempts).toBe(2);
});

test("candidate chat rejects blank text and enforces its 4000-character UI limit", async ({ page }) => {
  await openMockedCandidateChat(page);
  const chatRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/chat")) chatRequests.push(request.method());
  });
  const input = page.getByLabel("Votre message");
  const send = page.getByRole("button", { name: "Envoyer le message" });
  await expect(send).toBeDisabled();
  await input.fill("x".repeat(4200));
  await expect(input).toHaveValue("x".repeat(4000));
  await expect(page.getByText("4000/4000", { exact: true })).toBeVisible();
  expect(chatRequests).toEqual([]);
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("pre-registration refuses incomplete data before sending a write request", async ({ page }) => {
  await login(page);
  let writeRequests = 0;
  page.on("request", (request) => {
    if (request.url().includes("/api/preinscriptions") && ["POST", "PATCH"].includes(request.method())) {
      writeRequests += 1;
    }
  });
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
  await page.getByLabel("Prénom").fill("");
  await page.getByLabel("Nom", { exact: true }).fill("");
  await page.getByLabel("Adresse e-mail").fill("");
  await page.getByLabel("Téléphone").fill("");
  await page.getByLabel("Nationalité").fill("");
  await page.getByLabel("Niveau d’étude").fill("");
  await page.getByLabel("Établissement d’origine").fill("");
  await page.getByRole("button", { name: "Vérifier avant soumission" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Informations obligatoires manquantes" })).toBeVisible();
  expect(writeRequests).toBe(0);
});
