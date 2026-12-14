"""Punto de entrada. Sin argumentos abre la interfaz gráfica.

Ejemplos:
    python main.py                         (interfaz gráfica)
    python main.py --minimized --autostart (bandeja + audio activo, ideal para el inicio de Windows)
    python main.py --list-devices
    python main.py --list-presets
    python main.py --cli --preset "Cine 5.1" --output analog
    python main.py --cli --preset "Música All-Channel Stereo" --output hdmi --hdmi "nombre del dispositivo"
"""

from __future__ import annotations

import argparse
import sys
import time

from chsr.config import (
    CHANNELS,
    DEFAULT_ANALOG_DEVICE,
    DEFAULT_BLOCKSIZE,
    DEFAULT_CAPTURE_DEVICE,
    DEFAULT_HDMI_DEVICE,
    SAMPLE_RATE,
)
from chsr.engine import AudioEngine, DirectAnalogOutput, HdmiAc3Output, OutputError
from chsr.engine.autodetect import resolve_output
from chsr.engine.devices import DeviceNotFoundError, list_wasapi_devices
from chsr.presets import PresetManager


def _print_devices() -> None:
    for d in list_wasapi_devices():
        print(f"[{d.index:>3}] entrada={d.max_input_channels} salida={d.max_output_channels}  {d.name}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="chsr", description="CHSR - Audio Control (sin argumentos abre la interfaz)")
    p.add_argument("--list-devices", action="store_true", help="Lista dispositivos WASAPI")
    p.add_argument("--list-presets", action="store_true", help="Lista presets")
    p.add_argument("--preset", default="Cine 5.1", help="Preset a cargar")
    p.add_argument("--output", choices=("analog", "hdmi"), default="analog")
    p.add_argument("--capture", default=DEFAULT_CAPTURE_DEVICE, help="Dispositivo virtual a capturar")
    p.add_argument("--analog", default=DEFAULT_ANALOG_DEVICE, help="Salida analógica (vacío = automática)")
    p.add_argument("--hdmi", default=DEFAULT_HDMI_DEVICE, help="Salida HDMI/óptica (vacío = automática)")
    p.add_argument("--blocksize", type=int, default=DEFAULT_BLOCKSIZE)
    p.add_argument("--ffmpeg", help="Ruta a ffmpeg.exe")
    p.add_argument("--transport", choices=("iec61937", "pcm"), default="iec61937",
                   help="Cómo se envía el AC3 al HDMI")
    p.add_argument("--probe-hdmi", action="store_true",
                   help="Comprueba si el HDMI acepta Dolby Digital (IEC 61937)")
    p.add_argument("--cli", action="store_true", help="Ejecuta el motor en consola, sin interfaz")
    p.add_argument("--minimized", action="store_true", help="Interfaz: arrancar en la bandeja")
    p.add_argument("--autostart", action="store_true", help="Interfaz: iniciar el audio al abrir")
    args = p.parse_args(argv)

    from chsr import storage
    from chsr.engine import priority
    storage.migrate_if_needed()   # antes de leer ajustes o abrir el registro
    if not (args.list_devices or args.list_presets or args.probe_hdmi):
        priority.raise_process()  # el audio no debe esperar turno con la CPU al 100 %

    if not (args.cli or args.list_devices or args.list_presets or args.probe_hdmi):
        from chsr.ui.app import run_gui
        from chsr.ui.controller import EngineController

        ctrl = EngineController(capture_device=args.capture, analog_device=args.analog,
                                hdmi_device=args.hdmi, blocksize=args.blocksize)
        preset = args.preset if any(x.startswith("--preset") for x in (argv or sys.argv[1:])) else None
        mode = args.output if any(x.startswith("--output") for x in (argv or sys.argv[1:])) else None
        return run_gui(ctrl, start_hidden=args.minimized, autostart=args.autostart,
                       preset=preset, mode=mode)

    try:
        if args.probe_hdmi:
            from chsr.engine.outputs.wasapi_iec61937 import Iec61937Error, probe_iec61937
            try:
                ok, msg = probe_iec61937(resolve_output("hdmi", args.hdmi))
            except (Iec61937Error, DeviceNotFoundError) as exc:
                ok, msg = False, str(exc)
            print(('OK: ' if ok else 'NO: ') + msg)
            return 0 if ok else 4
        if args.list_devices:
            _print_devices()
            return 0
        manager = PresetManager()
        if args.list_presets:
            print("\n".join(manager.list()))
            return 0
        preset = manager.get(args.preset)
    except (DeviceNotFoundError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    output = (DirectAnalogOutput(args.analog, args.blocksize) if args.output == "analog"
              else HdmiAc3Output(args.hdmi, ffmpeg_path=args.ffmpeg, transport=args.transport))
    engine = AudioEngine(output, args.capture, args.blocksize)
    engine.processor.set_state(preset.mixer, preset.matrix)

    try:
        engine.start()
    except (OutputError, DeviceNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 3

    capture_ms = args.blocksize / SAMPLE_RATE * 1000
    print(f"'{preset.name}' → {output.name}. Ctrl+C para detener.")
    try:
        while True:
            time.sleep(0.5)
            lv = engine.processor.output_meter.snapshot()
            st, ps = output.stats, engine.processor.stats
            meters = " ".join(f"{ch.value}:{db:6.1f}" for ch, db in zip(CHANNELS, lv.peak_db))
            err = f" ERROR: {st.last_error.splitlines()[0]}" if st.last_error else ""
            print(f"\r{meters} | lat≈{capture_ms + output.latency_ms:5.1f} ms "
                  f"dsp={ps.max_process_ms:4.2f} ms cortes={st.underruns}{err}   ",
                  end="", flush=True)
    except KeyboardInterrupt:
        print()
    finally:
        engine.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
