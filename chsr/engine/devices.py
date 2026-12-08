"""Búsqueda de dispositivos WASAPI por nombre parcial."""

from __future__ import annotations

from dataclasses import dataclass

from chsr.i18n import tr


class DeviceNotFoundError(RuntimeError):
    pass


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float


def _sd():
    try:
        import sounddevice as sd
    except (ImportError, OSError) as exc:
        raise DeviceNotFoundError(tr("Falta 'sounddevice' (pip install sounddevice)")) from exc
    return sd


def wasapi_hostapi_index() -> int:
    sd = _sd()
    for i, h in enumerate(sd.query_hostapis()):
        if "WASAPI" in h["name"]:
            return i
    raise DeviceNotFoundError(tr("WASAPI no está disponible en este sistema"))


def list_wasapi_devices() -> list[AudioDevice]:
    sd = _sd()
    api = wasapi_hostapi_index()
    return [
        AudioDevice(i, d["name"], d["max_input_channels"], d["max_output_channels"], d["default_samplerate"])
        for i, d in enumerate(sd.query_devices()) if d["hostapi"] == api
    ]


def find_device(name: str, kind: str, min_channels: int = 1) -> AudioDevice:
    """kind = 'input' | 'output'. Coincidencia parcial sin distinguir mayúsculas."""
    if kind not in ("input", "output"):
        raise ValueError("kind debe ser 'input' u 'output'")
    devices = list_wasapi_devices()
    # primero la coincidencia exacta: un nombre puede estar contenido en otro
    for d in sorted(devices, key=lambda d: d.name.lower() != name.lower()):
        channels = d.max_input_channels if kind == "input" else d.max_output_channels
        if name.lower() in d.name.lower() and channels >= min_channels:
            return d
    names = ", ".join(d.name for d in devices) or tr("(ninguno)")
    raise DeviceNotFoundError(tr(
        "No hay un dispositivo de {kind} WASAPI con '{name}' y ≥{channels} canales. Disponibles: {available}",
        kind=tr("entrada") if kind == "input" else tr("salida"), name=name, channels=min_channels,
        available=names,
    ))
