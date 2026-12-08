import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from chsr import i18n


@pytest.fixture(autouse=True)
def spanish(monkeypatch):
    """Las pruebas no dependen del idioma de Windows."""
    monkeypatch.setattr(i18n, "system_language", lambda: "es")
    i18n.set_language("es")
    yield
    i18n.set_language("es")
