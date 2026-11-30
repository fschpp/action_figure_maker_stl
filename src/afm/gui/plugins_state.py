"""Ventana «Plugins de articulación»: la parte que no depende de GTK (plan de plugins, Fase 5).

Lista los plugins de terceros que `joint_types.plugins` encuentra (sin importarlos), dice en qué estado está cada uno y deja aprobar o
revocar. Aprobar guarda la huella que tiene el código **ahora**; el plugin se carga en el próximo arranque (importar código recién
aprobado en una sesión abierta a medias cambiaría los tipos que ofrecen los paneles, así que se pide reiniciar). Nada de esto importa
el código de un plugin sin aprobar. La ventana (`plugins_window.py`) solo dibuja.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..i18n import tr
from ..joint_types import plugins as PL

SIN_APROBAR, APROBADO, CAMBIADO, AUSENTE, ERROR = "sin_aprobar", "aprobado", "cambiado", "ausente", "error"


@dataclass(frozen=True)
class PluginRow:
    key: str
    state: str
    state_text: str
    origin: str
    where: str
    sha256: str
    files: tuple
    ids: tuple                # tipos que registró en esta sesión (vacío si no está cargado)
    loaded: bool
    can_approve: bool
    can_revoke: bool
    detail: str               # error de descubrimiento o de carga, si hubo


def state_text(state: str) -> str:
    return tr(f"plugins.estado.{state}")


class PluginsState:
    """Foto de lo que hay. `refresh()` vuelve a mirar el disco; las acciones devuelven un texto para mostrar."""

    def __init__(self, approvals_path: str | None = None) -> None:
        self.approvals_path = approvals_path
        self.problem = ""            # `plugins.json` ilegible: no se toca nada hasta que se arregle
        self._sources: dict[str, PL.Source] = {}
        self.refresh()

    def refresh(self) -> list[PluginRow]:
        self.problem = ""
        try:
            approved = PL.load_approvals(self.approvals_path)
        except ValueError as exc:
            approved, self.problem = {}, str(exc)
        self._sources = {s.key: s for s in PL.discover()}
        rows = []
        for k, s in self._sources.items():
            broken = s.sha256.startswith("error")
            st = ERROR if broken else PL.status_of(s, approved)
            ids = tuple(PL._LOADED.get(k, ()))
            rows.append(PluginRow(k, st, state_text(st), s.origin, s.where, "" if broken else s.sha256, s.files, ids, bool(ids),
                                  can_approve=not broken and st in (SIN_APROBAR, CAMBIADO) and not self.problem,
                                  can_revoke=k in approved and not self.problem, detail=s.sha256 if broken else ""))
        for k in sorted(set(approved) - set(self._sources)):       # aprobado pero ya no está instalado
            rows.append(PluginRow(k, AUSENTE, state_text(AUSENTE), "", "", approved[k].get("sha256", ""), (), (), False,
                                  can_approve=False, can_revoke=not self.problem, detail=""))
        self.rows = rows
        return rows

    @property
    def disabled(self) -> bool:
        return PL.disabled()

    def approval_warning(self, row: PluginRow) -> tuple[str, list[str]]:
        """Título y líneas de la confirmación: qué se aprueba y con qué huella."""
        lines = [tr("plugins.aviso_codigo"), f"{row.key} ({row.origin})", row.where,
                 tr("plugins.archivos", n=len(row.files)), f"sha256 {row.sha256}"]
        if row.state == CAMBIADO:
            lines.insert(1, tr("plugins.aviso_cambiado"))
        return tr("plugins.confirmar_titulo", clave=row.key), lines

    def approve(self, key: str) -> str:
        s = self._sources.get(key)
        row = next((r for r in self.rows if r.key == key), None)
        if s is None or row is None or not row.can_approve:
            raise ValueError(tr("plugins.no_se_puede_aprobar", clave=key))
        PL.approve(s, self.approvals_path)         # guarda la huella que se mostró: si el código cambió entre tanto, `refresh` lo marca
        self.refresh()
        return tr("plugins.aprobado_reiniciar", clave=key)

    def revoke(self, key: str) -> str:
        if not PL.revoke(key, self.approvals_path):
            raise ValueError(tr("plugins.no_estaba_aprobado", clave=key))
        self.refresh()
        loaded = any(r.key == key and r.loaded for r in self.rows)
        return tr("plugins.revocado_reiniciar" if loaded else "plugins.revocado", clave=key)

    def summary(self) -> str:
        n = sum(1 for r in self.rows if r.loaded)
        parts = [tr("plugins.resumen", n=len(self.rows), cargados=n)]
        if self.disabled:
            parts.append(tr("plugins.desactivados"))
        if self.problem:
            parts.append(self.problem)
        return " ".join(parts)

    def detail_rows(self, row: PluginRow) -> list[tuple[str, str]]:
        out = [(tr("plugins.l_clave"), row.key), (tr("plugins.l_estado"), row.state_text)]
        if row.origin:
            out.append((tr("plugins.l_origen"), row.origin))
        if row.where:
            out.append((tr("plugins.l_donde"), row.where))
        if row.sha256:
            out.append(("sha256", row.sha256))
        if row.files:
            out.append((tr("plugins.l_archivos"), ", ".join(row.files)))
        if row.ids:
            out.append((tr("plugins.l_tipos"), ", ".join(row.ids)))
        if row.detail:
            out.append((tr("plugins.l_error"), row.detail))
        return out
