import { expect, test, type Page } from "@playwright/test";

// What editors click every day, in a real browser against the real API. Seeded by serve.py.
const EMAIL = "e2e@rig.test";
const PASSWORD = "test password 1";

async function signIn(page: Page) {
  await page.goto("/signin");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).last().click();
  await expect(page).toHaveURL(/\/desk$/);
}

async function storyId(page: Page, headline: string): Promise<string> {
  const desk = await (await page.request.get("/api/desk")).json();
  const p = desk.projects.find((x: { headline: string }) => x.headline === headline);
  expect(p, `seeded story "${headline}"`).toBeTruthy();
  return p.id;
}

test("the home page's code comes compressed and is kept; the page itself is checked every visit", async ({ page }) => {
  const home = await page.goto("/");
  expect(home!.headers()["cache-control"]).toBe("no-cache");      // a release shows at once
  const src = await page.locator("script[type=module]").first().getAttribute("src");
  const js = await page.request.get(src!, { headers: { "Accept-Encoding": "gzip" } });
  expect(js.headers()["content-encoding"]).toBe("gzip");            // ~600 KB -> ~200 KB
  expect(js.headers()["cache-control"]).toContain("immutable");     // named by content: kept for a year
  const img = await page.request.get("/landing/anchor.jpg", { headers: { "Accept-Encoding": "gzip" } });
  expect(img.headers()["content-encoding"]).toBeUndefined();        // images are already compressed
});

test("the home page shows before the desk answers, and the desk is fetched once", async ({ page }) => {
  let desk = 0;
  await page.route("**/api/desk", async (route) => { desk += 1; await new Promise((r) => setTimeout(r, 3000)); await route.continue(); });
  await page.goto("/");
  await expect(page.getByRole("link", { name: "RIG-Video home" })).toBeVisible({ timeout: 1500 });
  await page.waitForTimeout(3500);
  expect(desk).toBe(1);
});

test("signed out, the desk sends you to sign in", async ({ page }) => {
  await page.goto("/desk");
  await expect(page).toHaveURL(/\/signin$/);
});

test("a wrong password is refused with a message", async ({ page }) => {
  await page.goto("/signin");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in", exact: true }).last().click();
  await expect(page.getByRole("alert")).toContainText("don't match");
  await expect(page).toHaveURL(/\/signin$/);
});

test("the desk shows today's picks, stories and videos ready to post", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("heading", { name: /(Today's|Tonight's) picks/ })).toBeVisible();
  await expect(page.getByText("Floods hit Kathmandu valley")).toBeVisible();
  await expect(page.getByText("Missile strike on Kharkiv grid")).toBeVisible();
  await expect(page.getByRole("heading", { name: /Ready to post/ })).toBeVisible();
  await expect(page.getByText("Script stage story").first()).toBeVisible();
});

test("every story step opens", async ({ page }) => {
  await signIn(page);
  const script = await storyId(page, "Script stage story");
  await page.goto(`/story/${script}/script`);
  await expect(page.getByLabel("Beat 1 text")).toHaveValue("Beat 1 line.");
  const visuals = await storyId(page, "Visuals stage story");
  await page.goto(`/story/${visuals}/visuals`);
  await expect(page).toHaveURL(new RegExp(`/story/${visuals}/visuals$`));
  const review = await storyId(page, "Review stage story");
  await page.goto(`/story/${review}/review`);
  await expect(page).toHaveURL(new RegExp(`/story/${review}/review$`));
  await page.goto(`/story/${review}/render`);                      // not rendered yet: Render sends it back to Review
  await expect(page).toHaveURL(new RegExp(`/story/${review}/review$`));
});

