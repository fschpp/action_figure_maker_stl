import "./_es.mjs";
// Lógica de «Bajar el catálogo de GitHub» (web/github.js) con un `fetch` falso: direcciones, lista de archivos, límites y errores.
import assert from "node:assert/strict";
import { downloadCatalog, listCatalog, parseRepo, rawUrl } from "../github.js";

let n = 0;
const test = async (name, fn) => { try { await fn(); n++; console.log("  ✓ " + name); } catch (e) { console.error("  ✗ " + name + "\n    " + e.stack.split("\n").slice(0, 4).join("\n    ")); process.exitCode = 1; } };
const json = (o, status = 200, headers = {}) => ({ ok: status < 400, status, headers: { get: (k) => headers[k.toLowerCase()] ?? null }, json: async () => o });
const bin = (b, status = 200) => ({ ok: status < 400, status, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length) });
const te = (s) => new TextEncoder().encode(s);

await test("parseRepo: dueño/repo, rama, URL de github.com, .git y /tree/rama", () => {
  assert.deepEqual(parseRepo("fschpp/action_figures"), { owner: "fschpp", repo: "action_figures", ref: null });
  assert.deepEqual(parseRepo("  fschpp/action_figures@v1.0.0 "), { owner: "fschpp", repo: "action_figures", ref: "v1.0.0" });
  assert.deepEqual(parseRepo("https://github.com/fschpp/action_figures"), { owner: "fschpp", repo: "action_figures", ref: null });
  assert.deepEqual(parseRepo("https://github.com/fschpp/action_figures.git"), { owner: "fschpp", repo: "action_figures", ref: null });
  assert.deepEqual(parseRepo("https://github.com/fschpp/action_figures/tree/dev"), { owner: "fschpp", repo: "action_figures", ref: "dev" });
  assert.deepEqual(parseRepo("a/b@feature/x"), { owner: "a", repo: "b", ref: "feature/x" });
});
await test("parseRepo: rechaza lo que no es un repositorio de GitHub", () => {
  for (const bad of ["", "fschpp", "a/b/c", "https://evil.example/a/b", "http://github.com/a/b", "a/b@../x", "a/b@/x", "a b/c", "a/b?x=1", "../a", "javascript:alert(1)"])
    assert.throws(() => parseRepo(bad), /Error|repositorio|github|rama/i, bad);
});
await test("rawUrl: codifica la ruta y la rama", () => {
  assert.equal(rawUrl({ owner: "o", repo: "r" }, "feature/x", "piezas/torso/a b@1.stl"), "https://raw.githubusercontent.com/o/r/feature/x/piezas/torso/a%20b%401.stl");
});

