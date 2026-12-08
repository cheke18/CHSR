"""Capa de audio: DSP central + backends de salida intercambiables."""

from chsr.engine.dsp_math import (
    apply_matrix,
    build_gain_matrix,
    db_to_linear,
    linear_to_db,
    output_gains,
)
from chsr.engine.dsp_processor import AudioEngine, DspProcessor
from chsr.engine.meters import LevelMeter, LevelSnapshot
from chsr.engine.outputs import (
    AudioOutputBackend,
    DirectAnalogOutput,
    HdmiAc3Output,
    OutputError,
)
from chsr.engine.ring_buffer import FrameRingBuffer

__all__ = [
    "apply_matrix",
    "build_gain_matrix",
    "db_to_linear",
    "linear_to_db",
    "output_gains",
    "AudioEngine",
    "DspProcessor",
    "LevelMeter",
    "LevelSnapshot",
    "AudioOutputBackend",
    "DirectAnalogOutput",
    "HdmiAc3Output",
    "OutputError",
    "FrameRingBuffer",
]
