// Pack the page, the 3D library, the parts and the typeface into one file that opens by double-clicking.
import { readFileSync, writeFileSync } from "node:fs";
import { build } from "vite";

const here = new URL("./", import.meta.url).pathname;
const result = await build({
  configFile: false, logLevel: "warn", root: `${here}page`,
  build: { write: false, minify: true, lib: { entry: `${here}page/main.js`, formats: ["es"], fileName: "main" } },
});
const code = (Array.isArray(result) ? result[0] : result).output[0].code.replaceAll("</script", "<\\/script");
const font = readFileSync(`${here}page/archivo.woff2`).toString("base64");
const face = `@font-face{font-family:Archivo;src:url(data:font/woff2;base64,${font}) format("woff2");font-weight:100 900;font-stretch:62% 125%}`;
const page = readFileSync(`${here}page/index.html`, "utf8").replace("/*FONT*/", () => face).replace("/*SCRIPT*/", () => code);
writeFileSync(`${here}index.html`, page);
console.log(`index.html ${Math.round(page.length / 1024)} KB`);
