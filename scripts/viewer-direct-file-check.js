// Run this Playwright CLI function on demo/Founding-Lines-V1.html opened from a file: address.
// It loads each authored recording, seeks, plays, opens one recorded seat view and collects
// console and page errors. It runs no model and contacts no server.
async (page) => {
  const output = "output/viewer-check";
  const expectedTurns = [36, 23, 22];
  const consoleErrors = [];
  const pageErrors = [];
  page.on("console", message => { if (message.type() === "error") consoleErrors.push(message.text()); });
  page.on("pageerror", error => pageErrors.push(String(error)));

  function need(condition, label) {
    if (!condition) throw new Error(label);
  }
  const seekValue = () => page.evaluate(() => Number(document.getElementById("seek").value));

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.reload();
  need(page.url().startsWith("file:"), "Open the viewer from a file: address");
  need(await page.locator("#run option").count() === expectedTurns.length, "Expected three recordings");

  const recordings = [];
  for (let index = 0; index < expectedTurns.length; index += 1) {
    await page.selectOption("#run", { index });
    const title = await page.locator("#run option").nth(index).innerText();
    const turns = Number(await page.locator("#seek").getAttribute("max"));
    need(turns === expectedTurns[index], `${title}: expected ${expectedTurns[index]} turns, saw ${turns}`);
    need(await seekValue() === 1, `${title}: recording did not open at turn 1`);
    const seatLabel = await page.locator("#seat-view option").first().innerText();
    need(seatLabel === "Recorded seat view…", `${title}: unexpected seat view label ${seatLabel}`);

    const middle = Math.floor(turns / 2);
    await page.evaluate(value => {
      const seek = document.getElementById("seek");
      seek.value = String(value);
      seek.dispatchEvent(new Event("input", { bubbles: true }));
    }, middle);
    need(await seekValue() === middle, `${title}: seeking to turn ${middle} failed`);
    if (index === 0) await page.screenshot({ path: `${output}/whole-world.png` });

    await page.click("#play");
    await page.waitForFunction(value => Number(document.getElementById("seek").value) > value, middle, { timeout: 10000 });
    await page.click("#play");
    const afterPlay = await seekValue();

    const seats = await page.locator("#seat-view option").count() - 1;
    need(seats === 4, `${title}: expected four seats, saw ${seats}`);
    await page.selectOption("#seat-view", { index: 1 });
    const seat = await page.locator("#seat-view").inputValue();
    need(seat !== "", `${title}: seat view did not open`);
    need(await page.locator("#world-view").getAttribute("aria-pressed") === "false", `${title}: still in whole-world view`);
    if (index === 0) await page.screenshot({ path: `${output}/governor-view.png` });
    await page.click("#world-view");
    need(await page.locator("#world-view").getAttribute("aria-pressed") === "true", `${title}: whole-world view did not return`);

    recordings.push({ title, turns, soughtTurn: middle, turnAfterPlay: afterPlay, seatsListed: seats, seatViewOpened: seat });
  }
  // Layout record for the known toolbar limit; these two images are inspected, not committed.
  const viewport = page.viewportSize();
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.screenshot({ path: `${output}/layout-1280x720.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: `${output}/layout-390x844.png` });
  await page.setViewportSize(viewport);
  need(consoleErrors.length === 0, `Console errors: ${JSON.stringify(consoleErrors)}`);
  need(pageErrors.length === 0, `Page errors: ${JSON.stringify(pageErrors)}`);
  return { result: "PASS", address: page.url().replace(/^file:.*\/demo\//, "file:<checkout>/demo/"),
    browser: await page.evaluate(() => navigator.userAgent), viewport, recordings,
    consoleErrors: consoleErrors.length, pageErrors: pageErrors.length };
}
