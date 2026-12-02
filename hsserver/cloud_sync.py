"""Export completed Battlegrounds games as browser board timelines and sync them."""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import catalog as c
from .combatblocks import TAG_BACON_IN_COMBAT_PHASE
from .gamestate import GameState
from .proto import decode
from .recording import game_id, load, recordings
from .training import extract

CARD_ID = re.compile(r"[A-Za-z0-9_]{1,80}\Z")
MAX_BYTES = 8 * 1024 * 1024
log = logging.getLogger("cloud_sync")


def timeline(path: Path) -> dict | None:
    rec = load(path)
    if c.is_local_session(rec) or not c.is_battlegrounds(rec):
        return None
    gs = GameState()
    player_id = None
    frames = []
    last_ms = 0

    def capture(now, final=False):
        player = next((gs.entities.get(p["Entity"]["Id"]) for p in
                       (gs.create_game or {}).get("Players", []) if p.get("Id") == player_id), None)
        if player is None or c.TAG_PLAYER_ID not in player.tags:
            return None
        game = gs.entities[gs.game_entity_id]
        hero = gs.entities.get(player.tags.get(c.TAG_HERO_ENTITY))
        hero_id = hero.card_id if hero and CARD_ID.fullmatch(hero.card_id) else ""
        pid = player.tags[c.TAG_PLAYER_ID]
        combat = game.tags.get(TAG_BACON_IN_COMBAT_PHASE) == 1
        boards = {}
        hand = []
        for entity in gs.entities.values():
            if not CARD_ID.fullmatch(entity.card_id):
                continue
            tags = entity.tags
            owner = tags.get(c.TAG_CONTROLLER)
            zone = tags.get(c.TAG_ZONE)
            if owner == pid and zone == c.ZONE_HAND:
                hand.append(entity)
            elif owner and zone == c.ZONE_PLAY and tags.get(c.TAG_CARDTYPE) == c.CARDTYPE_MINION:
                boards.setdefault(owner, []).append(entity)

        def cards(entities, limit):
            return [c.card_entry(e) for e in sorted(entities, key=lambda e: e.tags.get(c.TAG_ZONE_POSITION, 0))[:limit]]

        board = boards.pop(pid, [])
        opponent = next(iter(boards.values())) if combat and len(boards) == 1 else []
        frame = {"turn": (game.tags.get(c.TAG_TURN, 0) + 1) // 2, "combat": combat, "hero": hero_id,
                 "board": cards(board, 7), "opponent": cards(opponent, 7), "hand": cards(hand, 10)}
        if final or not frames or any(frames[-1][key] != value for key, value in frame.items()):
            if frames and frames[-1]["ms"] == now:
                frames.pop()
            frames.append({"ms": now, **frame})
        return player, hero

    for packet in rec.packets:
        if packet.dir != "S2C":
            continue
        if packet.type == c.ENTITY_CHOICES and player_id is None:
            player_id = decode("PegasusGame.EntityChoices", packet.body).get("PlayerId")
        elif packet.type == c.POWER_HISTORY:
            gs.apply_power_history(decode("PegasusGame.PowerHistory", packet.body))
            last_ms = max(last_ms, packet.ms)
            if player_id is not None and (not frames or last_ms - frames[-1]["ms"] >= 500):
                capture(last_ms)

    result = capture(last_ms, final=True) if player_id is not None else None
    if result is None:
        return None
    player, hero = result
    if player.tags.get(c.TAG_PLAYSTATE) not in c.PLAYSTATES_OVER or len(frames) < 2:
        return None
    place = hero.tags.get(c.TAG_PLAYER_LEADERBOARD_PLACE, 0) if hero else 0
    start = frames[0]["ms"]
    for frame in frames:
        frame["ms"] -= start
    return {"version": 1, "hero": frames[-1]["hero"], "place": place,
            "durationMs": last_ms - start, "frames": frames}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(opener, origin, route, payload):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if len(body) > MAX_BYTES:
        raise ValueError(f"Payload for {route} exceeds the upload limit")
    request = Request(origin + route, body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "HS-Replay-Watcher/0.30.4"})
    with opener.open(request, timeout=20) as response:
        return json.load(response)


def sync(folder: Path, state: Path, origin: str, proxy: str = "", training: bool = False) -> None:
    parts = urlsplit(origin)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if ((parts.scheme != "https" and not (local and parts.scheme == "http")) or not parts.hostname
            or parts.username or parts.path not in ("", "/") or parts.query or parts.fragment):
        raise ValueError("cloud URL must be an HTTPS origin or a local test server")
    opener = build_opener(NoRedirect, ProxyHandler({"https": proxy}) if proxy else ProxyHandler())
    state.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(state) as db:
        db.execute("CREATE TABLE IF NOT EXISTS synced (origin TEXT, id TEXT, size INTEGER, modified INTEGER,"
                   " PRIMARY KEY (origin, id))")
        db.execute("CREATE TABLE IF NOT EXISTS training_synced (origin TEXT, id TEXT, size INTEGER, modified INTEGER,"
                   " PRIMARY KEY (origin, id))")
        for path in recordings(folder):
            try:
                stat = path.stat()
                if time.time() - stat.st_mtime < 10:
                    continue
                key = (origin, game_id(path))
                fingerprint = (stat.st_size, stat.st_mtime_ns)
                board_synced = db.execute("SELECT size, modified FROM synced WHERE origin=? AND id=?", key).fetchone() == fingerprint
                train_synced = not training or db.execute(
                    "SELECT size, modified FROM training_synced WHERE origin=? AND id=?", key).fetchone() == fingerprint
                if board_synced and train_synced:
                    continue
                payload = timeline(path)
                after = path.stat()
                if (after.st_size, after.st_mtime_ns) != fingerprint:
                    continue
                if payload is not None:
                    replay_id = post(opener, origin, "/api/replays", payload)["id"]
                    if not board_synced:
                        log.info("Replay uploaded: %s/replay/%s", origin, replay_id)
                db.execute("INSERT OR REPLACE INTO synced VALUES (?, ?, ?, ?)", (*key, *fingerprint))
                db.commit()
                if not train_synced:
                    if payload is not None:
                        decisions = extract(load(path), replay_id)
                        after = path.stat()
                        if (after.st_size, after.st_mtime_ns) != fingerprint:
                            continue
                        if decisions:
                            result = post(opener, origin, "/api/training", decisions)
                            log.info("Training upload: %s (%d verified decisions)", replay_id, result["count"])
                    db.execute("INSERT OR REPLACE INTO training_synced VALUES (?, ?, ?, ?)", (*key, *fingerprint))
                    db.commit()
            except HTTPError as exc:
                log.warning("Replay upload failed with HTTP %s: %s", exc.code, path.name)
                if exc.code == 429 or exc.code >= 500:
                    break
            except URLError as exc:
                log.warning("Replay upload unavailable, will retry: %s", exc.reason)
                break
            except (OSError, ValueError, KeyError) as exc:
                log.warning("Replay sync will retry: %s", exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("origin")
    parser.add_argument("--training", action="store_true", help="send verified decisions to the private training store")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sync(args.recordings, args.state, args.origin.rstrip("/"), os.environ.get("HS_REPLAY_UPLOAD_PROXY", ""), args.training)


if __name__ == "__main__":
    main()
