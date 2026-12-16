// Idioma de la página (web/i18n.js + web/i18n/*.json): los tres idiomas dicen lo mismo y el HTML no se desalinea del español.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { detectLang, interpolate, normalize, translate } from "../i18n.js";

const dir = new URL("../i18n/", import.meta.url), here = new URL("../", import.meta.url);
const load = (l) => JSON.parse(readFileSync(new URL(`${l}.json`, dir), "utf8"));
const D = { es: load("es"), en: load("en"), pt: load("pt") };
const html = readFileSync(new URL("index.html", here), "utf8");
let n = 0;
const ok = (c, m) => { assert.ok(c, m); n++; };

// 1. mismas claves y mismas variables en los tres idiomas, ningún texto vacío
const vars = (s) => [...s.matchAll(/%\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
const tags = (s) => [...s.matchAll(/<\/?(\w+)[^>]*>/g)].map((m) => m[0].replace(/\s+/g, " ")).join("");
for (const l of ["en", "pt"]) {
  assert.deepEqual(Object.keys(D[l]).sort(), Object.keys(D.es).sort(), `${l}.json: tiene que tener las mismas claves que es.json`);
  for (const [k, v] of Object.entries(D[l])) {
    ok(typeof v === "string" && v.trim(), `${l}.${k} vacío`);
    assert.equal(vars(v), vars(D.es[k]), `${l}.${k}: las variables %{…} tienen que coincidir con el español`);
    assert.equal(tags(v), tags(D.es[k]), `${l}.${k}: las marcas HTML (<code>, <a>) tienen que coincidir con el español`);
  }
}

// 2. el HTML: cada clave existe, el texto en español de adentro es el de es.json y no sobran claves sin usar
const used = new Set();
const norm = (s) => s.replace(/\s+/g, " ").trim();
const decode = (s) => s.replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'");
for (const m of html.matchAll(/<(\w+)\b([^>]*)\sdata-i18n="([^"]+)"([^>]*)>([\s\S]*?)<\/\1>/g)) {
  const [, , , key, , inner] = m;
  used.add(key);
  ok(key in D.es, `index.html usa la clave ${key} que no está en es.json`);
  const isHtml = /data-i18n-html/.test(m[2] + m[4]);
  assert.equal(norm(isHtml ? inner : decode(inner)), D.es[key], `${key}: el texto del HTML no coincide con es.json`);
}
for (const m of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
  for (const attr of ["title", "placeholder", "aria-label"]) {
    const k = m[2].match(new RegExp(`data-i18n-${attr}="([^"]+)"`))?.[1];
    if (!k) continue;
    used.add(k);
    ok(k in D.es, `index.html usa la clave ${k}`);
    const v = m[2].match(new RegExp(`(?:^|\\s)${attr}="([^"]*)"`))?.[1];
    assert.equal(decode(v ?? ""), D.es[k], `${k}: ${attr} del HTML no coincide con es.json`);
  }
}
const sobran = Object.keys(D.es).filter((k) => !used.has(k) && !/^(app|js)\./.test(k));
assert.deepEqual(sobran, [], "claves de es.json que el HTML no usa (las del código llevan el prefijo js. o app.)");
ok(used.size > 100, "el HTML usa más de 100 textos");

// 3. t(): idioma pedido → español → la clave; variables
const dicts = { es: { a: "uno %{x}", solo_es: "solo es", p: "100%%" }, en: { a: "one %{x}" } };
assert.equal(interpolate("hola %{n} y %{m}", { n: 3 }), "hola 3 y %{m}", "una variable que falta se deja como está");
assert.equal(translate(dicts, "a", { x: 7 }), "uno 7", "sin setLang el idioma es el español");
assert.equal(translate(dicts, "no_existe"), "no_existe");
assert.equal(translate(dicts, "p"), "100%");
n += 4;

// 4. qué idioma se elige
assert.equal(detectLang({ search: "?lang=en", stored: "pt", navigatorLanguages: ["es-AR"] }), "en", "la dirección manda");
assert.equal(detectLang({ stored: "pt", navigatorLanguages: ["en-US"] }), "pt", "lo elegido antes manda sobre el navegador");
assert.equal(detectLang({ navigatorLanguages: ["fr-FR", "pt-BR", "en"] }), "pt", "el primer idioma del navegador que existe");
assert.equal(detectLang({ navigatorLanguages: ["es-AR", "en"] }), "es");
assert.equal(detectLang({ search: "?lang=xx", stored: "zz", navigatorLanguages: ["ja"] }), "es", "desconocido → español");
assert.equal(normalize("pt_BR"), "pt"); assert.equal(normalize("EN-us"), "en"); assert.equal(normalize(null), null);
n += 6;
console.log(`i18n_node: OK (${n} comprobaciones)`);
