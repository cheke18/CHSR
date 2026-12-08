"""Elección automática del dispositivo de salida en cualquier equipo."""

from __future__ import annotations

from chsr.engine.devices import AudioDevice, DeviceNotFoundError, list_wasapi_devices
from chsr.i18n import tr

_VIRTUAL = ("cable", "vb-audio", "voicemeeter", "virtual")
_DISPLAY = ("hdmi", "displayport", "display audio", "amd high definition", "nvidia")
_SPDIF = ("spdif", "s/pdif", "digital output", "digital audio", "salida digital", "óptic", "optical")


def _matches(name: str, markers: tuple[str, ...]) -> bool:
    low = name.lower()
    return any(m in low for m in markers)


def physical_outputs() -> list[AudioDevice]:
    """Salidas reales (sin cables virtuales) con al menos 2 canales."""
    return [d for d in list_wasapi_devices()
            if d.max_output_channels >= 2 and not _matches(d.name, _VIRTUAL)]


def pick_digital(devices: list[AudioDevice], accepts) -> AudioDevice | None:
    """Entre las que aceptan Dolby Digital: primero HDMI/DisplayPort, luego ópticas."""
    candidates = [d for d in devices if accepts(d.name)]
    candidates.sort(key=lambda d: (not _matches(d.name, _DISPLAY), -d.max_output_channels))
    return candidates[0] if candidates else None


def pick_analog(devices: list[AudioDevice], default_name: str = "") -> AudioDevice | None:
    """Altavoces: se evitan HDMI y ópticas, se prefiere 5.1 y, a igualdad, el predeterminado."""
    analog = [d for d in devices if not _matches(d.name, _DISPLAY + _SPDIF)]
    pool = [d for d in analog if d.max_output_channels >= 6] or analog
    return next((d for d in pool if d.name == default_name), pool[0] if pool else None)


def _default_output_name() -> str:
    try:
        import sounddevice as sd

        from chsr.engine.devices import wasapi_hostapi_index

        index = sd.query_hostapis(wasapi_hostapi_index())["default_output_device"]
        return sd.query_devices(index)["name"] if index >= 0 else ""
    except Exception:  # noqa: BLE001 - es solo una preferencia
        return ""


def resolve_output(mode: str, wanted: str = "") -> str:
    """Nombre del dispositivo a usar. `wanted` vacío = automático."""
    if wanted:
        return wanted
    devices = physical_outputs()
    if mode == "hdmi":
        from chsr.engine.outputs.wasapi_iec61937 import probe_iec61937

        chosen = pick_digital(devices, lambda name: probe_iec61937(name)[0])
        if chosen is None:
            raise DeviceNotFoundError(tr(
                "No se encontró ninguna salida que acepte Dolby Digital. Conecta la TV por HDMI "
                "(o usa una salida óptica) o elige el dispositivo manualmente."))
    else:
        chosen = pick_analog(devices, _default_output_name())
        if chosen is None:
            raise DeviceNotFoundError(tr(
                "No se encontró ninguna salida analógica. Conecta los altavoces o elige el dispositivo manualmente."))
    return chosen.name
