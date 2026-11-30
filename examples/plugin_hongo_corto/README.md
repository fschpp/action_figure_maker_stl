# afm-hongo-corto

Ejemplo mínimo de plugin de tipo de articulación (nivel N2 del plan de plugins). Guía completa: `docs/GUIA_tipos_de_articulacion.md` §5.

```
pip install ./examples/plugin_hongo_corto
afm joint-type plugins listar
afm joint-type plugins aprobar ep:hongo_corto
afm joint-type check hongo_corto
```

Un plugin corre con tus permisos: no se importa hasta que lo aprobás, y la aprobación vale solo para la huella (sha256) del código que viste.
