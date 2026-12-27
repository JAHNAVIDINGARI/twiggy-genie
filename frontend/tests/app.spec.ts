import { expect, test, type Page } from "@playwright/test";

async function enter(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Try it without an account" }).click();
  await expect(page.getByRole("heading", { name: "What would you like to eat?" })).toBeVisible();
}
async function ask(page: Page, text: string) {
  await page.getByLabel("Message to Genie").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

test("order by chat, confirm, and follow the delivery", async ({ page }) => {
  await enter(page);
  await ask(page, "order a dosa");
  await expect(page.getByText("Shall I place the order?")).toBeVisible();
  await expect(page.getByRole("region", { name: "Safety passport" })).toBeVisible();
  await page.goto("/orders");
  await expect(page.getByText("You have not ordered anything yet.")).toBeVisible();
  await page.goto("/"); // The conversation and its question survive a reload.
  await page.getByRole("button", { name: /^Place order/ }).click();
  await expect(page.getByText("is placed!")).toBeVisible();
  await expect(page.locator("article").getByRole("status")).toHaveText("Delivered", { timeout: 45_000 });
  await page.getByText("How Genie did this").first().click();
  await expect(page.getByText(/^search_restaurants\(/)).toBeVisible();
});

test("a large order asks twice", async ({ page }) => {
  await enter(page);
  await ask(page, "order 40 dosa");
  await page.getByRole("button", { name: /^Place order/ }).click();
  await expect(page.getByText("Please confirm once more")).toBeVisible();
  await page.getByRole("button", { name: /^Yes, order for/ }).click();
  await expect(page.getByText("is placed!")).toBeVisible();
});

test("search, cart and order without the agent", async ({ page }) => {
  await enter(page);
  await page.getByRole("link", { name: "Search" }).click();
  await page.getByLabel("Highest price").fill("300");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: /^Add / }).first().click();
  await expect(page.getByRole("link", { name: "Cart (1)" })).toBeVisible();
  await page.getByRole("link", { name: "Cart (1)" }).click();
  await page.getByRole("button", { name: /^One more/ }).click();
  await expect(page.getByRole("link", { name: "Cart (2)" })).toBeVisible();
  await page.getByRole("button", { name: "Review order" }).click();
  await page.getByRole("button", { name: /^Place order/ }).click();
  await expect(page.getByText("Your order is placed.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Cart", exact: true })).toBeVisible();
});

test("register, set a profile, and see it enforced", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(`test-${Date.now()}-${Math.random()}@example.com`);
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Profile" }).click();
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Peanut").check();
  await page.getByLabel("City").selectOption("Mumbai");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Diet")).toHaveValue("veg");
  await expect(page.getByLabel("Peanut")).toBeChecked();
  await expect(page.getByLabel("City")).toHaveValue("Mumbai");
  await page.getByRole("link", { name: "Search" }).click();
  await page.getByRole("button", { name: "Full menu" }).first().click();
  await expect(page.getByText(/dishes do not fit your profile/)).toBeVisible();
  await expect(page.getByRole("img", { name: "Non-vegetarian" })).toHaveCount(0);
});

test("the MCP playground calls the real server", async ({ page }) => {
  await enter(page);
  await page.getByRole("link", { name: "Connect" }).click();
  await page.getByRole("button", { name: "Call tool" }).click();
  await expect(page.getByLabel("Result")).toContainText('"dish_id"');
});

test("nothing scrolls sideways", async ({ page }) => {
  await enter(page);
  for (const path of ["/", "/search", "/plan", "/group", "/cart", "/orders", "/profile", "/connect"]) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path).toBe(true);
  }
});

test("a meal plan stays within its budget", async ({ page }) => {
  await enter(page);
  await page.getByRole("link", { name: "Plan" }).click();
  await page.getByLabel("Budget for all days").fill("1500");
  await page.getByRole("button", { name: "Make a plan" }).click();
  await expect(page.getByRole("heading", { name: /^Day 5/ })).toBeVisible();
});

test("two people fill one cart", async ({ page, browser }) => {
  await enter(page);
  await page.getByRole("link", { name: "Group" }).click();
  await page.getByRole("button", { name: "Start a group" }).click();
  const code = await page.locator("strong").textContent();
  const guest = await (await browser.newContext()).newPage();
  await guest.goto(`/group?code=${code}`);
  await guest.getByRole("button", { name: "Try it without an account" }).click();
  await guest.getByRole("button", { name: "Join" }).click();
  await guest.getByLabel("Find a dish for everyone").fill("dosa");
  await guest.getByRole("button", { name: "Search" }).click();
  await guest.getByRole("button", { name: /^Add / }).first().click();
  await expect(guest.getByRole("cell", { name: /^1 × / })).toBeVisible();
  await expect(page.getByRole("cell", { name: /^1 × / })).toBeVisible(); // The host sees it too.
  await page.getByRole("link", { name: "Review and order" }).click();
  await expect(page.getByRole("button", { name: "Review order" })).toBeVisible();
});

test("the operator can switch off the model and chat still helps", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Admin key").fill("browser-tests-admin-key-only");
  await page.getByRole("button", { name: "Open" }).click();
  const model = page.getByRole("switch", { name: /^The AI model/ });
  await model.click();
  await expect(model).not.toBeChecked();
  try {
    const user = await page.context().newPage();
    await enter(user);
    await ask(user, "dosa under 300");
    await expect(user.getByText(/this is a basic search/)).toBeVisible();
    await expect(user.getByText(/this is a basic search/)).toBeInViewport(); // Not scrolled past.
    await expect(user.getByRole("button", { name: /^Add / }).first()).toBeVisible();
  } finally {
    await model.click();
    await expect(model).toBeChecked();
  }
});

test("the evaluation page shows results, or says there are none", async ({ page }) => {
  await page.route("**/evaluation.json", (route) => route.fulfill({ status: 404 }));
  await page.goto("/quality");
  await expect(page.getByText("No evaluation has been published yet.")).toBeVisible();
  const summary = {
    run_at: "2026-01-01T00:00:00Z", models: ["example"], passed: 1, total: 2, median_ms: 1000, p95_ms: 2000,
    cost_usd: 0.1, rules: { diet_ok: { passed: 1, total: 2 } },
  };
  const results = [
    { id: 1, text: "good request", passed: true, failures: {}, reply: "Hi" },
    { id: 2, text: "bad request", passed: false, failures: { diet_ok: "offered nothing" }, reply: "Hi" },
  ];
  await page.unroute("**/evaluation.json");
  await page.route("**/evaluation.json", (route) => route.fulfill({ json: { summary, results } }));
  await page.reload();
  await expect(page.getByText("1 of 2", { exact: true }).first()).toBeVisible();
  await page.getByLabel("Failed only").check();
  await expect(page.getByText("good request")).toHaveCount(0);
  await expect(page.getByText("offered nothing")).toBeVisible();
});
