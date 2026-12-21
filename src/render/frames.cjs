#!/usr/bin/env node
/*
 * frames.cjs - render a timeline to a silent 1080x1920 H.264 video with Playwright.
 *
 *   node src/render/frames.cjs <timeline.json> <out.mp4> [--fps 30] [--still t1,t2,...]
 *
 * Every frame is drawn by window.renderAt(t) in template.html, so output is deterministic:
 * the same timeline gives the same frames. Frames are piped straight into ffmpeg.
 * --still writes PNG previews at the given times instead of a video.
 */
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");
const { chromium } = require("playwright");

function arg(name, dflt) {
  const i = process.argv.indexOf(name);
  return i > 0 ? process.argv[i + 1] : dflt;
}

(async () => {
  const [timelinePath, outPath] = process.argv.slice(2);
  if (!timelinePath || !outPath) {
    console.error("usage: frames.cjs <timeline.json> <out.mp4> [--fps 30] [--still t1,t2]");
    process.exit(2);
  }
  const fps = Number(arg("--fps", "30"));
  const stills = arg("--still", null);
  const timeline = JSON.parse(fs.readFileSync(timelinePath, "utf8"));
  const html = fs.readFileSync(path.join(__dirname, "template.html"), "utf8")
    .replace("<script>\n\"use strict\";", `<script>window.TIMELINE = ${JSON.stringify(timeline)};</script>\n<script>\n"use strict";`);

  const launch = process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {};
  const browser = await chromium.launch(launch);
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));
  await page.setContent(html, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  if (errors.length) { console.error(errors.join("\n")); process.exit(1); }

  if (stills) {
    for (const t of stills.split(",").map(Number)) {
      await page.evaluate(tt => window.renderAt(tt), t);
      const file = outPath.replace(/\.png$/, "") + `_${t.toFixed(2)}.png`;
      await page.screenshot({ path: file, type: "png" });
      console.log(file);
    }
    await browser.close();
    return;
  }

  const n = Math.ceil(timeline.duration * fps);
  const ff = spawn(process.env.FFMPEG || "ffmpeg", [
    "-hide_banner", "-loglevel", "error", "-y",
    "-f", "image2pipe", "-framerate", String(fps), "-c:v", "mjpeg", "-i", "-",
    "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-tune", "stillimage",
    "-pix_fmt", "yuv420p", "-r", String(fps), "-movflags", "+faststart", outPath,
  ], { stdio: ["pipe", "inherit", "inherit"] });
  const ffDone = new Promise((res, rej) => ff.on("close", c => c === 0 ? res() : rej(new Error("ffmpeg exit " + c))));

  const t0 = Date.now();
  for (let i = 0; i < n; i++) {
    await page.evaluate(tt => window.renderAt(tt), i / fps);
    const buf = await page.screenshot({ type: "jpeg", quality: 95 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once("drain", r));
    if (i % 150 === 0) process.stderr.write(`[frames] ${i}/${n} (${((Date.now() - t0) / 1000).toFixed(0)}s)\n`);
  }
  ff.stdin.end();
  await ffDone;
  await browser.close();
  if (errors.length) { console.error(errors.join("\n")); process.exit(1); }
  console.error(`[frames] ${n} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s -> ${outPath}`);
})().catch(e => { console.error(e); process.exit(1); });
