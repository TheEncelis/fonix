// Copies third-party browser libraries from node_modules into static/vendor
// so the site works without any CDN (except OpenStreetMap tiles).
import { cpSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";

const files = [
  ["node_modules/alpinejs/dist/cdn.min.js", "static/vendor/alpine/alpine.min.js"],
  ["node_modules/@alpinejs/collapse/dist/cdn.min.js", "static/vendor/alpine/collapse.min.js"],
  ["node_modules/@alpinejs/focus/dist/cdn.min.js", "static/vendor/alpine/focus.min.js"],
  ["node_modules/leaflet/dist/leaflet.js", "static/vendor/leaflet/leaflet.js"],
  ["node_modules/leaflet/dist/leaflet.css", "static/vendor/leaflet/leaflet.css"],
  ["node_modules/leaflet/dist/images", "static/vendor/leaflet/images"],
];
for (const [src, dest] of files) {
  mkdirSync(dirname(dest), { recursive: true });
  cpSync(src, dest, { recursive: true });
  console.log("vendored", dest);
}
