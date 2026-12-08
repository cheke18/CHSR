"""Renderizador WASAPI exclusivo con formato nativo IEC 61937 Dolby Digital.

Por qué no basta con sounddevice/PortAudio: PortAudio solo abre formatos PCM. Si
las ráfagas AC3 se envían como "PCM estéreo", el HDMI las anuncia a la TV como
PCM y la TV las trata como audio (ruido) o las altera. Con el subformato
KSDATAFORMAT_SUBTYPE_IEC61937_DOLBY_DIGITAL el driver marca el flujo HDMI como
AC3 comprimido y la TV lo reenvía intacto por su salida óptica (passthrough).

Implementado con comtypes sobre IMMDeviceEnumerator / IAudioClient /
IAudioRenderClient, en modo exclusivo dirigido por eventos (latencia = 1 período).
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import POINTER, Structure, c_int64, c_uint16, c_uint32, c_void_p, c_wchar_p, wintypes
from typing import Callable

import numpy as np

from chsr import diagnostics
from chsr.i18n import error_text, tr

try:
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
except ImportError:  # el resto del proyecto funciona sin comtypes
    comtypes = None

SAMPLE_RATE = 48_000
FRAME_BYTES = 4  # IEC 61937 sobre 2 × 16 bit
# Turno con el que el HDMI pide audio, en unidades de 100 ns. El mínimo del dispositivo (≈3 ms)
# deja muy poco margen a un hilo de Python: un retraso corta el AC3 y el decodificador enmudece.
TARGET_PERIOD = 100_000  # 10 ms

WAVE_FORMAT_EXTENSIBLE = 0xFFFE
KSAUDIO_SPEAKER_STEREO = 0x3
AUDCLNT_SHAREMODE_EXCLUSIVE = 1
AUDCLNT_STREAMFLAGS_EVENTCALLBACK = 0x00040000
AUDCLNT_E_BUFFER_SIZE_NOT_ALIGNED = ctypes.c_long(0x88890019).value
AUDCLNT_E_UNSUPPORTED_FORMAT = ctypes.c_long(0x88890008).value
AUDCLNT_E_DEVICE_IN_USE = ctypes.c_long(0x8889000A).value
AUDCLNT_E_EXCLUSIVE_MODE_NOT_ALLOWED = ctypes.c_long(0x8889000E).value
CLSCTX_ALL = 0x17
E_RENDER = 0
DEVICE_STATE_ACTIVE = 0x1
STGM_READ = 0
VT_LPWSTR = 31


class Iec61937Error(RuntimeError):
    pass


class WAVEFORMATEX(Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", c_uint16), ("nChannels", c_uint16), ("nSamplesPerSec", c_uint32),
        ("nAvgBytesPerSec", c_uint32), ("nBlockAlign", c_uint16), ("wBitsPerSample", c_uint16),
        ("cbSize", c_uint16),
    ]


class _GUID(Structure):
    _fields_ = [("Data1", c_uint32), ("Data2", c_uint16), ("Data3", c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


class WAVEFORMATEXTENSIBLE(Structure):
    _pack_ = 1
    _fields_ = [("Format", WAVEFORMATEX), ("wValidBitsPerSample", c_uint16),
                ("dwChannelMask", c_uint32), ("SubFormat", _GUID)]


def _guid_struct(text: str) -> _GUID:
    import uuid

    u = uuid.UUID(text)
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), u.bytes_le, 16)
    return g


KSDATAFORMAT_SUBTYPE_IEC61937_DOLBY_DIGITAL = "00000092-0000-0010-8000-00aa00389b71"


def iec61937_ac3_format(sample_rate: int = SAMPLE_RATE) -> WAVEFORMATEXTENSIBLE:
    """Formato que transporta AC3 en ráfagas IEC 61937 a 48 kHz (2 × 16 bit)."""
    wf = WAVEFORMATEXTENSIBLE()
    wf.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE
    wf.Format.nChannels = 2
    wf.Format.nSamplesPerSec = sample_rate
    wf.Format.wBitsPerSample = 16
    wf.Format.nBlockAlign = FRAME_BYTES
    wf.Format.nAvgBytesPerSec = sample_rate * FRAME_BYTES
    wf.Format.cbSize = ctypes.sizeof(WAVEFORMATEXTENSIBLE) - ctypes.sizeof(WAVEFORMATEX)
    wf.wValidBitsPerSample = 16
    wf.dwChannelMask = KSAUDIO_SPEAKER_STEREO
    wf.SubFormat = _guid_struct(KSDATAFORMAT_SUBTYPE_IEC61937_DOLBY_DIGITAL)
    return wf


# --- Interfaces COM ---------------------------------------------------------
if comtypes is not None:

    class PROPERTYKEY(Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    class PROPVARIANT(Structure):
        _fields_ = [("vt", c_uint16), ("r1", c_uint16), ("r2", c_uint16), ("r3", c_uint16),
                    ("pwszVal", c_void_p), ("pad", c_void_p)]

    PKEY_Device_FriendlyName = PROPERTYKEY(GUID("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)

    class IPropertyStore(IUnknown):
        _iid_ = GUID("{886d8eeb-8cf2-4446-8d02-cdba1dbdcf99}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(wintypes.DWORD), "cProps")),
            COMMETHOD([], HRESULT, "GetAt", (["in"], wintypes.DWORD, "iProp"),
                      (["out"], POINTER(PROPERTYKEY), "pkey")),
            COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY), "key"),
                      (["out"], POINTER(PROPVARIANT), "pv")),
        ]

    class IMMDevice(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [
            COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"),
                      (["in"], wintypes.DWORD, "dwClsCtx"), (["in"], c_void_p, "pActivationParams"),
                      (["out"], POINTER(POINTER(IUnknown)), "ppInterface")),
            COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], wintypes.DWORD, "stgmAccess"),
                      (["out"], POINTER(POINTER(IPropertyStore)), "ppProperties")),
            COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(c_wchar_p), "ppstrId")),
            COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(wintypes.DWORD), "pdwState")),
        ]

    class IMMDeviceCollection(IUnknown):
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint32), "pcDevices")),
            COMMETHOD([], HRESULT, "Item", (["in"], c_uint32, "nDevice"),
                      (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
        ]

    class IMMDeviceEnumerator(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [
            COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], wintypes.DWORD, "dataFlow"),
                      (["in"], wintypes.DWORD, "dwStateMask"),
                      (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices")),
        ]

    class IAudioClient(IUnknown):
        _iid_ = GUID("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
        _methods_ = [
            COMMETHOD([], HRESULT, "Initialize", (["in"], wintypes.DWORD, "ShareMode"),
                      (["in"], wintypes.DWORD, "StreamFlags"), (["in"], c_int64, "hnsBufferDuration"),
                      (["in"], c_int64, "hnsPeriodicity"), (["in"], c_void_p, "pFormat"),
                      (["in"], c_void_p, "AudioSessionGuid")),
            COMMETHOD([], HRESULT, "GetBufferSize", (["out"], POINTER(c_uint32), "pNumBufferFrames")),
            COMMETHOD([], HRESULT, "GetStreamLatency", (["out"], POINTER(c_int64), "phnsLatency")),
            COMMETHOD([], HRESULT, "GetCurrentPadding", (["out"], POINTER(c_uint32), "pNumPaddingFrames")),
            COMMETHOD([], HRESULT, "IsFormatSupported", (["in"], wintypes.DWORD, "ShareMode"),
                      (["in"], c_void_p, "pFormat"), (["in"], c_void_p, "ppClosestMatch")),
            COMMETHOD([], HRESULT, "GetMixFormat", (["out"], POINTER(c_void_p), "ppDeviceFormat")),
            COMMETHOD([], HRESULT, "GetDevicePeriod", (["out"], POINTER(c_int64), "phnsDefaultDevicePeriod"),
                      (["out"], POINTER(c_int64), "phnsMinimumDevicePeriod")),
            COMMETHOD([], HRESULT, "Start"),
            COMMETHOD([], HRESULT, "Stop"),
            COMMETHOD([], HRESULT, "Reset"),
            COMMETHOD([], HRESULT, "SetEventHandle", (["in"], wintypes.HANDLE, "eventHandle")),
            COMMETHOD([], HRESULT, "GetService", (["in"], POINTER(GUID), "riid"),
                      (["out"], POINTER(POINTER(IUnknown)), "ppv")),
        ]

    class IAudioRenderClient(IUnknown):
        _iid_ = GUID("{F294ACFC-3146-4483-A7BF-ADDCA7C260E2}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetBuffer", (["in"], c_uint32, "NumFramesRequested"),
                      (["out"], POINTER(c_void_p), "ppData")),
            COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "NumFramesWritten"),
                      (["in"], wintypes.DWORD, "dwFlags")),
        ]

    CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")


def _raise_priority() -> int | None:
    """Registra el hilo actual como «Pro Audio» (MMCSS) para que Windows lo atienda antes.
    Devuelve el identificador para revertirlo, o None si no se pudo."""
    try:
        avrt = ctypes.WinDLL("avrt")
        register = avrt.AvSetMmThreadCharacteristicsW
        register.argtypes = [wintypes.LPCWSTR, POINTER(wintypes.DWORD)]
        register.restype = wintypes.HANDLE
        return register("Pro Audio", ctypes.byref(wintypes.DWORD(0))) or None
    except (OSError, AttributeError):
        return None


def _restore_priority(handle: int | None) -> None:
    if handle:
        revert = ctypes.WinDLL("avrt").AvRevertMmThreadCharacteristics
        revert.argtypes = [wintypes.HANDLE]
        revert(handle)


def _require_comtypes() -> None:
    if comtypes is None:
        raise Iec61937Error(tr("Falta 'comtypes' (pip install comtypes)"))


def _friendly_name(device) -> str:
    store = device.OpenPropertyStore(STGM_READ)
    pv = store.GetValue(ctypes.byref(PKEY_Device_FriendlyName))
    try:
        return ctypes.wstring_at(pv.pwszVal) if pv.vt == VT_LPWSTR and pv.pwszVal else ""
    finally:
        ctypes.oledll.ole32.PropVariantClear(ctypes.byref(pv))


def list_render_devices() -> list[tuple[str, object]]:
    """[(nombre, IMMDevice)] de las salidas activas. Requiere COM inicializado en el hilo."""
    _require_comtypes()
    enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)
    coll = enum.EnumAudioEndpoints(E_RENDER, DEVICE_STATE_ACTIVE)
    return [(_friendly_name(d), d) for d in (coll.Item(i) for i in range(coll.GetCount()))]


def _find_render_device(name: str):
    devices = list_render_devices()
    for friendly, dev in sorted(devices, key=lambda d: d[0].lower() != name.lower()):
        if name.lower() in friendly.lower():
            return friendly, dev
    raise Iec61937Error(tr(
        "No hay salida activa que contenga '{name}'. Disponibles: {available}",
        name=name, available=", ".join(n for n, _ in devices) or tr("(ninguno)"),
    ))


def _activate_client(device):
    unk = device.Activate(ctypes.byref(IAudioClient._iid_), CLSCTX_ALL, None)
    return unk.QueryInterface(IAudioClient)


def _explain(exc: Exception, name: str) -> str:
    hr = getattr(exc, "hresult", None)
    if hr == AUDCLNT_E_UNSUPPORTED_FORMAT:
        return tr("'{device}' no acepta Dolby Digital por HDMI. En Panel de sonido → Propiedades → Formatos "
                  "admitidos debe aparecer 'Dolby Digital'; si no, la TV no lo anuncia en su EDID (activa en la "
                  "TV la salida digital en 'Auto'/'Passthrough'/'Bitstream').", device=name)
    if hr in (AUDCLNT_E_DEVICE_IN_USE, AUDCLNT_E_EXCLUSIVE_MODE_NOT_ALLOWED):
        return tr("'{device}' está en uso o no permite modo exclusivo. Activa 'Permitir que las aplicaciones "
                  "tomen control exclusivo' y cierra otras apps que lo usen.", device=name)
    return tr("Error WASAPI en '{device}': {error}", device=name, error=str(exc))


def _probe(device_name: str) -> tuple[bool, str]:
    friendly, dev = _find_render_device(device_name)
    client = _activate_client(dev)
    fmt = iec61937_ac3_format()
    try:
        client.IsFormatSupported(AUDCLNT_SHAREMODE_EXCLUSIVE, ctypes.addressof(fmt), None)
    except comtypes.COMError as exc:
        return False, _explain(exc, friendly)
    return True, f"'{friendly}' acepta Dolby Digital (IEC 61937) en modo exclusivo"


def probe_iec61937(device_name: str) -> tuple[bool, str]:
    """¿Acepta el dispositivo AC3 IEC 61937 en modo exclusivo? → (ok, mensaje)."""
    import gc

    _require_comtypes()
    comtypes.CoInitialize()
    try:
        # las referencias COM viven solo dentro de _probe(): ya liberadas al descargar COM
        return _probe(device_name)
    except Iec61937Error as exc:
        return False, error_text(exc)
    except (OSError, comtypes.COMError) as exc:
        return False, str(exc)
    finally:
        gc.collect()
        comtypes.CoUninitialize()


def mix_channel_count(device_name: str) -> int | None:
    """Canales del formato compartido que Windows tiene configurado AHORA en una salida."""
    if comtypes is None:
        return None
    try:
        _, dev = _find_render_device(device_name)
        pointer = _activate_client(dev).GetMixFormat()
        try:
            return int(ctypes.cast(pointer, POINTER(WAVEFORMATEX)).contents.nChannels)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(pointer))
    except (Iec61937Error, OSError, comtypes.COMError):
        return None


class Iec61937Renderer:
    """Hilo de render exclusivo por eventos. `pull(out)` rellena un array int16 (n, 2)."""

    def __init__(self, device_name: str, pull: Callable[[np.ndarray], int]) -> None:
        _require_comtypes()
        self.device_name = device_name
        self._pull = pull
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._error: str | None = None
        self._thread: threading.Thread | None = None
        self.device_friendly_name = ""
        self.period_frames = 0
        self.latency_s = 0.0
        self.high_priority = False
        self.runtime_error: str | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, timeout: float = 5.0) -> None:
        self._stop.clear()
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(target=self._run, name="chsr-iec61937", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            self._stop.set()
            raise Iec61937Error(tr("Tiempo de espera agotado al abrir el HDMI"))
        if self._error:
            self._thread.join(timeout=1)
            self._thread = None
            raise Iec61937Error(self._error)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def _initialize(self, dev):
        """Abre el cliente con el turno deseado; si el dispositivo no lo admite, con su mínimo."""
        _, min_period = _activate_client(dev).GetDevicePeriod()
        preferred = max(min_period, TARGET_PERIOD)
        try:
            return self._open(dev, preferred)
        except comtypes.COMError:
            if preferred == min_period:
                raise
            return self._open(dev, min_period)

    def _open(self, dev, period: int):
        fmt = iec61937_ac3_format()
        client = _activate_client(dev)
        try:
            client.Initialize(AUDCLNT_SHAREMODE_EXCLUSIVE, AUDCLNT_STREAMFLAGS_EVENTCALLBACK,
                              period, period, ctypes.addressof(fmt), None)
        except comtypes.COMError as exc:
            if exc.hresult != AUDCLNT_E_BUFFER_SIZE_NOT_ALIGNED:
                raise
            frames = client.GetBufferSize()
            period = int(10_000_000 * frames / SAMPLE_RATE + 0.5)
            client = _activate_client(dev)
            client.Initialize(AUDCLNT_SHAREMODE_EXCLUSIVE, AUDCLNT_STREAMFLAGS_EVENTCALLBACK,
                              period, period, ctypes.addressof(fmt), None)
        return client

    def _run(self) -> None:
        """Todas las referencias COM viven dentro de _render(); al volver de ella ya se
        liberaron, así que CoUninitialize es seguro (liberarlas después provoca un
        cierre forzoso del proceso, código 0xC0000409)."""
        import gc

        kernel32 = ctypes.windll.kernel32
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        event = kernel32.CreateEventW(None, False, False, None)
        priority = _raise_priority()
        self.high_priority = priority is not None
        try:
            self._render(kernel32, event)
        except Exception as exc:  # noqa: BLE001 - nunca dejar morir el hilo sin informar
            if not self._ready.is_set():
                self._error = tr("Error inesperado en el HDMI: {error}", error=str(exc))
            else:
                self.runtime_error = tr("Error inesperado en el HDMI: {error}", error=str(exc))
        finally:
            self._ready.set()
            _restore_priority(priority)
            kernel32.CloseHandle(event)
            gc.collect()
            comtypes.CoUninitialize()

    def _render(self, kernel32, event) -> None:
        client = None
        try:
            try:
                self.device_friendly_name, dev = _find_render_device(self.device_name)
                client = self._initialize(dev)
                client.SetEventHandle(event)
                frames = client.GetBufferSize()
                render = client.GetService(ctypes.byref(IAudioRenderClient._iid_)).QueryInterface(
                    IAudioRenderClient)
            except Iec61937Error as exc:
                self._error = error_text(exc)
                return
            except comtypes.COMError as exc:
                self._error = _explain(exc, self.device_friendly_name or self.device_name)
                return

            self.period_frames = frames
            self.latency_s = frames / SAMPLE_RATE
            block = np.zeros((frames, 2), dtype=np.int16)

            def fill() -> None:
                self._pull(block)
                ptr = render.GetBuffer(frames)
                ctypes.memmove(ptr, block.ctypes.data, frames * FRAME_BYTES)
                render.ReleaseBuffer(frames, 0)

            block[:] = 0
            ptr = render.GetBuffer(frames)  # pre-carga con silencio
            ctypes.memmove(ptr, block.ctypes.data, frames * FRAME_BYTES)
            render.ReleaseBuffer(frames, 0)
            client.Start()
            self._ready.set()
            diagnostics.log("hdmi_abierto", periodo_ms=frames / SAMPLE_RATE * 1000,
                            prioridad_audio=self.high_priority)

            while not self._stop.is_set():
                if kernel32.WaitForSingleObject(event, 200) != 0:
                    continue  # timeout: revisar _stop
                try:
                    fill()
                except comtypes.COMError as exc:
                    self.runtime_error = _explain(exc, self.device_friendly_name)
                    break
        finally:
            if client is not None:
                try:
                    client.Stop()
                except comtypes.COMError:
                    pass
