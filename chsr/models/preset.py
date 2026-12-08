"""Preset = estado del mezclador + matriz + dispositivo opcional, en JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from chsr.models.channel import MixerState
from chsr.models.routing_matrix import RoutingMatrix

PRESET_FORMAT_VERSION = 1


@dataclass
class Preset:
    name: str
    mixer: MixerState = field(default_factory=MixerState)
    matrix: RoutingMatrix = field(default_factory=RoutingMatrix.identity)
    device: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("El preset necesita un nombre no vacío")
        self.name = self.name.strip()

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": PRESET_FORMAT_VERSION,
            "name": self.name,
            "device": self.device,
            "mixer": self.mixer.to_dict(),
            "matrix": self.matrix.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Preset":
        version = data.get("version", PRESET_FORMAT_VERSION)
        if version > PRESET_FORMAT_VERSION:
            raise ValueError(f"Versión de preset no soportada: {version}")
        return cls(
            name=data["name"],
            mixer=MixerState.from_dict(data.get("mixer", {})),
            matrix=RoutingMatrix.from_dict(data["matrix"]) if "matrix" in data else RoutingMatrix(),
            device=data.get("device"),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "Preset":
        return cls.from_dict(json.loads(text))

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Preset":
        try:
            return cls.from_json(path.read_text(encoding="utf-8"))
        except (KeyError, json.JSONDecodeError) as exc:
            raise ValueError(f"Preset corrupto en {path}: {exc}") from exc
