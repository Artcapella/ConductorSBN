"""The scene library and saved config must work after cloning to another PC."""

import json
from pathlib import Path

import numpy as np
import pytest

sf = pytest.importorskip("soundfile")

from core.portable_paths import from_portable, to_portable
from tools.prepare_stems import compress_scenes

ROOT = Path(__file__).parent.parent


@pytest.fixture
def server(tmp_path, monkeypatch):
    from gui_web import server
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(server, "_SCENES_LIB_DIR", tmp_path / "assets/music/scenes")
    monkeypatch.setattr(server, "STEMS_OUTPUT", tmp_path / "stems_output")
    monkeypatch.setattr(server, "_MOTIF_CONFIG_PATH", tmp_path / "config/motif_stems.yaml")
    return server


def _make_scene(folder: Path, subtype: str = "PCM_16") -> np.ndarray:
    folder.mkdir(parents=True)
    audio = np.random.default_rng(0).integers(-20000, 20000, (4410, 2), dtype=np.int16)
    for name in ("bass", "drums"):
        sf.write(str(folder / f"{name}.wav"), audio, 44100, subtype=subtype)
    (folder / "scene.json").write_text(json.dumps(
        {"name": "T", "stems": {n: {"file": f"{n}.wav"} for n in ("bass", "drums")}}))
    return audio


def test_portable_path_round_trip(tmp_path):
    inside = tmp_path / "assets" / "x"
    assert to_portable(str(inside), tmp_path) == "assets/x"
    assert Path(from_portable("assets/x", tmp_path)) == inside
    outside = str(tmp_path.parent / "elsewhere")
    assert to_portable(outside, tmp_path) == outside
    assert from_portable(outside, tmp_path) == outside


def test_motif_saved_on_another_pc_is_found_by_scene_id(server, tmp_path):
    scene = tmp_path / "assets/music/scenes/Song"
    _make_scene(scene)
    server._save_motifs([{"scene_id": "Song", "stem_id": "bass",
                          "scene_dir": r"Z:\old-pc\scenes\Song"}])
    assert Path(server._load_motifs()[0]["scene_dir"]) == scene


def test_motif_config_stores_relative_paths(server, tmp_path):
    scene = tmp_path / "assets/music/scenes/Song"
    _make_scene(scene)
    server._save_motifs([{"scene_id": "Song", "stem_id": "bass", "scene_dir": str(scene)}])
    assert "scene_dir: assets/music/scenes/Song" in server._MOTIF_CONFIG_PATH.read_text()


def test_compress_is_lossless_and_scene_still_loads(server, tmp_path):
    scene = tmp_path / "scenes" / "Song"
    audio = _make_scene(scene)
    assert compress_scenes(str(tmp_path / "scenes"))
    assert not list(scene.glob("*.wav"))
    decoded, _ = sf.read(str(scene / "bass.flac"), dtype="int16")
    assert np.array_equal(decoded, audio)
    assert server._list_songs(str(tmp_path / "scenes"))[0]["stems"] == ["bass", "drums"]

    pytest.importorskip("sounddevice")
    from adaptive_mixer import AdaptiveMixer
    mixer = AdaptiveMixer()
    mixer.load_scene(str(scene))
    assert sorted(mixer.get_stem_names()) == ["bass", "drums"]


def test_compress_keeps_float_wavs(tmp_path):
    scene = tmp_path / "Song"
    _make_scene(scene, subtype="FLOAT")
    assert not compress_scenes(str(scene))
    assert len(list(scene.glob("*.wav"))) == 2


def test_bundled_stems_are_all_reachable_from_scene_json():
    """A stem file that scene.json does not name would silently never play."""
    for config in (ROOT / "assets/music/scenes").glob("*/scene.json"):
        named = {s["file"] for s in
                 json.loads(config.read_text(encoding="utf-8"))["stems"].values()}
        on_disk = {f.name for f in config.parent.iterdir() if f.suffix in (".wav", ".flac")}
        assert on_disk and on_disk <= named, config.parent.name
