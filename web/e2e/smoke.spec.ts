import { expect, test, type Page } from "@playwright/test";

const ROUTES = [
  ["/", "La fracture numérique en un coup d'œil"],
  ["/commune/11510323", "Ma commune · Tamorot"],
  ["/profils", "4 visages de la fracture"],
  ["/zones", "Où la vulnérabilité se concentre"],
  ["/simulateur", "Où ouvrir les centres de proximité ?"],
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
  await expect(page.getByRole("heading", { level: 1, name: /coup d'œil/ })).toBeVisible();
});

test("« Voir en tableau » lists the 146 communes and scrolls", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Voir en tableau" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("row")).toHaveCount(147);
  const box = (await dialog.boundingBox())!;
  await page.mouse.move(box.x + 100, box.y + 300);
  await page.mouse.wheel(0, 1200);
  await expect.poll(() => dialog.evaluate((e) => e.scrollTop)).toBeGreaterThan(0);
});
