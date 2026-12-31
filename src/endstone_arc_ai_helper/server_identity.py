"""Resolve a stable, human-readable game server name for Hub & MCP registration."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

GENERIC_SERVER_NAMES = frozenset(
    {
        "",
        "endstone",
        "mc",
        "minecraft",
        "dedicated server",
        "minecraft server",
        "bedrock level",
    }
)

_MC_FORMAT_RE = re.compile(r"§.")


def clean_server_name(value: Any) -> str:
    """Convert value to text, strip Minecraft § format codes, and trim whitespace."""
    if value is None:
        return ""
    return _MC_FORMAT_RE.sub("", str(value)).strip()


def is_usable_server_name(value: Any) -> bool:
    """Return True when value is a non-empty, non-generic server name."""
    cleaned = clean_server_name(value)
    return bool(cleaned) and cleaned.lower() not in GENERIC_SERVER_NAMES


def read_server_properties(candidates: Sequence[Path]) -> dict[str, str]:
    """Read key=value entries from the first existing server.properties candidate."""
    for candidate in candidates:
        try:
            path = Path(candidate)
            if not path.is_file():
                continue
            raw = path.read_bytes()
        except OSError:
            continue

        text: str | None = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw.decode("latin-1", errors="replace")

        props: dict[str, str] = {}
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            props[key.strip().lower()] = val.strip()
        return props
    return {}


def _try_get_qq_sync_plugin(server: Any) -> Any:
    pm = getattr(server, "plugin_manager", None)
    if pm is None:
        return None
    getter = getattr(pm, "get_plugin", None)
    if not callable(getter):
        return None
    try:
        return getter("arc_qq_sync_astrbot")
    except Exception:
        return None


def _read_qq_sync_server_name_from_plugin(plug: Any) -> str:
    if plug is None:
        return ""
    cfg_mgr = getattr(plug, "config_manager", None)
    if cfg_mgr is not None:
        get_cfg = getattr(cfg_mgr, "get_config", None)
        if callable(get_cfg):
            try:
                val = get_cfg("server_name", "")
                if is_usable_server_name(val):
                    return clean_server_name(val)
            except Exception:
                pass
    try:
        val = getattr(plug, "server_name", "")
        if is_usable_server_name(val):
            return clean_server_name(val)
    except Exception:
        pass
    return ""


def _read_qq_sync_server_name_from_file(config_folder: str | Path | None) -> str:
    if not config_folder:
        return ""
    cfg_path = Path(config_folder).parent / "arc_qq_sync_astrbot" / "config.json"
    try:
        if not cfg_path.is_file():
            return ""
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return ""
    if not isinstance(data, Mapping):
        return ""
    val = data.get("server_name")
    if is_usable_server_name(val):
        return clean_server_name(val)
    return ""


def _server_properties_candidates(
    config_folder: str | Path | None,
    cwd: str | Path | None,
) -> list[Path]:
    candidates: list[Path] = []
    if config_folder:
        candidates.append(Path(config_folder).parent.parent / "server.properties")
    candidates.append(Path(cwd if cwd is not None else os.getcwd()) / "server.properties")
    return candidates


def resolve_game_server_name(
    chat_config: Mapping[str, Any] | None,
    *,
    server: Any = None,
    config_folder: str | Path | None = None,
    cwd: str | Path | None = None,
) -> tuple[str, str]:
    """Resolve ``(server_name, source)`` with priority across config, QQ Sync, and BDS.

    Priority:
        1. Explicit ``chat_config["server_name"]``.
        2. Live sibling ``arc_qq_sync_astrbot`` plugin.
        3. Sibling ``plugins/arc_qq_sync_astrbot/config.json``.
        4. ``server.properties`` ``server-name``.
        5. Live ``server`` attributes (``motd``, ``level_name``, ``name``, ``level.name``).
        6. Port fallback (``mc-<port>`` or ``mc``).
    """
    # 1. Explicit chat_config.json
    if isinstance(chat_config, Mapping):
        explicit = clean_server_name(chat_config.get("server_name"))
        if explicit:
            return explicit, "chat_config.json"

    # 2. Live sibling arc_qq_sync_astrbot plugin
    qq_plug = _try_get_qq_sync_plugin(server)
    from_plug = _read_qq_sync_server_name_from_plugin(qq_plug)
    if from_plug:
        return from_plug, "arc_qq_sync_astrbot"

    # 3. Sibling arc_qq_sync_astrbot/config.json
    from_file = _read_qq_sync_server_name_from_file(config_folder)
    if from_file:
        return from_file, "arc_qq_sync_astrbot/config.json"

    # 4. server.properties server-name
    props = read_server_properties(_server_properties_candidates(config_folder, cwd))
    prop_name = props.get("server-name")
    if is_usable_server_name(prop_name):
        return clean_server_name(prop_name), "server.properties"

    # 5. Live server attributes
    if server is not None:
        level_obj = getattr(server, "level", None)
        candidates = (
            getattr(server, "motd", None),
            getattr(server, "level_name", None),
            getattr(server, "name", None),
            getattr(level_obj, "name", None) if level_obj is not None else None,
        )
        for cand in candidates:
            if is_usable_server_name(cand):
                return clean_server_name(cand), "server"

    # 6. Port fallback
    port = 0
    if server is not None:
        try:
            port = int(getattr(server, "port", 0) or 0)
        except Exception:
            port = 0
    if port <= 0 and props.get("server-port"):
        try:
            port = int(props["server-port"])
        except Exception:
            port = 0
    if port > 0:
        return f"mc-{port}", "fallback"
    return "mc", "fallback"
