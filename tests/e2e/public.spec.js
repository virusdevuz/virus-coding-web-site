// @ts-check
const { test, expect } = require("@playwright/test");

test.describe("Virus-Coding public E2E smoke", () => {
  test("home, catalog, course detail, lesson and fullstack roadmap render", async ({
    page,
  }) => {
    const pageErrors = [];
    page.on("pageerror", (error) => pageErrors.push(String(error)));

    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("lang", "uz");
    await expect(page.locator("h1").first()).toBeVisible();

    await page.goto("/courses/");
    const firstCourse = page.locator(".course-card h3 a").first();
    await expect(firstCourse).toBeVisible();
    const courseTitle = (await firstCourse.innerText()).trim();
    await firstCourse.click();
    await expect(page.locator("h1").first()).toContainText(courseTitle);

    const firstLesson = page.locator(".lesson-nav-item a").first();
    await expect(firstLesson).toBeVisible();
    await firstLesson.click();
    await expect(page.locator(".lesson-content h1").first()).toBeVisible();
    await expect(page.locator(".breadcrumbs")).toContainText(courseTitle);

    await page.goto("/roadmaps/fullstack/");
    await expect(page.getByRole("heading", { name: "Full Stack Roadmap" })).toBeVisible();
    await expect(page.locator(".roadmap-course").first()).toBeVisible();

    await page.goto("/search/?q=Python");
    await expect(page.locator("main")).toBeVisible();
    expect(pageErrors).toEqual([]);
  });

  test("language switcher persists English across reloads and pages", async ({
    page,
  }) => {
    await page.goto("/");
    await page.locator("#language-switcher").selectOption("en");
    await page.waitForLoadState("load");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("nav").first()).toContainText("Courses");

    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");

    await page.goto("/courses/");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator(".course-card").first()).toBeVisible();

    await page.locator("#language-switcher").selectOption("ru");
    await page.waitForLoadState("load");
    await expect(page.locator("html")).toHaveAttribute("lang", "ru");
    await expect(page.locator("nav").first()).toContainText("Курсы");
  });

  test("help, legal and auth pages are reachable", async ({ page }) => {
    for (const path of ["/help/", "/about/", "/privacy/", "/terms/", "/auth/login/"]) {
      const response = await page.goto(path, { waitUntil: "domcontentloaded" });
      if (response) {
        expect(response.status(), path).toBeLessThan(400);
      }
      await expect(page.locator("main")).toBeVisible();
    }
  });
});