const tree = (items, extra = {}) => ({ tree: items.map(([path, size, type = "blob"]) => ({ path, size, type })), truncated: false, ...extra });
await test("listCatalog: rama por defecto, y solo lo que usa el motor", async () => {
  const urls = [];
  const fetchFn = async (u) => {
    urls.push(u);
    if (u.endsWith("/repos/o/r")) return json({ default_branch: "main" });
    return json(tree([["linea.json", 10], ["piezas", 0, "tree"], ["piezas/torso/a@1.stl", 100], ["piezas/torso/a@1.colorrgb.npz", 50], ["previews/a.png", 9], ["README.md", 4], [".git/x.json", 3], ["figuras/s.receta.json", 20], ["piezas/grande.stl", 80 * 1024 * 1024]]));
  };
  const l = await listCatalog({ owner: "o", repo: "r", ref: null }, fetchFn);
  assert.equal(l.ref, "main");
  assert.deepEqual(l.files.map((f) => f.path), ["linea.json", "piezas/torso/a@1.stl", "piezas/torso/a@1.colorrgb.npz", "figuras/s.receta.json"]);
  assert.deepEqual(l.omitidos.map((f) => f.path), ["piezas/grande.stl"]);
  assert.equal(urls[1], "https://api.github.com/repos/o/r/git/trees/main?recursive=1");
});
await test("listCatalog: con rama dada no pide el repositorio; la lista cortada de GitHub se rechaza", async () => {
  const urls = [];
  const l = await listCatalog({ owner: "o", repo: "r", ref: "v1" }, async (u) => { urls.push(u); return json(tree([["linea.json", 1]])); });
  assert.equal(urls.length, 1); assert.equal(l.ref, "v1");
  await assert.rejects(listCatalog({ owner: "o", repo: "r", ref: "v1" }, async () => json(tree([], { truncated: true }))), /demasiados archivos/);
});
await test("listCatalog: el catálogo que pasa del máximo se rechaza antes de bajar nada", async () => {
  const f = async () => json(tree(Array.from({ length: 5 }, (_, i) => [`piezas/p${i}.stl`, 70 * 1024 * 1024])));
  await assert.rejects(listCatalog({ owner: "o", repo: "r", ref: "m" }, f), /350 MB.*máximo es 300 MB/);
});
await test("listCatalog: mensajes claros para 404, límite de pedidos, otro 403, error HTTP y sin red", async () => {
  const spec = { owner: "o", repo: "r", ref: "m" };
  await assert.rejects(listCatalog(spec, async () => json({}, 404)), /no encontró.*público/);
  await assert.rejects(listCatalog(spec, async () => json({}, 403, { "x-ratelimit-remaining": "0" })), /limita los pedidos.*60 por hora/);
  await assert.rejects(listCatalog(spec, async () => json({}, 403)), /rechazó el pedido/);
  await assert.rejects(listCatalog(spec, async () => json({ message: "API rate limit exceeded for 1.2.3.4." }, 403)), /limita los pedidos/);
  await assert.rejects(listCatalog(spec, async () => json({}, 500)), /HTTP 500/);
  await assert.rejects(listCatalog(spec, async () => { throw new TypeError("Failed to fetch"); }), /no se pudo conectar/);
});

const spec = { owner: "o", repo: "r" };
await test("downloadCatalog: baja todo con concurrencia acotada y avisa el avance", async () => {
  const files = Array.from({ length: 20 }, (_, i) => ({ path: `piezas/p${i}.stl`, size: 3 }));
  let live = 0, peak = 0; const seen = [];
  const fetchFn = async (u) => { live++; peak = Math.max(peak, live); await new Promise((r) => setTimeout(r, 2)); live--; return bin(te("abc")); };
  const m = await downloadCatalog(spec, { ref: "m", files }, { fetchFn, concurrency: 4, onProgress: (d, t) => seen.push([d, t]) });
  assert.equal(m.size, 20); assert.ok(peak <= 4 && peak > 1, "pico " + peak);
  assert.deepEqual(seen.at(-1), [20, 20]); assert.deepEqual([...m.get("piezas/p3.stl")], [97, 98, 99]);
});
await test("downloadCatalog: un HTTP 404 corta todo y nombra el archivo", async () => {
  const files = [{ path: "a.json", size: 3 }, { path: "b.json", size: 3 }, { path: "c.json", size: 3 }];
  await assert.rejects(downloadCatalog(spec, { ref: "m", files }, { concurrency: 1, fetchFn: async (u) => (u.endsWith("b.json") ? bin(te(""), 404) : bin(te("abc"))) }), /«b\.json» \(HTTP 404\)/);
});
await test("downloadCatalog: un archivo de Git LFS o incompleto da un error que lo nombra", async () => {
  const ptr = te("version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n");
  await assert.rejects(downloadCatalog(spec, { ref: "m", files: [{ path: "piezas/t.stl", size: ptr.length }] }, { fetchFn: async () => bin(ptr) }), /«piezas\/t\.stl».*Git LFS/);
  await assert.rejects(downloadCatalog(spec, { ref: "m", files: [{ path: "x.stl", size: 10 }] }, { fetchFn: async () => bin(te("abc")) }), /«x\.stl» llegó incompleto \(3 de 10 bytes\)/);
});
await test("downloadCatalog: sin red da un error legible", async () => {
  await assert.rejects(downloadCatalog(spec, { ref: "m", files: [{ path: "x.json", size: 1 }] }, { fetchFn: async () => { throw new TypeError("x"); } }), /no se pudo bajar «x\.json»/);
});

console.log(process.exitCode ? "github_node: FALLÓ" : `github_node: OK (${n} pruebas)`);
