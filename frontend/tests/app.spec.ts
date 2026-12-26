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
  for (const path of ["/", "/search", "/cart", "/orders", "/profile", "/connect"]) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path).toBe(true);
  }
});
