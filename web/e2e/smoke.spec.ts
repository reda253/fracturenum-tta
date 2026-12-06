import { expect, test, type Page } from "@playwright/test";

const ROUTES = [
  ["/", "La fracture numérique, en bref"],
  ["/commune/11510323", "Ma commune · Tamorot"],
  ["/profils", "Les 4 types de communes"],
  ["/zones", "Où la fragilité se concentre"],
  ["/simulateur", "Où ouvrir des centres de proximité ?"],
  ["/methode", "Méthode et données"],
] as const;

/** Console errors, ignoring the terrain tiles we block on purpose. */
function trackErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && !/elevation-tiles|Failed to load resource|AJAXError|ERR_FAILED/.test(m.text()))
      errors.push(m.text());
  });
  return errors;
}

test.beforeEach(async ({ page }) => {
  await page.route("**/elevation-tiles-prod/**", (r) => r.abort());
  // skip the intro except in the test that checks it
  await page.addInitScript(() => {
    if (!location.search.includes("intro")) sessionStorage.setItem("fracturenum-intro-seen", "1");
  });
});

for (const [path, title] of ROUTES) {
  test(`${path} renders without console errors`, async ({ page }) => {
    const errors = trackErrors(page);
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await page.waitForTimeout(800);
    expect(errors).toEqual([]);
  });
}

test("the cost card shows the price of 10 centres and the saving, and switches building type", async ({ page }) => {
  await page.goto("/simulateur");
  const card = page.getByRole("region", { name: "Combien ça coûte ?" });
  await expect(card.getByText(/^19,6 à 30$/)).toBeVisible({ timeout: 10_000 });
  await expect(card.getByText("millions de dirhams pour ouvrir 10 centres")).toBeVisible();
  await expect(card.getByText(/besoin de 16 centres .* 6 de plus/)).toBeVisible();
  await card.getByRole("radio", { name: "Bâtiment existant" }).click();
  await expect(page).toHaveURL(/c=existing/);
  await expect(card.getByText(/^975\s700$/)).toBeVisible();
});

test("moving the N slider changes the big number", async ({ page }) => {
  await page.goto("/simulateur");
  const big = page.getByText(/habitants à moins de 15 min/).locator("xpath=preceding-sibling::*[1]");
  await expect(big).toHaveText("2 762 600", { timeout: 10_000 });
  const slider = page.getByRole("slider", { name: "Nombre de centres" });
  await slider.focus();
  await page.keyboard.press("PageUp");
  await expect(slider).toHaveAttribute("aria-valuenow", "15");
  await expect(page).toHaveURL(/n=15/);
  await expect(big).not.toHaveText("2 762 600");
});

test("searching « Tamorot » opens its card", async ({ page }) => {
  await page.goto("/commune");
  await page.getByRole("combobox").fill("tamorot");
  await page.getByRole("option", { name: /Tamorot/ }).click();
  await expect(page).toHaveURL(/\/commune\/11510323$/);
  await expect(page.getByRole("article", { name: /Tamorot/ })).toBeVisible();
});

test("the intro is skipped by « Passer »", async ({ page }) => {
  await page.goto("/?intro=1");
  const skip = page.getByRole("button", { name: "Passer" });
  await expect(skip).toBeVisible();
  await skip.click();
  await expect(skip).toBeHidden();
  await expect(page.getByRole("heading", { level: 1, name: /en bref/ })).toBeVisible();
});

test("« Voir la liste » lists the 146 communes and scrolls", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Voir la liste" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("row")).toHaveCount(147);
  const box = (await dialog.boundingBox())!;
  await page.mouse.move(box.x + 100, box.y + 300);
  await page.mouse.wheel(0, 1200);
  await expect.poll(() => dialog.evaluate((e) => e.scrollTop)).toBeGreaterThan(0);
});

test("« Score affiché » recolours by sector and re-ranks the top 10", async ({ page }) => {
  await page.goto("/");
  const top = page.getByRole("heading", { name: /Les 10 communes les plus fragiles/ });
  await expect(top).toHaveText("Les 10 communes les plus fragiles");
  await page.getByRole("radiogroup", { name: "Score affiché" }).getByRole("radio", { name: "Réseau" }).click();
  await expect(page).toHaveURL(/score=A/);
  await expect(top).toHaveText("Les 10 communes les plus fragiles · Réseau");
  await expect(page.getByText("Réseau (score sur 100)")).toBeVisible();
  await page.getByRole("radio", { name: "Global" }).click();
  await expect(page).not.toHaveURL(/score=/);
});

test("the ranking table sorts by sector: Martil is last on isolation", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Voir la liste" }).click();
  const table = page.getByTestId("ranking-table");
  await table.getByRole("button", { name: "Isolement" }).click();
  const last = table.getByRole("row").last();
  await expect(last).toContainText("Martil");
  await expect(last.getByRole("cell").first()).toHaveText("146");
});

test("Martil compared with Tanger explains the gap", async ({ page }) => {
  await page.goto("/commune/15730103?vs=1511010");
  await expect(page.getByTestId("score-breakdown")).toContainText("(23 + 11 + 22 + 1) / 4 = 14,2");
  const gap = page.getByTestId("compare-gap");
  await expect(gap).toContainText("Martil est moins fragile que Tanger");
  await expect(gap).toContainText("grâce à : réseau et isolement");
  await page.getByRole("button", { name: "Retirer la comparaison" }).click();
  await expect(page).not.toHaveURL(/vs=/);
  await expect(gap).toBeHidden();
});

test("a sector opens to show its indicators, and the Méthode page shows the pyramid", async ({ page }) => {
  await page.goto("/commune/15730103");
  const box = page.getByTestId("score-breakdown");
  await box.getByRole("button", { name: "Voir le détail : Réseau" }).click();
  await expect(box).toContainText("Débit de l'Internet mobile");
  await expect(box).toContainText("Moyenne de 5 chiffres");
  await page.goto("/methode");
  await page.getByRole("button", { name: "Le score en 4 parties" }).click();
  const pyramid = page.getByTestId("pyramid");
  await expect(pyramid).toContainText("21 chiffres");
  await expect(pyramid).toContainText("(87 + 83 + 84 + 69) / 4 = 80,5");
});
