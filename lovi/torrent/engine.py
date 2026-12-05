"""Движок торрентов без Qt: libtorrent, список загрузок, память между запусками.

Состояние каждой раздачи лежит в <папка>/<хэш>.resume (внутри и сам список файлов), поэтому
после перезапуска всё продолжается с того же места. Чужие файлы никогда не запускаются."""
import json
import os
import shutil
import tempfile
import time

import libtorrent as lt

from .. import __version__

ROUTERS = "router.bittorrent.com:6881,router.utorrent.com:6881,dht.transmissionbt.com:6881"
STATES = {"checking_files": "Проверяю файлы", "downloading_metadata": "Узнаю, что внутри",
          "downloading": "Качаю", "finished": "Готово", "seeding": "Раздаю",
          "checking_resume_data": "Проверяю"}


def available():
    return True


def stage_of(state, peers, down, error=False, paused=False, queued=False, finished=False):
    """Что сейчас происходит с загрузкой: ключ для анимации."""
    if error:
        return "error"
    if paused:
        return "pause"
    if queued:
        return "queue"
    if state.startswith("checking"):
        return "check"
    if finished:
        return "seed"
    if state == "downloading_metadata":
        return "meta" if peers else "search"
    if not peers:
        return "search"
    return "load" if down >= 1024 else "wait"


def stage_text(stage, progress, state):
    if stage == "check":
        return f"Проверяю, что уже скачано · {progress * 100:.0f}%"
    return {"search": "Шаг 1 из 3 · ищу участников раздачи",
            "meta": "Шаг 2 из 3 · узнаю, что внутри",
            "wait": "Шаг 2 из 3 · подключился, жду данные",
            "load": "Шаг 3 из 3 · качаю"}.get(stage, state)


class Item:
    """Снимок одной загрузки для экрана."""

    def __init__(self, key, status):
        self.key = key
        self.name = status.name or "magnet-ссылка"
        self.progress = status.progress
        self.down, self.up = status.download_payload_rate, status.upload_payload_rate
        self.peers, self.seeds = status.num_peers, status.num_seeds
        self.size, self.done = status.total_wanted, status.total_wanted_done
        self.received, self.sent = status.all_time_download, status.all_time_upload
        self.paused = bool(status.flags & lt.torrent_flags.paused) and \
            not status.flags & lt.torrent_flags.auto_managed
        self.queued = bool(status.flags & lt.torrent_flags.paused) and not self.paused
        self.finished = status.is_finished
        self.sequential = bool(status.flags & lt.torrent_flags.sequential_download)
        self.error = status.errc.message() if status.errc.value() else ""
        self.has_info = status.has_metadata
        # встала в список без выбора файлов и ждёт его: ничего не качает
        self.held = bool(status.flags & lt.torrent_flags.upload_mode
                         and not status.flags & lt.torrent_flags.auto_managed)
        self.folder = status.save_path
        state = str(status.state).rsplit(".", 1)[-1]
        self.state = ("Ошибка" if self.error else "Пауза" if self.paused else
                      "В очереди" if self.queued else STATES.get(state, state))
        if self.finished and not (self.paused or self.error or self.queued):
            self.state = "Раздаю"
        self.stage = stage_of(state, self.peers, self.down, bool(self.error), self.paused,
                              self.queued, self.finished)
        self.label = stage_text(self.stage, self.progress, self.state)
        if self.held:
            self.label = "Выбери, что скачать (двойной клик)" if self.has_info \
                else "Жду список файлов"
            self.paused = False
        self.ratio = self.sent / max(1, self.received or self.done)
        left = self.size - self.done
        self.eta = left / self.down if self.down > 512 and left > 0 else None


def _key(hashes):
    return str(hashes.v1) if hashes.has_v1() else str(hashes.v2)[:40]


def parse(source):
    """magnet-ссылка или путь к .torrent → параметры libtorrent. ValueError, если не вышло."""
    try:
        if source.startswith("magnet:"):
            return lt.parse_magnet_uri(source)
        if os.path.getsize(source) > 50 * 1024 * 1024:
            raise ValueError("слишком большой .torrent")
        return lt.load_torrent_file(source)
    except (RuntimeError, OSError) as error:
        raise ValueError("это не торрент и не magnet-ссылка") from error


def contents(params):
    """(имя, [(путь, размер)]) — пусто, пока у magnet нет метаданных."""
    ti = params.ti
    if ti is None:
        return params.name, []
    layout = ti.layout()
    return ti.name(), [(layout.file_path(i), layout.file_size(i)) for i in range(layout.num_files())]


