"""媒体库服务器刷新 V3 插件的轻量单元测试。

不依赖 MoviePilot 宿主：用桩模块替代 app.*，重点验证 Plex 分支只走
HTTP API，不会启动已废弃的 Scanner CLI。
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLUGIN_PATH = REPO_ROOT / "plugins.v3" / "mediaserverrefresh" / "__init__.py"


class _Logger:
    def info(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


class _EventType:
    TransferComplete = "transfer.complete"


class _EventManager:
    def register(self, etype):
        def decorator(func):
            return func
        return decorator


class _RefreshMediaItem:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class _MediaServerHelper:
    services = {}
    kinds = {}

    def get_configs(self):
        return {}

    def get_services(self, name_filters=None):
        if not name_filters:
            return dict(self.services)
        return {k: v for k, v in self.services.items() if k in name_filters}

    def is_media_server(self, service_type, service=None):
        return bool(service and self.kinds.get(id(service)) == service_type)


class _PluginBase:
    def __init__(self):
        pass


def _install_stubs():
    app = types.ModuleType("app")
    app.__path__ = []
    sys.modules["app"] = app

    plugins = types.ModuleType("app.plugins")
    plugins._PluginBase = _PluginBase
    sys.modules["app.plugins"] = plugins

    schemas = types.ModuleType("app.schemas")
    schemas.RefreshMediaItem = _RefreshMediaItem
    sys.modules["app.schemas"] = schemas

    schema_types = types.ModuleType("app.schemas.types")
    schema_types.EventType = _EventType
    sys.modules["app.schemas.types"] = schema_types

    sdk = types.ModuleType("app.sdk")
    sdk.__path__ = []
    sys.modules["app.sdk"] = sdk

    events = types.ModuleType("app.sdk.events")
    events.eventmanager = _EventManager()
    sys.modules["app.sdk.events"] = events

    logging = types.ModuleType("app.sdk.logging")
    logging.logger = _Logger()
    sys.modules["app.sdk.logging"] = logging

    services = types.ModuleType("app.sdk.services")
    services.MediaServerHelper = _MediaServerHelper
    sys.modules["app.sdk.services"] = services


class _Section:
    def __init__(self, key, locations):
        self.key = key
        self.locations = locations


class _Library:
    def __init__(self, sections):
        self._sections = sections

    def sections(self):
        return self._sections


class _PlexServer:
    def __init__(self, sections):
        self.library = _Library(sections)
        self.queries = []

    def query(self, url):
        self.queries.append(url)


class _PlexInstance:
    def __init__(self, server, inactive=False):
        self._server = server
        self._inactive = inactive

    def get_plex(self):
        return self._server

    def is_inactive(self):
        return self._inactive


class _Service:
    def __init__(self, instance, kind="plex"):
        self.instance = instance
        self.kind = kind


class _Event:
    def __init__(self, data):
        self.event_data = data


class _Data:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)

    def get(self, key, default=None):
        return getattr(self, key, default)


class MediaServerRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        spec = importlib.util.spec_from_file_location("msr_plugin", PLUGIN_PATH)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def setUp(self):
        _MediaServerHelper.services = {}
        _MediaServerHelper.kinds = {}

    def _plugin(self, **config):
        plugin = self.module.MediaServerRefresh()
        plugin.init_plugin(config)
        return plugin

    def test_scan_path_uses_directory_for_files(self):
        with tempfile.TemporaryDirectory() as root:
            media_dir = Path(root) / "Movie (2024)"
            media_dir.mkdir()
            media_file = media_dir / "movie.mkv"
            media_file.touch()
            self.assertEqual(self.module.MediaServerRefresh._scan_path(media_dir), media_dir)
            self.assertEqual(self.module.MediaServerRefresh._scan_path(media_file), media_dir)
            self.assertEqual(
                self.module.MediaServerRefresh._scan_path(Path(root) / "missing.mkv"),
                Path(root),
            )

    def test_find_section_prefers_library_ancestor(self):
        section = _Section("7", ["/media/movies"])
        self.assertIs(
            self.module.MediaServerRefresh._find_section(
                [section], Path("/media/movies/Movie (2024)")
            ),
            section,
        )
        self.assertIsNone(
            self.module.MediaServerRefresh._find_section([section], Path("/media/tv/Show"))
        )

    def test_plex_refresh_uses_http_api_only(self):
        section = _Section("3", ["/media/movies"])
        server = _PlexServer([section])
        plugin = self._plugin()
        item = _RefreshMediaItem(target_path=Path("/media/movies/Movie (2024)"))
        plugin._refresh_plex("Plex", _PlexInstance(server), [item])
        self.assertEqual(len(server.queries), 1)
        self.assertTrue(server.queries[0].startswith("/library/sections/3/refresh?path="))
        self.assertIn("Movie+%282024%29", server.queries[0])

    def test_plex_refresh_falls_back_to_all_sections(self):
        server = _PlexServer([_Section("3", ["/media/movies"])])
        plugin = self._plugin()
        item = _RefreshMediaItem(target_path=Path("/media/tv/Show"))
        plugin._refresh_plex("Plex", _PlexInstance(server), [item])
        self.assertEqual(server.queries, ["/library/sections/all/refresh"])

    def test_plex_root_mode_uses_http_api(self):
        server = _PlexServer([])
        plugin = self._plugin(plex_mode="root")
        item = _RefreshMediaItem(target_path=Path("/media/movies/Movie"))
        plugin._refresh_plex("Plex", _PlexInstance(server), [item])
        self.assertEqual(server.queries, ["/library/sections/all/refresh"])

    def test_cooldown_skips_repeated_directory(self):
        server = _PlexServer([_Section("3", ["/media/movies"])])
        plugin = self._plugin(cooldown=60)
        item = _RefreshMediaItem(target_path=Path("/media/movies/Movie"))
        instance = _PlexInstance(server)
        plugin._refresh_plex("Plex", instance, [item])
        plugin._refresh_plex("Plex", instance, [item])
        self.assertEqual(len(server.queries), 1)

    def test_failed_transfer_is_ignored(self):
        server = _PlexServer([_Section("3", ["/media/movies"])])
        service = _Service(_PlexInstance(server))
        _MediaServerHelper.services = {"Plex": service}
        _MediaServerHelper.kinds = {id(service): "plex"}
        plugin = self._plugin(enabled=True)
        event = _Event({"transferinfo": _Data(success=False, target_path="/media/movies/Movie")})
        plugin.refresh(event)
        self.assertEqual(server.queries, [])

    def test_v3_structured_event_triggers_http_refresh(self):
        section = _Section("3", ["/media/movies"])
        server = _PlexServer([section])
        service = _Service(_PlexInstance(server))
        _MediaServerHelper.services = {"Plex": service}
        _MediaServerHelper.kinds = {id(service): "plex"}
        plugin = self._plugin(enabled=True)
        event = _Event(_Data(
            transferinfo=_Data(
                success=True,
                target_diritem=_Data(path="/media/movies/Movie (2024)"),
            ),
            mediainfo=_Data(title="Movie", year=2024, type=None, category=None),
        ))
        plugin.refresh(event)
        self.assertEqual(len(server.queries), 1)
        self.assertTrue(server.queries[0].startswith("/library/sections/3/refresh?path="))

    def test_source_never_invokes_scanner_cli(self):
        source = PLUGIN_PATH.read_text(encoding="utf-8")
        self.assertNotIn("subprocess", source)
        self.assertNotIn("os.system", source)
        self.assertNotIn("Plex Media Scanner.exe", source)


if __name__ == "__main__":
    unittest.main()
