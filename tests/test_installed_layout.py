"""
Regression tests for issues seen only in the installed (frozen) app:

  * YT→Stems reported ALL dependencies missing and failed with HTTP 403
  * Ctrl+1..9 toggled a different stem than the Nth strip on screen
  * Speech recognition never worked in the native desktop window

Covers: app_base_dirs / bundled lookups from {app}\\web\\, probe_python,
_js_runtime_opts, MixerBackend.state()["order"], HotkeyBackend._key_str,
SpeechBackend matching, asset download root.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


# ── Desktop exe lives in {app}\web\, runtime files in {app}\ ─────────────────

@pytest.fixture
def frozen_desktop_exe(monkeypatch, tmp_path):
    """Installed layout: {app}\\web\\ConductorSBNDesktop.exe + {app}\\python_env\\."""
    app = tmp_path / "ConductorSBN"
    web = app / "web"
    web.mkdir(parents=True)
    exe = web / "ConductorSBNDesktop.exe"
    exe.touch()
    (app / "python_env").mkdir()
    (app / "python_env" / "python.exe").touch()
    (app / "ffmpeg").mkdir()
    (app / "ffmpeg" / "ffmpeg.exe").touch()
    (app / "ffmpeg" / "ffprobe.exe").touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    return app


class TestInstalledDesktopLayout:
    def test_bundled_python_found_one_level_up(self, frozen_desktop_exe):
        from core.python_env import get_bundled_python
        assert get_bundled_python() == str(frozen_desktop_exe / "python_env" / "python.exe")

    def test_bundled_ffmpeg_found_one_level_up(self, frozen_desktop_exe):
        from core.dependency_manager import get_bundled_ffmpeg
        found = get_bundled_ffmpeg()
        assert found is not None
        assert found[0] == frozen_desktop_exe / "ffmpeg" / "ffmpeg.exe"

    def test_exe_dir_takes_priority(self, frozen_exe_env):
        from core.python_env import app_base_dirs, get_bundled_python
        assert app_base_dirs()[0] == str(frozen_exe_env)
        assert get_bundled_python() == str(frozen_exe_env / "python_env" / "python.exe")


# ── Dependency status must come from the stems interpreter ──────────────────

class TestProbePython:
    def test_reports_modules_of_target_interpreter(self, tmp_home):
        from core.dependency_manager import probe_python
        res = probe_python(sys.executable, ["json", "_conductor_fake_module_xyz"])
        assert res is not None
        assert res["modules"] == {"json": True, "_conductor_fake_module_xyz": False}
        assert "yt_dlp_version" in res

    def test_overlay_dir_is_searched_first(self, tmp_home):
        from core.dependency_manager import get_ytdlp_overlay_dir, probe_python
        overlay = get_ytdlp_overlay_dir()
        overlay.mkdir(parents=True)
        (overlay / "_conductor_overlay_mod.py").write_text("")
        res = probe_python(sys.executable, ["_conductor_overlay_mod"])
        assert res["modules"]["_conductor_overlay_mod"] is True

    def test_unrunnable_interpreter_returns_none(self, tmp_path):
        from core.dependency_manager import probe_python
        assert probe_python(str(tmp_path / "nope.exe"), ["json"]) is None


# ── yt-dlp JS runtime (the HTTP 403 cause) ──────────────────────────────────

class TestJsRuntimeOpts:
    def test_deno_package_binary_is_passed_explicitly(self, monkeypatch, tmp_path):
        from core import yt_to_stems
        deno_exe = tmp_path / "deno.exe"
        deno_exe.touch()
        monkeypatch.setitem(sys.modules, "deno",
                            SimpleNamespace(find_deno_bin=lambda: str(deno_exe)))
        monkeypatch.setitem(sys.modules, "yt_dlp_ejs", SimpleNamespace())
        monkeypatch.setattr(yt_to_stems.shutil, "which", lambda name: None)
        opts = yt_to_stems._js_runtime_opts()
        assert opts == {"js_runtimes": {"deno": {"path": str(deno_exe)}}}

    def test_node_on_path_used_and_remote_solver_allowed_without_ejs(self, monkeypatch):
        from core import yt_to_stems
        monkeypatch.setitem(sys.modules, "deno", None)        # import fails
        monkeypatch.setitem(sys.modules, "yt_dlp_ejs", None)  # import fails
        monkeypatch.setattr(yt_to_stems.shutil, "which",
                            lambda name: r"C:\node\node.exe" if name == "node" else None)
        opts = yt_to_stems._js_runtime_opts()
        assert opts["js_runtimes"] == {"node": {"path": r"C:\node\node.exe"}}
        assert opts["remote_components"] == ["ejs:github"]

    def test_bundled_ffmpeg_satisfies_check_without_path(self, monkeypatch, tmp_path):
        from core import yt_to_stems
        ff = (tmp_path / "ffmpeg.exe", tmp_path / "ffprobe.exe")
        monkeypatch.setattr(yt_to_stems, "get_bundled_ffmpeg", lambda: ff)
        monkeypatch.setattr(yt_to_stems.shutil, "which", lambda name: None)
        assert yt_to_stems._ensure_ffmpeg() is True

    def test_no_ffmpeg_anywhere_fails_check(self, monkeypatch):
        from core import yt_to_stems
        monkeypatch.setattr(yt_to_stems, "get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr(yt_to_stems.shutil, "which", lambda name: None)
        monkeypatch.setitem(sys.modules, "static_ffmpeg", None)
        assert yt_to_stems._ensure_ffmpeg() is False

    def test_no_runtime_returns_empty(self, monkeypatch):
        from core import yt_to_stems
        monkeypatch.setitem(sys.modules, "deno", None)
        monkeypatch.setattr(yt_to_stems.shutil, "which", lambda name: None)
        assert yt_to_stems._js_runtime_opts() == {}


# ── Ctrl+N ↔ strip order ─────────────────────────────────────────────────────

class _FakeMixer:
    _running = True
    _scene_config = {"name": "x"}
    _master_volume = 0.8
    clock = SimpleNamespace(bpm=120)

    def __init__(self, names):
        self._names = names

    def get_stem_names(self):
        return list(self._names)

    def get_stem_status(self):
        return {n: {"volume": 0.5, "muted": False} for n in self._names}

    def get_current_scene_name(self):
        return "x"


class TestMixerOrder:
    def test_state_exposes_backend_stem_order(self, monkeypatch):
        from gui_web.backend import MixerBackend
        names = ["vocals", "drums", "bass", "other"]   # Demucs order, not alphabetical
        monkeypatch.setattr(MixerBackend, "get", classmethod(lambda cls: _FakeMixer(names)))
        monkeypatch.setattr(MixerBackend, "_scene_mgr", None)
        assert MixerBackend.state()["order"] == names


class TestHotkeyKeyStr:
    @pytest.mark.parametrize("vk,expected", [(49, "1"), (54, "6"), (57, "9"), (97, "1")])
    def test_digits_resolved_by_vk_even_with_control_char(self, vk, expected):
        from gui_web.backend import HotkeyBackend
        # Ctrl+6 can report char "\x1e" on some layouts; vk must win.
        key = SimpleNamespace(vk=vk, char="\x1e")
        assert HotkeyBackend._key_str(key) == expected

    def test_ctrl_letter_control_char_recovered(self):
        from gui_web.backend import HotkeyBackend
        assert HotkeyBackend._key_str(SimpleNamespace(vk=81, char="\x11")) == "q"


# ── Offline speech ───────────────────────────────────────────────────────────

class TestSpeechMatching:
    @pytest.fixture
    def speech(self, monkeypatch):
        from gui_web import backend
        fired: list[str] = []
        monkeypatch.setattr(backend.SoundBackend, "pads", classmethod(
            lambda cls: {"F": {"key": "F", "name": "Fireball", "file": "", "volume": 1}}))
        monkeypatch.setattr(backend.SoundBackend, "keywords", classmethod(
            lambda cls: [{"phrase": "dragon roar", "file": "", "volume": 1}]))
        monkeypatch.setattr(backend.SoundBackend, "trigger", classmethod(
            lambda cls, n: fired.append(n) or True))
        events: list[dict] = []
        monkeypatch.setattr(backend.SpeechBackend, "_heard_cbs", [events.append])
        return backend.SpeechBackend, fired, events

    def test_pad_name_triggers_once_per_utterance(self, speech):
        sb, fired, events = speech
        seen: set = set()
        sb._handle("cast a fireball", seen, final=False)
        sb._handle("cast a fireball now", seen, final=True)
        assert fired == ["Fireball"]
        assert events[0]["key"] == "F"

    def test_keyword_phrase_triggers(self, speech):
        sb, fired, _ = speech
        sb._handle("i hear a dragon roar", set())
        assert fired == ["dragon roar"]

    def test_partial_word_does_not_match(self, speech):
        sb, fired, _ = speech
        sb._handle("fireballs everywhere", set())
        assert fired == []


class TestBackendConfigFiles:
    def test_user_config_seeded_from_bundled_default(self, monkeypatch, tmp_path):
        from gui_web import backend
        bundled = tmp_path / "_internal" / "config"
        bundled.mkdir(parents=True)
        (bundled / "soundboard_config.yaml").write_text("bindings: {}\n")
        user = tmp_path / "home" / "ConductorSBN" / "config"
        monkeypatch.setattr(backend, "_DEFAULT_CONFIG_DIR", bundled)
        monkeypatch.setattr(backend, "_CONFIG_DIR", user)
        path = backend._config_file("soundboard_config.yaml")
        assert path == user / "soundboard_config.yaml"
        assert path.read_text() == "bindings: {}\n"

    def test_existing_user_config_not_overwritten(self, monkeypatch, tmp_path):
        from gui_web import backend
        bundled = tmp_path / "b"
        bundled.mkdir()
        (bundled / "sound_config.yaml").write_text("default")
        user = tmp_path / "u"
        user.mkdir()
        (user / "sound_config.yaml").write_text("edited")
        monkeypatch.setattr(backend, "_DEFAULT_CONFIG_DIR", bundled)
        monkeypatch.setattr(backend, "_CONFIG_DIR", user)
        assert backend._config_file("sound_config.yaml").read_text() == "edited"


class TestAssetDownloadRoot:
    def test_frozen_downloads_go_to_user_dir(self, frozen_exe_env, tmp_home):
        from core.asset_manager import get_download_root
        assert get_download_root() == tmp_home / "ConductorSBN"

    def test_installer_bundled_asset_found_from_web_subdir(
            self, frozen_desktop_exe, tmp_home, monkeypatch):
        from core import asset_manager
        monkeypatch.setattr(asset_manager, "get_app_root",
                            lambda: frozen_desktop_exe / "web" / "_internal")
        spec = next(a for a in asset_manager.APP_ASSETS if a.key == "vosk_model")
        target = frozen_desktop_exe / spec.dest_dir          # {app}\vosk-model-…
        target.mkdir()
        (target / "README").write_text("x")
        assert asset_manager.find_asset_dir(spec) == target

    def test_asset_found_in_user_dir(self, frozen_exe_env, tmp_home, monkeypatch):
        from core import asset_manager
        monkeypatch.setattr(asset_manager, "get_app_root", lambda: frozen_exe_env)
        spec = next(a for a in asset_manager.APP_ASSETS if a.key == "vosk_model")
        target = tmp_home / "ConductorSBN" / spec.dest_dir
        target.mkdir(parents=True)
        (target / "README").write_text("x")
        assert asset_manager.find_asset_dir(spec) == target
