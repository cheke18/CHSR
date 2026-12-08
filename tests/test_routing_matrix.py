import math

import numpy as np
import pytest

from chsr.config import CHANNELS, MAX_MATRIX_COEF, Channel
from chsr.models import MixerState, Preset, RoutingMatrix
from chsr.presets import PresetManager


def test_channel_order_is_windows_smpte():
    assert [c.value for c in CHANNELS] == ["FL", "FR", "FC", "LFE", "BL", "BR"]
    assert [c.index for c in CHANNELS] == [0, 1, 2, 3, 4, 5]


def test_default_is_identity():
    m = RoutingMatrix()
    assert m.is_identity()
    np.testing.assert_array_equal(m.to_numpy(), np.eye(6, dtype=np.float32))


def test_to_numpy_layout_is_out_by_in():
    m = RoutingMatrix()
    m.set("BL", "FL", 0.7)
    a = m.to_numpy()
    assert a.shape == (6, 6) and a.dtype == np.float32
    assert a[Channel.BL.index, Channel.FL.index] == pytest.approx(0.7)


@pytest.mark.parametrize("bad", [-0.1, MAX_MATRIX_COEF + 0.01, math.nan, math.inf, "abc", None])
def test_invalid_coefficients_rejected(bad):
    with pytest.raises(ValueError):
        RoutingMatrix().set("FL", "FL", bad)


def test_unknown_channel_rejected():
    with pytest.raises(ValueError):
        RoutingMatrix().set("SUB", "FL", 1.0)


def test_stereo_to_all():
    m = RoutingMatrix.stereo_to_all()
    assert m.get("BL", "FL") == 1.0 and m.get("BL", "BL") == 0.0
    assert m.get("BR", "FR") == 1.0 and m.get("BR", "BR") == 0.0
    assert m.get("FC", "FL") == 0.5 and m.get("FC", "FR") == 0.5 and m.get("FC", "FC") == 0.0
    assert m.get("LFE", "FL") == 0.5 and m.get("LFE", "LFE") == 0.0


def test_all_to_single_speaker():
    a = RoutingMatrix.all_to("FC").to_numpy()
    assert a.sum(axis=1) == pytest.approx([0, 0, 1, 0, 0, 0])


def test_full_6x6_roundtrip():
    m = RoutingMatrix()
    for oi, o in enumerate(CHANNELS):
        for ii, i in enumerate(CHANNELS):
            m.set(o, i, round((oi * 6 + ii) / 10, 1))
    assert RoutingMatrix.from_dict(m.to_dict()) == m


def test_from_dict_partial_keeps_identity():
    m = RoutingMatrix.from_dict({"BL": {"FL": 1.0}})
    assert m.get("BL", "FL") == 1.0 and m.get("BL", "BL") == 0.0
    assert m.get("FL", "FL") == 1.0 and m.get("LFE", "LFE") == 1.0


def test_copy_is_independent():
    a = RoutingMatrix()
    b = a.copy()
    b.set("FL", "FR", 1.0)
    assert a.is_identity() and not b.is_identity()


# --- Perfiles JSON ----------------------------------------------------------
def test_default_presets_load(tmp_path):
    presets = PresetManager(user_dir=tmp_path).list()
    assert {"Cine 5.1", "Música All-Channel Stereo", "Modo Noche sin Sub"} <= set(presets)
    assert presets["Modo Noche sin Sub"].mixer["LFE"].mute
    assert presets["Música All-Channel Stereo"].matrix == RoutingMatrix.stereo_to_all()


def test_preset_roundtrip(tmp_path):
    mixer = MixerState(master_db=-3)
    mixer["BR"].solo = True
    mixer.set_gain("FC", 4.5)
    p = Preset("Prueba", mixer, RoutingMatrix.stereo_to_all())
    mgr = PresetManager(user_dir=tmp_path, defaults_dir=tmp_path / "none")
    mgr.save(p)
    assert mgr.get("Prueba").to_dict() == p.to_dict()
    assert mgr.delete("Prueba") and "Prueba" not in mgr.list()


def test_corrupt_preset_is_skipped(tmp_path):
    (tmp_path / "roto.json").write_text("{no es json", encoding="utf-8")
    assert PresetManager(user_dir=tmp_path, defaults_dir=tmp_path / "none").list() == {}
