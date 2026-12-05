"""Simulación de la articulación: avance por etapas, cancelar con Esc (se avisa) y reintento solo con un cambio."""
import threading
import time

import pytest

from afm.gui.controller import Controller


def _wait(cond, secs=5.0):
    t0 = time.monotonic()
    while not cond():
        assert time.monotonic() - t0 < secs, "se agotó la espera"
        time.sleep(0.01)


@pytest.fixture()
def rig(monkeypatch):
    c = Controller()
    sess = c.session
    state = {"key": "k1", "runs": 0, "gate": threading.Event(), "started": threading.Event()}
    monkeypatch.setattr(sess, "joint_preview_key", lambda name: state["key"])

    def job(name):
        def run(cache=None, progress=None):
            state["runs"] += 1
            progress("etapa 1")
            state["started"].set()
            state["gate"].wait(5)
            progress("etapa 2")
            return "resultado"
        return run

    monkeypatch.setattr(sess, "joint_preview_job", job)
    queue, texts = [], []
    c.call_in_main = lambda f, *a: queue.append((f, a))          # la ventana real hace esto con GLib.idle_add
    c.show_joint_preview = True
    c._jp["name"] = c._jp["framed"] = "x"                          # sin encuadrar la cámara (el resultado es de mentira)
    state.update(c=c, queue=queue)
    return state


def _pump(rig):
    q = rig["queue"]
    while q:
        f, a = q.pop(0)
        f(*a)


def test_progress_reports_each_stage_and_result_is_kept(rig):
    c = rig["c"]
    c._request_joint_preview("x")
    assert rig["started"].wait(5) and c.joint_busy
    _wait(lambda: rig["queue"])
    _pump(rig)                                                    # llega «etapa 1» al hilo de la interfaz
    assert c._jp["detail"] == "etapa 1"
    rig["gate"].set()
    _wait(lambda: any(f.__name__ == "_joint_preview_done" for f, _ in rig["queue"]))
    _pump(rig)
    assert not c.joint_busy and c._jp["pv"] == "resultado" and not c._jp["cancelled"]


def test_escape_cancels_notifies_and_only_a_change_recalculates(rig):
    c = rig["c"]
    c._request_joint_preview("x")
    assert rig["started"].wait(5)
    assert c.cancel_joint_preview() is True and c.joint_cancelling()
    assert c.cancel_joint_preview() is False                      # ya se pidió
    rig["gate"].set()
    _wait(lambda: any(f.__name__ == "_joint_preview_done" for f, _ in rig["queue"]))
    _pump(rig)
    assert not c.joint_busy and c._jp["cancelled"] and c._jp["pv"] is None
    assert "cancelado" in c.joint_preview_status()
    runs = rig["runs"]
    c._request_joint_preview("x")                                 # mismos datos: no se reintenta solo
    assert rig["runs"] == runs and not c._jp["busy"]
    rig["key"] = "k2"                                             # cambió un parámetro: vuelve a calcular
    rig["started"].clear()
    c._request_joint_preview("x")
    assert rig["started"].wait(5) and c.joint_busy and not c._jp["cancelled"]
    rig["gate"].set()
    _wait(lambda: any(f.__name__ == "_joint_preview_done" for f, _ in rig["queue"]))
    _pump(rig)
    assert c._jp["pv"] == "resultado"


def test_nothing_to_cancel_when_idle():
    assert Controller().cancel_joint_preview() is False
