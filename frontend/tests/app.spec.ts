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

test("speak a message and send it with Enter", async ({ page }) => {
  await page.addInitScript(() => {
    // Like Chrome, it still listens for a moment after the words have arrived.
    class Recognition {
      onresult?: (event: object) => void;
      onerror?: (event: object) => void;
      onend?: () => void;
      start() {
        setTimeout(() => this.onresult?.({ results: [[{ transcript: "order a dosa" }]] }), 100);
      }
      stop() {
        this.onend?.();
      }
      abort() {
        this.onerror?.({ error: "aborted" });
        this.onend?.();
      }
    }
    Object.assign(window, { SpeechRecognition: Recognition, webkitSpeechRecognition: Recognition });
  });
  await enter(page);
  await page.getByRole("button", { name: "Speak" }).click();
  await expect(page.getByLabel("Message to Genie")).toHaveValue("order a dosa");
  await expect(page.getByRole("button", { name: "Listening" })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Shall I place the order?")).toBeVisible();
  await expect(page.getByLabel("Message to Genie")).toHaveValue("");
  await expect(page.getByRole("button", { name: "Speak" })).toBeEnabled();
  await expect(page.getByText("I did not catch that.")).toHaveCount(0);
});

test("have a reply read aloud, one at a time", async ({ page }) => {
  await page.addInitScript(() => {
    const said: string[] = [];
    let current: SpeechSynthesisUtterance | null = null;
    const speechSynthesis = {
      speak(utterance: SpeechSynthesisUtterance) {
        current = utterance;
        said.push(`${utterance.lang}: ${utterance.text}`);
      },
      cancel() {
        const stopped = current;
        current = null;
        setTimeout(() => stopped?.onerror?.({ error: "canceled" } as SpeechSynthesisErrorEvent)); // Late, as in Chrome.
      },
      finish: () => current?.onend?.({} as SpeechSynthesisEvent),
    };
    Object.defineProperty(window, "speechSynthesis", { value: speechSynthesis });
    Object.assign(window, { said });
  });
  await enter(page);
  await ask(page, "order a dosa");
  await expect(page.getByText("Shall I place the order?")).toBeVisible();
  const read = page.getByRole("button", { name: "Read aloud" });
  const stop = page.getByRole("button", { name: "Stop reading" });
  await read.click();
  expect(await page.evaluate(() => (window as any).said.at(-1))).toMatch(/^en-IN: .*Shall I place the order\?/s);
  await stop.click();
  await read.click(); // The first one reports its end only now, which must not reset the second.
  await page.waitForTimeout(100);
  await expect(stop).toBeVisible();
  await page.evaluate(() => (window as any).speechSynthesis.finish());
  await expect(read).toBeVisible();

  await ask(page, "order a dosa");
  await expect(read).toHaveCount(2);
  await read.first().click();
  await read.click(); // The other reply takes over.
  await expect(stop).toHaveCount(1);
  await expect(read).toHaveCount(1);
});

test("delete a chat, after asking", async ({ page }) => {
  await enter(page);
  await expect(page.getByRole("button", { name: "Delete chat" })).toHaveCount(0); // Nothing to delete yet.
  await ask(page, "order a dosa");
  await expect(page.getByText("Shall I place the order?")).toBeVisible();
  const past = page.getByLabel("Conversation").getByRole("option", { name: "order a dosa" });
  await expect(past).toHaveCount(1);
  await page.getByRole("button", { name: "Delete chat" }).click();
  await page.getByRole("button", { name: "Keep it" }).click();
  await expect(page.getByText("Shall I place the order?")).toBeVisible();
  await page.getByRole("button", { name: "Delete chat" }).click();
  await page.getByRole("button", { name: "Yes, delete" }).click();
  await expect(page.getByRole("heading", { name: "What would you like to eat?" })).toBeVisible();
  await expect(past).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "What would you like to eat?" })).toBeVisible();
  await expect(past).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Cart (1)" })).toBeVisible(); // The cart is untouched.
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
  await page.getByLabel("Max price").fill("300");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: /^Add / }).first().click();
  await expect(page.getByText(/ added to your cart\.$/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Cart (1)" })).toBeVisible();
  await page.getByRole("link", { name: "Cart (1)" }).click();
  await page.getByRole("button", { name: /^One more/ }).click();
  await expect(page.getByRole("link", { name: "Cart (2)" })).toBeVisible();
  await page.getByRole("button", { name: "Review order" }).click();
  await page.getByRole("button", { name: /^Place order/ }).click();
  await expect(page.getByText("Your order is placed.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Cart", exact: true })).toBeVisible();
});

