// Las pruebas en Node no bajan los textos de la página (no hay fetch ni DOM): se cargan es.json de una vez, para que `t()` devuelva
// el español como en la página. Se importa primero: `import "./_es.mjs";`.
import { readFileSync } from "node:fs";
import { useDicts } from "../i18n.js";
useDicts({ es: JSON.parse(readFileSync(new URL("../i18n/es.json", import.meta.url), "utf8")) }, "es");
