"""Matriz de enrutamiento 6×6: salida[o] = Σ coef[o][i] · entrada[i] (lineal).

Filas = bocinas físicas (salidas), columnas = canales de la fuente (entradas),
ambas en el orden FL FR FC LFE BL BR.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Iterable

from chsr.config import CHANNELS, MAX_MATRIX_COEF, Channel

if TYPE_CHECKING:
    import numpy as np


def _validate_coef(value: Any) -> float:
    try:
        coef = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Coeficiente inválido {value!r}") from exc
    if not math.isfinite(coef) or coef < 0.0 or coef > MAX_MATRIX_COEF:
        raise ValueError(f"El coeficiente debe estar entre 0 y {MAX_MATRIX_COEF}, se recibió {value!r}")
    return coef


class RoutingMatrix:
    def __init__(self, gains: dict[Channel, dict[Channel, float]] | None = None) -> None:
        self._g: dict[Channel, dict[Channel, float]] = {
            o: {i: (1.0 if o == i else 0.0) for i in CHANNELS} for o in CHANNELS
        }
        if gains is not None:
            for o, row in gains.items():
                for i, value in row.items():
                    self.set(o, i, value)

    # --- acceso ---------------------------------------------------------
    def get(self, out: Channel | str, inp: Channel | str) -> float:
        return self._g[Channel(out)][Channel(inp)]

    def set(self, out: Channel | str, inp: Channel | str, value: float) -> None:
        self._g[Channel(out)][Channel(inp)] = _validate_coef(value)

    def row(self, out: Channel | str) -> dict[Channel, float]:
        return dict(self._g[Channel(out)])

    def clear_row(self, out: Channel | str) -> None:
        for i in CHANNELS:
            self._g[Channel(out)][i] = 0.0

    def set_row(self, out: Channel | str, sources: dict[Channel | str, float]) -> None:
        self.clear_row(out)
        for i, value in sources.items():
            self.set(out, i, value)

    def is_identity(self) -> bool:
        return all(self._g[o][i] == (1.0 if o == i else 0.0) for o in CHANNELS for i in CHANNELS)

    def copy(self) -> "RoutingMatrix":
        return RoutingMatrix({o: dict(r) for o, r in self._g.items()})

    def to_numpy(self) -> "np.ndarray":
        """Array (6, 6) float32 con M[o, i]."""
        import numpy as np

        return np.array([[self._g[o][i] for i in CHANNELS] for o in CHANNELS], dtype=np.float32)

    # --- matrices predefinidas -----------------------------------------
    @classmethod
    def identity(cls) -> "RoutingMatrix":
        return cls()

    @classmethod
    def stereo_to_all(cls, center_sub_coef: float = 0.5) -> "RoutingMatrix":
        """Estéreo 2.0 a las 6 bocinas: traseras = frontales, FC/LFE = mezcla FL+FR."""
        m = cls()
        m.set_row(Channel.FL, {Channel.FL: 1.0})
        m.set_row(Channel.FR, {Channel.FR: 1.0})
        m.set_row(Channel.BL, {Channel.FL: 1.0})
        m.set_row(Channel.BR, {Channel.FR: 1.0})
        m.set_row(Channel.FC, {Channel.FL: center_sub_coef, Channel.FR: center_sub_coef})
        m.set_row(Channel.LFE, {Channel.FL: center_sub_coef, Channel.FR: center_sub_coef})
        return m

    @classmethod
    def all_to(cls, target: Channel | str, sources: Iterable[Channel] = CHANNELS) -> "RoutingMatrix":
        """Envía las entradas indicadas a una sola bocina (promediadas); el resto en silencio."""
        srcs = list(sources)
        m = cls()
        for o in CHANNELS:
            m.clear_row(o)
        coef = 1.0 / len(srcs) if srcs else 0.0
        for i in srcs:
            m.set(target, i, coef)
        return m

    # --- serialización --------------------------------------------------
    def to_dict(self) -> dict[str, dict[str, float]]:
        return {o.value: {i.value: v for i, v in r.items()} for o, r in self._g.items()}

    @classmethod
    def from_dict(cls, data: dict[str, dict[str, float]]) -> "RoutingMatrix":
        """Las filas ausentes se mantienen como identidad."""
        m = cls()
        for o_key, row in data.items():
            o = Channel(o_key)
            m.clear_row(o)
            for i_key, value in row.items():
                m.set(o, Channel(i_key), value)
        return m

    def __eq__(self, other: object) -> bool:
        return isinstance(other, RoutingMatrix) and self._g == other._g

    def __repr__(self) -> str:
        return f"RoutingMatrix({self.to_dict()!r})"
