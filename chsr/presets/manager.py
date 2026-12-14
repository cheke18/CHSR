"""Presets de usuario (carpeta presets de los datos, ver chsr/config.py) + presets incluidos de fábrica."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from chsr.config import DEFAULT_PRESETS_DIR, USER_PRESETS_DIR
from chsr.models.preset import Preset


def _slug(name: str) -> str:
    slug = re.sub(r"[^\w\-]+", "_", name.strip().lower(), flags=re.UNICODE).strip("_")
    return slug or "preset"


def _words(name: str) -> set[str]:
    """Palabras sin acentos ni mayúsculas, para buscar «Musica All-Stereo» o «modo noche»."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return set(re.findall(r"[a-z0-9]+", plain.lower()))


class PresetManager:
    def __init__(self, user_dir: Path = USER_PRESETS_DIR, defaults_dir: Path = DEFAULT_PRESETS_DIR):
        self.user_dir = Path(user_dir)
        self.defaults_dir = Path(defaults_dir)

    def _all_files(self) -> list[Path]:
        files: list[Path] = []
        for d in (self.defaults_dir, self.user_dir):
            if d.is_dir():
                files.extend(sorted(d.glob("*.json")))
        return files

    def list(self) -> dict[str, Preset]:
        """Nombre → preset. Los de usuario reemplazan a los de fábrica con el mismo nombre.
        Los archivos corruptos se omiten."""
        result: dict[str, Preset] = {}
        for f in self._all_files():
            try:
                p = Preset.load(f)
            except ValueError:
                continue
            result[p.name] = p
        return result

    def get(self, name: str) -> Preset:
        presets = self.list()
        if name in presets:
            return presets[name]
        wanted = _words(name)
        matches = [p for n, p in presets.items() if wanted and wanted <= _words(n)]
        if len(matches) != 1:
            raise KeyError(f"No existe el preset '{name}'. Disponibles: {', '.join(presets)}")
        return matches[0]

    def save(self, preset: Preset) -> Path:
        path = self.user_dir / f"{_slug(preset.name)}.json"
        preset.save(path)
        return path

    def delete(self, name: str) -> bool:
        path = self.user_dir / f"{_slug(name)}.json"
        if path.is_file():
            path.unlink()
            return True
        return False
