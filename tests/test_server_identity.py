import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace


def _load_server_identity():
    path = Path(__file__).resolve().parents[1] / "src" / "endstone_arc_ai_helper" / "server_identity.py"
    spec = importlib.util.spec_from_file_location("server_identity", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


si = _load_server_identity()


class _FakePluginManager:
    def __init__(self, plugins):
        self._plugins = plugins

    def get_plugin(self, name):
        return self._plugins.get(name)


class _FakeConfigManager:
    def __init__(self, data):
        self._data = data

    def get_config(self, key, default=""):
        return self._data.get(key, default)


def test_explicit_chat_config_overrides_everything(tmp_path):
    plugins_dir = tmp_path / "plugins"
    qq_dir = plugins_dir / "arc_qq_sync_astrbot"
    qq_dir.mkdir(parents=True)
    (qq_dir / "config.json").write_text(json.dumps({"server_name": "QQ服"}), encoding="utf-8")
    (tmp_path / "server.properties").write_text("server-name=Props服\n", encoding="utf-8")
    qq_plug = SimpleNamespace(config_manager=_FakeConfigManager({"server_name": "LiveQQ服"}), server_name="LiveQQ服")
    server = SimpleNamespace(name="Endstone", port=19132, plugin_manager=_FakePluginManager({"arc_qq_sync_astrbot": qq_plug}))
    name, source = si.resolve_game_server_name(
        {"server_name": " §l手动服 "},
        server=server,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    )
    assert (name, source) == ("手动服", "chat_config.json")


def test_reads_live_qq_sync_plugin_before_file_and_props(tmp_path):
    plugins_dir = tmp_path / "plugins"
    qq_dir = plugins_dir / "arc_qq_sync_astrbot"
    qq_dir.mkdir(parents=True)
    (qq_dir / "config.json").write_text(json.dumps({"server_name": "FileQQ服"}), encoding="utf-8")
    (tmp_path / "server.properties").write_text("server-name=Props服\n", encoding="utf-8")

    # via config_manager
    qq_plug = SimpleNamespace(config_manager=_FakeConfigManager({"server_name": "LiveQQ服"}), server_name="PropName")
    server = SimpleNamespace(name="Endstone", port=19132, plugin_manager=_FakePluginManager({"arc_qq_sync_astrbot": qq_plug}))
    assert si.resolve_game_server_name(
        {"server_name": ""},
        server=server,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    ) == ("LiveQQ服", "arc_qq_sync_astrbot")

    # via server_name property when config_manager is blank
    qq_plug2 = SimpleNamespace(config_manager=_FakeConfigManager({"server_name": ""}), server_name="PropQQ服")
    server2 = SimpleNamespace(name="Endstone", port=19132, plugin_manager=_FakePluginManager({"arc_qq_sync_astrbot": qq_plug2}))
    assert si.resolve_game_server_name(
        {},
        server=server2,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    ) == ("PropQQ服", "arc_qq_sync_astrbot")


def test_reads_sibling_qq_sync_config_file_when_plugin_not_loaded(tmp_path):
    plugins_dir = tmp_path / "plugins"
    qq_dir = plugins_dir / "arc_qq_sync_astrbot"
    qq_dir.mkdir(parents=True)
    (qq_dir / "config.json").write_text(json.dumps({"server_name": "Better Bedrock Beta"}), encoding="utf-8")
    (tmp_path / "server.properties").write_text("server-name=Props服\n", encoding="utf-8")
    server = SimpleNamespace(name="Endstone", port=19132, plugin_manager=_FakePluginManager({}))
    assert si.resolve_game_server_name(
        {"server_name": ""},
        server=server,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    ) == ("Better Bedrock Beta", "arc_qq_sync_astrbot/config.json")


def test_reads_server_properties_and_strips_format_codes(tmp_path):
    plugins_dir = tmp_path / "plugins"
    (plugins_dir / "arc_ai_helper").mkdir(parents=True)
    (tmp_path / "server.properties").write_text("# comment\nserver-name=§l§6我的服\nserver-port=19140\n", encoding="utf-8")
    server = SimpleNamespace(name="Endstone", port=19132)
    assert si.resolve_game_server_name(
        {"server_name": ""},
        server=server,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path / "other",
    ) == ("我的服", "server.properties")


def test_skips_endstone_generic_name_and_falls_back_to_port(tmp_path):
    plugins_dir = tmp_path / "plugins"
    (plugins_dir / "arc_ai_helper").mkdir(parents=True)
    (tmp_path / "server.properties").write_text("server-name=Dedicated Server\nserver-port=19145\n", encoding="utf-8")

    server_with_port = SimpleNamespace(name="Endstone", motd="", level_name="Bedrock level", port=19150)
    assert si.resolve_game_server_name(
        {"server_name": ""},
        server=server_with_port,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    ) == ("mc-19150", "fallback")

    server_no_port = SimpleNamespace(name="Endstone", motd="Endstone", level_name="Bedrock level", port=0)
    assert si.resolve_game_server_name(
        {"server_name": ""},
        server=server_no_port,
        config_folder=plugins_dir / "arc_ai_helper",
        cwd=tmp_path,
    ) == ("mc-19145", "fallback")
