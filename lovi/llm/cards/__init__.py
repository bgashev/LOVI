"""Живые плашки чата «B · Линза»: плеер, торрент, запись экрана, телефон, обрезка, проявка, паспорт трека.

Одна точка входа: build(имя, made, page). В made лежит только то, что переживает перезапуск
(пути и настройки); сами плашки ничего не запускают при открытии старого разговора."""
import importlib

WHERE = {"player": ("player", "PlayerCard"), "torrent": ("torrent", "TorrentCard"),
         "record": ("record", "RecordCard"), "phone": ("phone", "PhoneCard"),
         "trim": ("trim", "TrimCard"), "develop": ("develop", "DevelopCard"),
         "track": ("track", "TrackCard"), "tool": ("tool", "ToolCard"),
         "settings": ("tool", "SettingsCard"), "dictate": ("tool", "DictateCard"),
         "hotkey": ("hotkey", "HotKeyCard"),
         "switches": ("control", "SwitchCard"), "locker": ("control", "LockerCard"),
         "scripts": ("control", "ScriptsCard")}


def __getattr__(name):
    if name == "PlayerCard":     # класс нужен чату, чтобы найти открытый плеер
        from .player import PlayerCard
        return PlayerCard
    raise AttributeError(name)


def build(name, made, page):
    module, cls = WHERE[name]
    fresh = bool(made.pop("fresh", False))   # свежая просьба — можно играть, писать, включать
    return getattr(importlib.import_module(f".{module}", __name__), cls)(made, page, fresh)
