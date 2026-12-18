import "./_es.mjs";
// web/armar.js sin navegador: filtro de archivos, raíz del catálogo, recetas, roles, cambios de color y opciones de Bambu.
import assert from "node:assert/strict";
import { wantedFile, catalogRootOf, describeCatalog, baseColors, colorChanges, bambuOptions, batches } from "../armar.js";

let n = 0;
const t = async (name, fn) => { try { await fn(); n++; console.log("  ✓ " + name); } catch (e) { console.error("  ✗ " + name + "\n    " + e.stack); process.exitCode = 1; } };

await t("wantedFile: manda piezas, fichas, recetas, paleta y color; no vistas previas, .git ni README", () => {
  for (const ok of ["linea.json", "piezas/cabeza/a@1.stl", "piezas/cabeza/a@1.colorrgb.npz", "figuras/sucre.receta.json", "x/paleta.json", "piezas/mano/a@4.COLOR.NPZ"])
    assert.equal(wantedFile(ok), true, ok);
  for (const no of ["previews/a.png", "README.md", ".git/config", "x/.git/HEAD", ".github/workflows/a.yml", "piezas/a.png", ".papelera/lote.json", "LICENSE", "paquete.yml"])
    assert.equal(wantedFile(no), false, no);
});

await t("catalogRootOf: la carpeta menos profunda con linea.json, con o sin la carpeta elegida delante", () => {
  assert.equal(catalogRootOf(["linea.json", "piezas/a.stl"]), "");
  assert.equal(catalogRootOf(["action_figures/linea.json", "action_figures/piezas/a.stl"]), "action_figures/");
  assert.equal(catalogRootOf(["m/otra/linea.json", "m/linea.json"]), "m/");
  assert.equal(catalogRootOf(["piezas/a.stl", "notlinea.json"]), null);
});

const files = {
  "cat/linea.json": { nombre: "proceres-127", altura_mm: 127 },
  "cat/paleta.json": { roles: [{ id: "piel", nombre: "piel", hex: "#eabf97" }, { id: "rojo", hex: "#E01B24" }, { id: "roto", hex: "rojo" }] },
  "cat/figuras/sucre.receta.json": { personaje: "sucre", paleta_override: { rojo: "#112233" } },
  "cat/recetas/otra.receta.json": { linea: "x" },
  "cat/figuras/mala.receta.json": "{no es json",
  "cat/piezas/cabeza/a@1.stl": "x",
};
const readText = async (p) => { const v = files[p]; return typeof v === "string" ? v : JSON.stringify(v); };

await t("describeCatalog: línea, roles válidos, recetas de figuras/ y recetas/ (las rotas se avisan y no frenan)", async () => {
  const d = await describeCatalog(Object.keys(files), readText);
  assert.equal(d.root, "cat/");
  assert.deepEqual(d.linea, { nombre: "proceres-127", altura_mm: 127 });
  assert.deepEqual(d.roles, [{ id: "piel", nombre: "piel", hex: "#EABF97" }, { id: "rojo", nombre: "rojo", hex: "#E01B24" }]);
  assert.deepEqual(d.recetas.map((r) => [r.archivo, r.personaje]), [["figuras/sucre.receta.json", "sucre"], ["recetas/otra.receta.json", "otra"]]);
  assert.equal(d.avisos.length, 1); assert.match(d.avisos[0], /mala\.receta\.json/);
});

await t("describeCatalog sin linea.json: error que dice qué carpeta elegir", async () => {
  await assert.rejects(describeCatalog(["piezas/a.stl"], readText), /linea\.json.*piezas\/.*figuras\//);
});

await t("describeCatalog sin paleta: no hay roles (la figura sale con el color que traigan las piezas)", async () => {
  const d = await describeCatalog(["linea.json", "figuras/a.receta.json"], async (p) => JSON.stringify(p === "linea.json" ? { nombre: "l" } : { personaje: "a" }));
  assert.deepEqual(d.roles, []); assert.equal(d.recetas.length, 1);
});

await t("baseColors y colorChanges: solo viajan los cambios respecto de la paleta pisada por la receta", async () => {
  const d = await describeCatalog(Object.keys(files), readText);
  const base = baseColors(d.roles, d.recetas.find((r) => r.personaje === "sucre").receta);
  assert.deepEqual(base, { piel: "#EABF97", rojo: "#112233" });
  assert.deepEqual(colorChanges(base, { piel: "#eabf97", rojo: "#112233" }), {});
  assert.deepEqual(colorChanges(base, { piel: "#00ff00", rojo: "#112233", fantasma: "#ffffff" }), { piel: "#00FF00" });
  assert.throws(() => colorChanges(base, { piel: "verde" }), /piel.*#RRGGBB/);
});

await t("bambuOptions: apagado = null; límites iguales a los del motor", () => {
  assert.equal(bambuOptions(false, 8, 0.5), null);
  assert.deepEqual(bambuOptions(true, "8", "0.5"), { max_colors: 8, min_area_pct: 0.5 });
  assert.throws(() => bambuOptions(true, 0, 0.5), /1 a 16/);
  assert.throws(() => bambuOptions(true, 2.5, 0.5), /entero/);
  assert.throws(() => bambuOptions(true, 8, 100), /entre 0 y 100/);
  assert.throws(() => bambuOptions(true, 8, "x"), /entre 0 y 100/);
});

await t("batches: lotes de tamaño acotado, sin perder ni reordenar archivos", () => {
  const mk = (name, n) => [name, new Uint8Array(n)];
  const b = batches([mk("a", 6), mk("b", 6), mk("c", 20), mk("d", 1)], 10);
  assert.deepEqual(b.map((l) => l.map((e) => e[0])), [["a"], ["b"], ["c"], ["d"]]);
  assert.deepEqual(batches([mk("a", 3), mk("b", 3), mk("c", 3)], 10).map((l) => l.length), [3]);
  assert.deepEqual(batches([], 10), []);
});

console.log(process.exitCode ? "armar_node: FALLÓ" : `armar_node: OK (${n} pruebas)`);
