import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, request, test } from "@playwright/test";

const credentialPath = path.resolve(process.cwd(), ".playwright-sa81-credentials.json");
const credentials = JSON.parse(readFileSync(credentialPath, "utf8")) as {
  fixture_tag: string;
  formation_id: number;
  responsable: { email: string; password: string };
};
const formationTitle = `${credentials.fixture_tag} Licence informatique`;

test.beforeAll(async () => {
  const api = await request.newContext({ baseURL: "http://localhost:8001" });
  try {
    const login = await api.post("/api/auth/login", {
      form: { username: credentials.responsable.email, password: credentials.responsable.password },
    });
    expect(login.status()).toBe(200);
    const token = (await login.json()).access_token as string;
    const headers = { Authorization: `Bearer ${token}` };

    const programsResponse = await api.get(
      `/api/programmes-pedagogiques?programme_id=${credentials.formation_id}&q=${encodeURIComponent(credentials.fixture_tag)}`,
    );
    expect(programsResponse.status()).toBe(200);
    const programs = (await programsResponse.json()) as Array<{ nom: string }>;
    if (!programs.some((item) => item.nom.includes(credentials.fixture_tag))) {
      const created = await api.post("/api/programmes-pedagogiques", {
        headers,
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

    const conditionsResponse = await api.get(
      `/api/conditions-admission?programme_id=${credentials.formation_id}&q=${encodeURIComponent(credentials.fixture_tag)}`,
    );
    expect(conditionsResponse.status()).toBe(200);
    const conditions = (await conditionsResponse.json()) as Array<{ description: string }>;
    if (!conditions.some((item) => item.description.includes(credentials.fixture_tag))) {
      const created = await api.post("/api/conditions-admission", {
        headers,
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
  } finally {
    await api.dispose();
  }
});

test("public catalogue loads a formation, opens its detail, and fits mobile width", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route(/localhost:8001\/api\/formations(?:\?.*)?$/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.continue();
  });
  const catalogueResponse = page.waitForResponse(
    (item) => item.url().includes("/api/formations?skip=0&limit=500") && item.request().method() === "GET",
  );
  await page.goto("/formations");
  await expect(page.getByRole("status")).toBeVisible();
  expect((await catalogueResponse).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Nos formations" })).toBeVisible();
  await expect(page.getByText(formationTitle, { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  const detailResponse = page.waitForResponse(
    (item) => item.url().includes("/api/formations/") && item.request().method() === "GET",
  );
  await page.getByRole("link", { name: "Voir la fiche" }).first().click();
  expect((await detailResponse).status()).toBe(200);
  await expect(page.getByRole("heading", { name: formationTitle })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Présentation" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Programme et matières" })).toBeVisible();
  await expect(page.getByText(`${credentials.fixture_tag} Programme Licence synthétique`)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Prérequis" })).toBeVisible();
  await expect(page.getByText(`${credentials.fixture_tag}: Baccalauréat requis pour le test.`)).toBeVisible();
  await expect(page.getByText("Paiement : Paiement synthétique en deux échéances")).toBeVisible();
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }

  await page.route(/localhost:8001\/tarifs(?:\?.*)?$/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.continue();
  });
  const tariffResponse = page.waitForResponse(
    (item) => item.url().endsWith("/tarifs") && item.request().method() === "GET",
  );
  await page.goto("/tarifs");
  await expect(page.getByRole("status")).toBeVisible();
  expect((await tariffResponse).status()).toBe(200);
  await expect(page.getByText(/1\s?250,000\s?TND/)).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Modalités de paiement" })).toBeVisible();
  await expect(page.getByText("Paiement synthétique en deux échéances")).toBeVisible();
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("catalogue presents empty and tariff-unavailable states", async ({ page }) => {
  await page.route(/localhost:8001\/api\/formations(?:\?.*)?$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.goto("/formations");
  await expect(page.getByText("Aucune formation n'est publiée pour le moment.", { exact: true })).toBeVisible();

  await page.route(/localhost:8001\/tarifs(?:\?.*)?$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.goto("/tarifs");
  await expect(page.getByText("Aucun tarif n'est publié pour le moment.", { exact: true })).toBeVisible();
});

test("catalogue reports an API failure and recovers through retry", async ({ page }) => {
  let attempts = 0;
  await page.route(/localhost:8001\/api\/formations(?:\?.*)?$/, async (route) => {
    attempts += 1;
    if (attempts === 1) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Indisponibilité synthétique" }),
      });
    } else {
      await route.continue();
    }
  });

  await page.goto("/formations");
  await expect(page.getByRole("alert").filter({ hasText: "Indisponibilité synthétique" }))
    .toContainText("Indisponibilité synthétique");
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.getByText(formationTitle, { exact: true })).toBeVisible();
});
