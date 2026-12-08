"""Turno y prioridad del hilo que alimenta el HDMI (sin abrir ningún dispositivo)."""

import sys
import threading

import pytest

comtypes = pytest.importorskip("comtypes")

from chsr.engine.outputs import wasapi_iec61937 as wasapi


class Client:
    def __init__(self, minimum):
        self.minimum = minimum

    def GetDevicePeriod(self):  # noqa: N802 (API de COM)
        return 100_000, self.minimum


def opened_periods(monkeypatch, minimum, rejected=()):
    tried = []

    def fake_open(self, dev, period):
        tried.append(period)
        if period in rejected:
            raise comtypes.COMError(wasapi.AUDCLNT_E_UNSUPPORTED_FORMAT, "no", None)
        return "cliente"

    monkeypatch.setattr(wasapi, "_activate_client", lambda dev: Client(minimum))
    monkeypatch.setattr(wasapi.Iec61937Renderer, "_open", fake_open)
    assert wasapi.Iec61937Renderer("x", lambda out: 0)._initialize(object()) == "cliente"
    return tried


def test_uses_ten_milliseconds_instead_of_the_minimum(monkeypatch):
    assert opened_periods(monkeypatch, 33_333) == [100_000]


def test_falls_back_to_the_minimum(monkeypatch):
    assert opened_periods(monkeypatch, 33_333, rejected=(100_000,)) == [100_000, 33_333]


@pytest.mark.skipif(sys.platform != "win32", reason="Solo Windows")
def test_windows_grants_pro_audio_priority():
    result = []

    def job():
        handle = wasapi._raise_priority()
        result.append(handle)
        wasapi._restore_priority(handle)

    thread = threading.Thread(target=job)
    thread.start()
    thread.join()
    assert result[0] is not None
