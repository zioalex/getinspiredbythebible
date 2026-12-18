#!/usr/bin/env node
// Render the iOS App Store icon (BITB-087 slice 4) from android/play_store_assets/icon.svg.
//
// The App Store icon must be 1024x1024, opaque (no alpha) and square: iOS applies the rounded
// mask itself. So this works on a COPY of the SVG with the background and clip corner radii set
// to 0, then screenshots it with Chromium. The original SVG is never modified.
//
// Rerun (needs the `playwright` npm package and its Chromium; from the repository root):
//   NODE_PATH=/path/to/node_modules node scripts/render_ios_app_icon.js
// Output: ios/App/VoxQuieta/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png
// Afterwards check it is RGB without alpha (see scripts/test_ios_testflight.py).
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "..");
const svgPath = path.join(root, "android/play_store_assets/icon.svg");
const outPath = path.join(
  root,
  "ios/App/VoxQuieta/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png",
);

(async () => {
  const svg = fs.readFileSync(svgPath, "utf8").replace(/ rx="220"/g, ' rx="0"');
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({
      viewport: { width: 1024, height: 1024 },
      deviceScaleFactor: 1,
    });
    await page.setContent(
      `<!doctype html><html><body style="margin:0;background:#3A2210">${svg}</body></html>`,
    );
    await page.screenshot({
      path: outPath,
      omitBackground: false,
      clip: { x: 0, y: 0, width: 1024, height: 1024 },
    });
  } finally {
    await browser.close();
  }
  console.log(`wrote ${path.relative(root, outPath)}`);
})();
