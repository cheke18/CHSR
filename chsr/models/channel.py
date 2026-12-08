"""Estado del mezclador: ganancia, mute y solo por canal de salida + master."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from chsr.config import CHANNELS, MAX_GAIN_DB, MIN_GAIN_DB, Channel


def _validate_db(value: Any, what: str) -> float:
    try:
        db = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{what}: valor de dB inválido {value!r}") from exc
    if not math.isfinite(db):
        raise ValueError(f"{what}: el valor de dB debe ser finito, se recibió {value!r}")
    return max(MIN_GAIN_DB, min(MAX_GAIN_DB, db))


@dataclass
class ChannelState:
    """Estado de una bocina física (canal de salida)."""

    gain_db: float = 0.0
    mute: bool = False
    solo: bool = False

    def __post_init__(self) -> None:
        self.gain_db = _validate_db(self.gain_db, "gain_db")
        self.mute = bool(self.mute)
        self.solo = bool(self.solo)

    def to_dict(self) -> dict[str, Any]:
        return {"gain_db": self.gain_db, "mute": self.mute, "solo": self.solo}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChannelState":
        return cls(
            gain_db=data.get("gain_db", 0.0),
            mute=data.get("mute", False),
            solo=data.get("solo", False),
        )


@dataclass
class MixerState:
    """Estado completo del mezclador de 6 canales."""

    channels: dict[Channel, ChannelState] = field(
        default_factory=lambda: {ch: ChannelState() for ch in CHANNELS}
    )
    master_db: float = 0.0
    master_mute: bool = False

    def __post_init__(self) -> None:
        self.master_db = _validate_db(self.master_db, "master_db")
        normalized: dict[Channel, ChannelState] = {}
        for ch in CHANNELS:
            normalized[ch] = self.channels.get(ch, ChannelState())
        extra = set(self.channels) - set(CHANNELS)
        if extra:
            raise ValueError(f"Canales desconocidos: {sorted(map(str, extra))}")
        self.channels = normalized

    def __getitem__(self, ch: Channel | str) -> ChannelState:
        return self.channels[Channel(ch)]

    def set_gain(self, ch: Channel | str, gain_db: float) -> None:
        self.channels[Channel(ch)].gain_db = _validate_db(gain_db, f"gain_db[{ch}]")

    def set_master(self, gain_db: float) -> None:
        self.master_db = _validate_db(gain_db, "master_db")

    @property
    def any_solo(self) -> bool:
        return any(state.solo for state in self.channels.values())

    def is_audible(self, ch: Channel | str) -> bool:
        """Regla de Mute/Solo: Mute siempre gana; si hay algún Solo,
        solo suenan los canales con Solo activo."""
        state = self.channels[Channel(ch)]
        if state.mute:
            return False
        if self.any_solo:
            return state.solo
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "master_db": self.master_db,
            "master_mute": self.master_mute,
            "channels": {ch.value: st.to_dict() for ch, st in self.channels.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MixerState":
        raw = data.get("channels", {})
        channels = {Channel(k): ChannelState.from_dict(v) for k, v in raw.items()}
        return cls(channels=channels, master_db=data.get("master_db", 0.0),
                   master_mute=bool(data.get("master_mute", False)))