test("a finished video opens on Render with Post, Remake and Discard", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Finished story to remake");
  await page.goto(`/story/${id}`);
  await expect(page).toHaveURL(new RegExp(`/story/${id}/render$`));
  await expect(page.getByRole("button", { name: "Remake" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Discard" })).toBeEnabled();
});

test("the Post card's title and description are editable, saved, and show all their text", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Finished story to remake");
  await page.goto(`/story/${id}/render`);
  const title = page.getByRole("textbox", { name: /^Title/ });
  const desc = page.getByRole("textbox", { name: "Description" });
  await title.fill("Edited title for the post");
  const long = Array.from({ length: 12 }, (_, i) => `Line ${i + 1} of the description.`).join("\n") + "\n\nRead the full story: https://democracynewslive.com/x";
  await desc.fill(long);
  await expect(page.getByText("Saved", { exact: true })).toBeVisible({ timeout: 10_000 });
  const fits = await desc.evaluate((t) => t.scrollHeight <= t.clientHeight + 2);
  expect(fits).toBe(true);                                         // the story link is never hidden below the fold
  await page.reload();
  await expect(page.getByRole("textbox", { name: /^Title/ })).toHaveValue("Edited title for the post");
  await expect(page.getByRole("textbox", { name: "Description" })).toHaveValue(long);
});

test("account ticks decide where a video goes; a public one stays ticked", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Finished story for account ticks");   // its own story: the Discard test runs alongside
  await page.goto(`/story/${id}/render`);
  const yt = page.getByRole("checkbox", { name: "Post this video to YouTube" });
  await expect(yt).toBeChecked();                                  // untouched: YouTube is ticked
  await yt.uncheck();
  await expect(page.getByRole("button", { name: "Tick an account to post" })).toBeDisabled();
  await page.waitForTimeout(800);
  await page.reload();
  await expect(page.getByRole("checkbox", { name: "Post this video to YouTube" })).not.toBeChecked();
  await page.getByRole("checkbox", { name: "Post this video to YouTube" }).check();
  await expect(page.getByRole("button", { name: /Post to YouTube/ })).toBeEnabled();
  const pub = await storyId(page, "Already public story");
  await page.goto(`/story/${pub}/render`);
  await expect(page.getByRole("checkbox", { name: "Post this video to YouTube" })).toBeDisabled();
});

test("a public video cannot be remade or discarded", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Already public story");
  await page.goto(`/story/${id}/render`);
  await expect(page.getByRole("button", { name: "Remake" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Discard" })).toBeDisabled();
});

test("Remake, open it to change: back to Review without its video", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Finished story to remake");
  await page.goto(`/story/${id}/render`);
  await page.getByRole("button", { name: "Remake" }).click();
  await expect(page.getByRole("dialog")).toContainText("Awaiting approval");
  await page.getByRole("button", { name: "Open it to change" }).click();
  await expect(page).toHaveURL(new RegExp(`/story/${id}/review$`));
  const p = (await (await page.request.get("/api/desk")).json()).projects.find((x: { id: string }) => x.id === id);
  expect(p.stage).toBe("review");
  expect(p.final).toBeUndefined();
});

test("Discard: the video leaves the desk and the library", async ({ page }) => {
  await signIn(page);
  const id = await storyId(page, "Finished story to discard");
  await page.goto(`/story/${id}/render`);
  await page.getByRole("button", { name: "Discard" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Discard" }).click();
  await expect(page).toHaveURL(/\/desk$/);
  const desk = async () => (await page.request.get("/api/desk")).json();   // the discard request lands just after
  await expect.poll(async () => (await desk()).projects.map((x: { id: string }) => x.id)).not.toContain(id);
  expect((await desk()).library.map((x: { id: string }) => x.id)).not.toContain(`lib-${id}`);
});

test("the library lists finished videos; a public one cannot be remade from there", async ({ page }) => {
  await signIn(page);
  await page.goto("/library");
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await page.getByText("Already public story").first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Remake" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "Discard" })).toBeDisabled();
});

test("add your own pick: it waits on the desk for the daily run, and can be removed", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Add your own" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Link or article text").fill("https://example.com/news/dam-burst-floods-libyan-town");
  await dialog.getByRole("button", { name: "Add to today's picks" }).click();
  const card = page.getByRole("article").filter({ hasText: "dam burst floods libyan town" });
  await expect(card).toBeVisible();
  await expect(card).toContainText("Yours");
  await expect(card).toContainText("Starts with the daily run");
  await card.getByRole("button", { name: "Remove" }).click();
  await expect(card).toHaveCount(0);
  const desk = await (await page.request.get("/api/desk")).json();
  expect(desk.picks.filter((p: { own?: boolean }) => p.own)).toHaveLength(0);
});

test("a too-short own pick is refused with a message", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Add your own" }).click();
  await page.getByRole("dialog").getByLabel("Link or article text").fill("Too short to be an article.");
  await page.getByRole("dialog").getByRole("button", { name: "Add to today's picks" }).click();
  await expect(page.getByText("That looks too short to be an article")).toBeVisible();   // the message, not the typed text
});

test("sign out ends the session", async ({ page }) => {
  await signIn(page);
  await page.request.post("/api/logout");
  expect((await page.request.get("/api/desk")).status()).toBe(401);
});