class Engine:
    def __init__(self, folder, extra=None):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.config = {"down_limit": 0, "up_limit": 0, "stop_seeding": False, "save_path": ""}
        try:
            with open(os.path.join(folder, "settings.json"), encoding="utf-8") as file:
                saved = json.load(file)
            self.config.update({k: v for k, v in saved.items()
                                if k in self.config and type(v) is type(self.config[k])})
        except (OSError, ValueError, AttributeError):
            pass
        settings = {
            "user_agent": f"LOVI/{__version__}",
            "listen_interfaces": "0.0.0.0:6881,[::]:6881",
            "enable_dht": True, "enable_lsd": True, "enable_upnp": True, "enable_natpmp": True,
            "dht_bootstrap_nodes": ROUTERS,
            "alert_mask": lt.alert.category_t.error_notification
            | lt.alert.category_t.storage_notification | lt.alert.category_t.status_notification}
        settings.update(extra or {})
        self.session = lt.session(settings)
        self.handles = {}
        self.apply_limits()
        for name in os.listdir(folder):
            if name.endswith(".resume"):
                try:
                    with open(os.path.join(folder, name), "rb") as file:
                        params = lt.read_resume_data(file.read())
                    self.handles[name[:-7]] = self.session.add_torrent(params)
                except (OSError, RuntimeError):
                    pass
        self.dirty_at = time.monotonic()

    # --- настройки ---
    def set(self, name, value):
        self.config[name] = value
        try:
            with open(os.path.join(self.folder, "settings.json"), "w", encoding="utf-8") as file:
                json.dump(self.config, file, ensure_ascii=False)
        except OSError:
            pass
        self.apply_limits()

    def apply_limits(self):
        self.session.apply_settings({"download_rate_limit": self.config["down_limit"] * 1024,
                                     "upload_rate_limit": self.config["up_limit"] * 1024})

    # --- заглянуть внутрь magnet до добавления ---
    def peek(self, link):
        """Только узнать список файлов: ни одного куска не качаем, в загрузках не показываем."""
        params = parse(link)
        params.save_path = tempfile.mkdtemp(prefix="lovi-peek-")
        params.flags = (params.flags | lt.torrent_flags.upload_mode) \
            & ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
        return self.session.add_torrent(params), params.save_path

    @staticmethod
    def peeked(handle):
        """(описание раздачи или None, имя, [(путь, размер)], участники)"""
        status = handle.status()
        ti = handle.torrent_file()
        if ti is None:
            return None, status.name, [], status.num_peers
        layout = ti.layout()
        return ti, ti.name(), [(layout.file_path(i), layout.file_size(i))
                               for i in range(layout.num_files())], status.num_peers

    def unpeek(self, handle, folder):
        self.session.remove_torrent(handle, lt.session.delete_files)
        shutil.rmtree(folder, ignore_errors=True)

    def known(self, params):
        key = _key(params.ti.info_hashes() if params.ti else params.info_hashes)
        return key if key in self.handles else ""

    def release(self, key, priorities, save_path, paused=False, sequential=False):
        """Загрузка ждала выбора файлов — выбор сделан."""
        handle = self.handles[key]
        handle.prioritize_files(list(priorities))
        if save_path and os.path.abspath(save_path) != os.path.abspath(handle.status().save_path):
            os.makedirs(save_path, exist_ok=True)
            handle.move_storage(save_path)
        if sequential:
            handle.set_flags(lt.torrent_flags.sequential_download)
        handle.unset_flags(lt.torrent_flags.upload_mode)
        self.pause(key) if paused else self.resume(key)

    # --- загрузки ---
    def add(self, params, save_path, priorities=None, paused=False, sequential=False, hold=False):
        """Возвращает ключ. Уже добавленный торрент не дублируется."""
        key = _key(params.ti.info_hashes() if params.ti else params.info_hashes)
        if key in self.handles:
            return key
        os.makedirs(save_path, exist_ok=True)
        params.save_path = save_path
        if priorities:
            params.file_priorities = list(priorities)
        flags = params.flags
        if paused:
            flags = (flags | lt.torrent_flags.paused) & ~lt.torrent_flags.auto_managed
        else:
            flags = (flags | lt.torrent_flags.auto_managed) & ~lt.torrent_flags.paused
        if sequential:
            flags |= lt.torrent_flags.sequential_download
        if hold:  # встаёт в список, но ничего не качает, пока не выберут файлы
            flags = (flags | lt.torrent_flags.upload_mode) \
                & ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
        params.flags = flags
        handle = self.session.add_torrent(params)
        self.handles[key] = handle
        self.keep(key)
        return key

    def pause(self, key):
        handle = self.handles[key]
        handle.unset_flags(lt.torrent_flags.auto_managed)
        handle.pause()
        self.keep(key)

    def resume(self, key):
        handle = self.handles[key]
        handle.clear_error()
        handle.set_flags(lt.torrent_flags.auto_managed)
        handle.resume()
        # после паузы соединения оборваны: не ждём очередного опроса, ищем участников сразу
        for ask in (handle.force_reannounce, handle.force_dht_announce):
            try:
                ask()
            except RuntimeError:
                pass
        self.keep(key)

    def remove(self, key, with_files=False):
        handle = self.handles.pop(key)
        self.session.remove_torrent(handle, lt.session.delete_files if with_files else 0)
        try:
            os.remove(os.path.join(self.folder, key + ".resume"))
        except OSError:
            pass

    def set_sequential(self, key, on):
        flag = lt.torrent_flags.sequential_download
        self.handles[key].set_flags(flag) if on else self.handles[key].unset_flags(flag)
        self.keep(key)

    def recheck(self, key):
        self.handles[key].force_recheck()

    def files(self, key):
        """[(путь, размер, скачано, нужен ли)]"""
        handle = self.handles[key]
        ti = handle.torrent_file()
        if ti is None:
            return []
        layout = ti.layout()
        done = handle.file_progress()
        wanted = list(handle.get_file_priorities())
        return [(layout.file_path(i), layout.file_size(i), done[i] if i < len(done) else 0,
                 bool(wanted[i]) if i < len(wanted) else True)
                for i in range(layout.num_files())
                if not layout.file_flags(i) & lt.file_storage.flag_pad_file]

    def want(self, key, index, on):
        handle = self.handles[key]
        handle.file_priority(index, 4 if on else 0)
        self.keep(key)

    def peers(self, key):
        found = []
        for peer in self.handles[key].get_peer_info()[:200]:
            client = peer.client
            if isinstance(client, bytes):
                client = client.decode("utf-8", "replace")
            found.append((f"{peer.ip[0]}", client, peer.progress, peer.down_speed, peer.up_speed))
        return found

    def snapshot(self):
        found = []
        for key, handle in list(self.handles.items()):
            if handle.is_valid():
                found.append(Item(key, handle.status()))
        return found

    def busy(self):
        """Есть ли что качать прямо сейчас."""
        return any(not (i.finished or i.paused or i.error) for i in self.snapshot())

    # --- память ---
    def keep(self, key):
        handle = self.handles.get(key)
        if handle and handle.is_valid():
            handle.save_resume_data(lt.torrent_handle.save_info_dict)

    def tick(self):
        """Раз в секунду: забрать сообщения движка, сохранить состояние. Возвращает готовые."""
        finished = []
        for alert in self.session.pop_alerts():
            if isinstance(alert, lt.save_resume_data_alert):
                self.write(alert.params)
            elif isinstance(alert, lt.torrent_finished_alert):
                key = next((k for k, h in self.handles.items() if h == alert.handle), None)
                if key:
                    self.keep(key)
                    if alert.handle.status().total_payload_download:
                        finished.append(alert.handle.status().name)
                    if self.config["stop_seeding"]:
                        self.pause(key)
            elif isinstance(alert, lt.metadata_received_alert):
                for key, handle in self.handles.items():
                    if handle == alert.handle:
                        self.keep(key)
        if time.monotonic() - self.dirty_at > 30:
            self.dirty_at = time.monotonic()
            for key, handle in self.handles.items():
                if handle.is_valid() and handle.need_save_resume_data():
                    self.keep(key)
        return finished

    def write(self, params):
        key = _key(params.info_hashes)
        if key not in self.handles:
            return
        path = os.path.join(self.folder, key + ".resume")
        try:
            with open(path + ".part", "wb") as file:
                file.write(lt.write_resume_data_buf(params))
            os.replace(path + ".part", path)
        except OSError:
            pass

    def shutdown(self, wait=4.0):
        """Сохранить всё и остановиться."""
        self.session.pause()
        waiting = 0
        for handle in self.handles.values():
            if handle.is_valid():
                handle.save_resume_data(lt.torrent_handle.save_info_dict)
                waiting += 1
        until = time.monotonic() + wait
        while waiting > 0 and time.monotonic() < until:
            self.session.wait_for_alert(200)
            for alert in self.session.pop_alerts():
                if isinstance(alert, lt.save_resume_data_alert):
                    self.write(alert.params)
                    waiting -= 1
                elif isinstance(alert, lt.save_resume_data_failed_alert):
                    waiting -= 1


def create(source, target, trackers=(), progress=None):
    """Сделать .torrent из файла или папки."""
    source = os.path.abspath(source)
    listing = lt.list_files(source)
    if not listing:
        raise ValueError("внутри нет файлов")
    torrent = lt.create_torrent(listing)
    for tracker in trackers:
        torrent.add_tracker(tracker)
    torrent.set_creator(f"LOVI {__version__}")
    total = max(1, torrent.num_pieces())
    lt.set_piece_hashes(torrent, os.path.dirname(source),
                        lambda piece: progress and progress((piece + 1) / total))
    with open(target, "wb") as file:
        file.write(lt.bencode(torrent.generate()))
    return target
