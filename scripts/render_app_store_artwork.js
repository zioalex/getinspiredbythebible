#!/usr/bin/env node
// Render the App Store product page header and search results images (BITB-534).
//
// Same look as the live Google Play feature graphic (frontend/public/app-hero.png): title, tagline and
// feature list on the left, the app icon's glowing Bible on the right. Everything that matters stays
// inside Apple's art safe area (`safe` below); the rest may be cropped by the App Store.
//
// Rerun (needs the `playwright` npm package and its Chromium, plus the Liberation and Inter
// fonts, Debian packages fonts-liberation and fonts-inter; from the repository root):
//   NODE_PATH=/path/to/node_modules node scripts/render_app_store_artwork.js [--guides DIR]
// Output: ios/app_store_assets/*.png. --guides also writes copies with the safe area outlined to DIR
// (for checking by eye; never upload those).
// Afterwards, from the repository root, shrink the files (lossless; the commit hook allows 1 MB) and test:
//   python3 -c 'import glob; from PIL import Image; [Image.open(f).save(f, optimize=True) for f in glob.glob("ios/app_store_assets/*.png")]'
//   python -m pytest scripts/test_app_store_artwork.py
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "..");
const outDir = path.join(root, "ios/app_store_assets");
const iconPath = path.join(
  root,
  "ios/App/VoxQuieta/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png",
);

// The feature graphic's text, with two changes for Apple: no other platforms ("web and Android"), and
// no "private", which disagrees with the App Privacy answers in docs/ios/app-store-compliance.md.
const FEATURES = [
  "Grounded in Scripture",
  "Comfort when you feel alone",
  "Free, no account needed",
];
const FOOTER = "11 languages";

// Feature graphic colours: gradient corners, title gold, second rule.
const GRADIENT = [
  [0x5b, 0x34, 0x27],
  [0x8a, 0x54, 0x35],
  [0xb7, 0x73, 0x43],
];
const GOLD = "#f1c441";
const TAN = "#c8a563";

// title: font size the text block scales with; text/art: left edge and position in px.
const IMAGES = [
  {
    file: "header_3840x1646.png",
    width: 3840,
    height: 1646,
    title: 126,
    text: { x: 1112, centerY: 823, width: 840 },
    art: { x: 1750, y: 262, scale: 1.15 },
    safe: { x: 1097, y: 493, width: 1646, height: 661 },
  },
  {
    // Apple takes 1920 x 1280 to 3840 x 2560 here; this size keeps the file under the 1 MB hook.
    file: "search_results_3072x2048.png",
    width: 3072,
    height: 2048,
    title: 126,
    text: { x: 685, centerY: 1032, width: 840 },
    art: { x: 1296, y: 438, scale: 1.28 },
    safe: { x: 669, y: 612, width: 1734, height: 824 },
  },
];

// Soft mask over the icon (1024 px coordinates): keeps the rays and the book, fades out the icon's
// own background so no square edge shows.
const MASK = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
<filter id="rays" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="30"/></filter>
<filter id="book"><feGaussianBlur stdDeviation="5"/></filter>
<rect x="196" y="196" width="632" height="560" rx="150" fill="#fff" filter="url(#rays)"/>
<path d="M335 490 L700 490 L765 535 L856 725 Q856 746 835 746 L560 746 Q515 768 475 746 L200 746 Q180 746 182 725 L285 535Z"
 fill="#fff" stroke="#fff" stroke-width="10" stroke-linejoin="round" filter="url(#book)"/></svg>`;

function feature(label, t) {
  return `<div style="display:flex;align-items:center;gap:${t * 0.15}px;margin-bottom:${t * 0.12}px">
<span style="width:${t * 0.25}px;height:${t * 0.25}px;border-radius:50%;background:${GOLD}"></span>${label}</div>`;
}

function html(image, icon) {
  const { width, height, title: t, text, art } = image;
  const rule = (color, thickness) =>
    `<div style="width:${text.width * 0.52}px;height:${thickness}px;background:${color}"></div>`;
  const maskUrl = `data:image/svg+xml,${encodeURIComponent(MASK)}`;
  return `<!doctype html><html><body style="margin:0">
<div style="position:relative;width:${width}px;height:${height}px;overflow:hidden">
<canvas id="bg" width="${width}" height="${height}" style="position:absolute;left:0;top:0"></canvas>
<img src="${icon}" style="position:absolute;left:${art.x}px;top:${art.y}px;width:${1024 * art.scale}px;
height:${1024 * art.scale}px;-webkit-mask:url('${maskUrl}') 0 0/100% 100%">
<div style="position:absolute;left:${text.x}px;top:${text.centerY}px;transform:translateY(-50%);
width:${text.width}px;white-space:nowrap">
${rule(GOLD, t * 0.055)}
<div style="font:bold ${t}px/1.15 'Liberation Serif';color:${GOLD};margin:${t * 0.14}px 0 ${t * 0.08}px">VOX QUIETA</div>
<div style="font:italic ${t * 0.44}px/1.18 'Liberation Serif';color:#fff;margin-bottom:${t * 0.2}px">Hope and encouragement<br>for difficult moments</div>
${rule(TAN, t * 0.045)}
<div style="margin-top:${t * 0.2}px;font:600 ${t * 0.28}px/1.3 Inter;color:#fff3e0">
${FEATURES.map((label) => feature(label, t)).join("")}<div style="color:#f0d3b4">${FOOTER}</div></div></div></div></body></html>`;
}

// A CSS gradient is dithered by Chromium, which makes the PNG several times larger. Painting the
// same corner-to-corner gradient pixel by pixel keeps it smooth and compressible.
function paintGradient(stops) {
  const canvas = document.getElementById("bg");
  const context = canvas.getContext("2d");
  const { width, height } = canvas;
  const pixels = context.createImageData(width, height);
  for (let y = 0, i = 0; y < height; y++) {
    for (let x = 0; x < width; x++, i += 4) {
      const position = x / width + y / height; // 0 top left, 1 middle diagonal, 2 bottom right
      const from = position < 1 ? 0 : 1;
      for (let c = 0; c < 3; c++) {
        const [a, b] = [stops[from][c], stops[from + 1][c]];
        pixels.data[i + c] = Math.round(a + (b - a) * (position - from));
      }
      pixels.data[i + 3] = 255;
    }
  }
  context.putImageData(pixels, 0, 0);
}

function outlineSafeArea(safe) {
  const box = document.createElement("div");
  box.style.cssText = `position:absolute;left:${safe.x}px;top:${safe.y}px;width:${safe.width}px;height:${safe.height}px;outline:6px dashed cyan`;
  document.body.append(box);
}

(async () => {
  const guidesFlag = process.argv.indexOf("--guides");
  const guidesDir = guidesFlag === -1 ? null : process.argv[guidesFlag + 1];
  if (guidesFlag !== -1 && !guidesDir) throw new Error("--guides needs a directory");
  const icon = `data:image/png;base64,${fs.readFileSync(iconPath).toString("base64")}`;
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  try {
    for (const image of IMAGES) {
      const page = await browser.newPage({
        viewport: { width: image.width, height: image.height },
        deviceScaleFactor: 1,
      });
      await page.setContent(html(image, icon));
      await page.evaluate(paintGradient, GRADIENT);
      await page.screenshot({ path: path.join(outDir, image.file) });
      if (guidesDir) {
        fs.mkdirSync(guidesDir, { recursive: true });
        await page.evaluate(outlineSafeArea, image.safe);
        await page.screenshot({ path: path.join(guidesDir, image.file) });
      }
      await page.close();
      console.log(`wrote ios/app_store_assets/${image.file}`);
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
