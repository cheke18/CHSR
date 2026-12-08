"""Matemática pura del DSP (sin E/S): conversiones dB y matriz de ganancia efectiva."""

from __future__ import annotations

import numpy as np

from chsr.config import CHANNELS, NUM_CHANNELS
from chsr.models.channel import MixerState
from chsr.models.routing_matrix import RoutingMatrix


def db_to_linear(db: float) -> float:
    """dB → factor lineal de amplitud. -inf → 0."""
    if db == float("-inf"):
        return 0.0
    return float(10.0 ** (db / 20.0))


def linear_to_db(value: np.ndarray | float, floor_db: float = -120.0) -> np.ndarray | float:
    """Amplitud lineal → dBFS, acotado inferiormente a floor_db."""
    floor_lin = 10.0 ** (floor_db / 20.0)
    arr = np.maximum(np.abs(np.asarray(value, dtype=np.float64)), floor_lin)
    result = 20.0 * np.log10(arr)
    return float(result) if np.ndim(result) == 0 else result


def output_gains(mixer: MixerState) -> np.ndarray:
    """Vector (6,) de ganancia lineal por bocina, aplicando Mute/Solo y master."""
    master = 0.0 if mixer.master_mute else db_to_linear(mixer.master_db)
    return np.array(
        [db_to_linear(mixer[ch].gain_db) * master if mixer.is_audible(ch) else 0.0 for ch in CHANNELS],
        dtype=np.float32,
    )


def expand_to_surround(block: np.ndarray) -> np.ndarray:
    """Captura estéreo (n, 2) → (n, 6) con la señal en las frontales."""
    out = np.zeros((len(block), NUM_CHANNELS), dtype=np.float32)
    out[:, :2] = block
    return out


def downmix_stereo(block: np.ndarray) -> np.ndarray:
    """(n, 6) → (n, 2): el centro y las traseras se reparten a -3 dB; sin LFE."""
    k = 0.7071
    out = np.empty((len(block), 2), dtype=np.float32)
    out[:, 0] = block[:, 0] + k * (block[:, 2] + block[:, 4])
    out[:, 1] = block[:, 1] + k * (block[:, 2] + block[:, 5])
    return np.clip(out, -1.0, 1.0, out=out)


def build_gain_matrix(mixer: MixerState, matrix: RoutingMatrix) -> np.ndarray:
    """Matriz efectiva G (6×6) tal que salida = entrada @ G.T.

    G[o, i] = M[o, i] · ganancia_salida[o]. La ganancia se aplica DESPUÉS del
    enrutamiento: el deslizador de cada canal controla la bocina física.
    """
    return (matrix.to_numpy() * output_gains(mixer)[:, None]).astype(np.float32)


def apply_matrix(block: np.ndarray, gain_matrix: np.ndarray) -> np.ndarray:
    """block (n, 6) → (n, 6). Una sola multiplicación BLAS por bloque."""
    if block.ndim != 2 or block.shape[1] != NUM_CHANNELS:
        raise ValueError(f"Se esperaba un bloque (n, {NUM_CHANNELS}), se recibió {block.shape}")
    return block @ gain_matrix.T


def apply_matrix_ramped(block: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Transición lineal de `old` a `new` a lo largo del bloque (evita clics al mover deslizadores)."""
    n = block.shape[0]
    ramp = (np.arange(1, n + 1, dtype=np.float32) / n)[:, None]
    return apply_matrix(block, old) * (1.0 - ramp) + apply_matrix(block, new) * ramp