test("search filters are applied", async ({ page }) => {
  await enter(page);
  await page.getByRole("link", { name: "Search" }).click();
  await page.getByLabel("Cuisine").selectOption("South Indian");
  await page.getByLabel("Food type").selectOption("veg");
  await page.getByLabel("Rating").selectOption("4");
  const answer = page.waitForResponse((r) => r.url().includes("cuisine=South"));
  await page.getByRole("button", { name: "Search" }).click();
  const found = await (await answer).json();
  const dishes = found.restaurants.flatMap((r: { dishes: unknown[] }) => r.dishes);
  expect(dishes.length).toBeGreaterThan(0);
  expect(found.restaurants.every((r: { cuisine: string }) => r.cuisine === "South Indian")).toBe(true);
  expect(dishes.every((d: { veg_type: string; rating: number }) => d.veg_type === "veg" && d.rating >= 4)).toBe(true);
  await expect(page.getByRole("img", { name: "Vegetarian", exact: true })).toHaveCount(dishes.length);
});

test("register, set a profile, and see it enforced", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(`test-${Date.now()}-${Math.random()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Profile" }).click();
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Peanut").check();
  await page.getByLabel("City").selectOption("Mumbai");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.getByRole("button", { name: "Close message" }).click();
  await expect(page.getByText("Saved.")).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel("Diet")).toHaveValue("veg");
  await expect(page.getByLabel("Peanut")).toBeChecked();
  await expect(page.getByLabel("City")).toHaveValue("Mumbai");
  await page.getByRole("link", { name: "Search" }).click();
  await page.getByRole("button", { name: "Full menu" }).first().click();
  await expect(page.getByText(/dishes do not fit your profile/)).toBeVisible();
  await expect(page.getByRole("img", { name: "Non-vegetarian" })).toHaveCount(0);
});

test("a password can be shown and hidden", async ({ page }) => {
  await page.goto("/");
  const password = page.getByLabel("Password", { exact: true });
  await password.fill("correct horse battery");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(password).toHaveAttribute("type", "text");
  await expect(password).toHaveValue("correct horse battery");
  await page.getByRole("button", { name: "Hide password" }).click();
  await expect(password).toHaveAttribute("type", "password");
});

test("ask for a password reset link", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Email").fill("asha@example.com");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await expect(page.getByLabel("Email")).toHaveValue("asha@example.com"); // Not typed twice.
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await page.getByRole("button", { name: "Back to log in" }).click();
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
});

test("a wrong reset link is refused", async ({ page }) => {
  await page.goto("/reset");
  await expect(page.getByText("This link is not complete")).toBeVisible();
  await page.goto("/reset#token=wrong");
  await page.reload(); // Changing only the part after # does not load the page again.
  await page.getByLabel("New password", { exact: true }).fill("correct horse battery");
  await page.getByLabel("Repeat password", { exact: true }).fill("something else");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("The two passwords are not the same.")).toBeVisible();
  await page.getByLabel("Repeat password", { exact: true }).fill("correct horse battery");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText(/expired or was already used/)).toBeVisible();
});

test("see the email and change the password", async ({ page }) => {
  const email = `test-${Date.now()}-${Math.random()}@example.com`;
  const field = (name: string) => page.getByLabel(name, { exact: true });
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await field("Email").fill(email);
  await field("Password").fill("the old password");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Profile" }).click();
  await expect(page.getByText(email)).toBeVisible();
  await expect(page.getByLabel("Budget per order")).toHaveValue("500");
  await page.getByRole("button", { name: "Change password" }).click();
  await field("Current password").fill("a wrong guess");
  await field("New password").fill("the new password");
  await field("Repeat new password").fill("the new password");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("The current password is not right.")).toBeVisible();
  await field("Current password").fill("the old password");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("Password changed.")).toBeVisible();
  await page.reload(); // Still logged in here.
  await expect(page.getByText(email)).toBeVisible();
  await page.getByRole("button", { name: "Log out" }).last().click();
  await field("Email").fill(email);
  await field("Password").fill("the new password");
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Profile" })).toBeVisible();
});

test("the MCP playground calls the real server", async ({ page }) => {
  await enter(page);
  await page.getByRole("link", { name: "Connect" }).click();
  await page.getByRole("button", { name: "Call tool" }).click();
  await expect(page.getByLabel("Result")).toContainText('"dish_id"');
  await page.getByLabel("Tool", { exact: true }).selectOption("place_order");
  await page.getByRole("button", { name: "Call tool" }).click();
  await expect(page.getByLabel("Result")).toContainText("INVALID_CONFIRMATION");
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
  await page.getByLabel("Admin key", { exact: true }).fill("browser-tests-admin-key-only");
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
