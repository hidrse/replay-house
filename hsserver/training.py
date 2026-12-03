"""Extract confirmed local decisions from existing packet recordings."""
from __future__ import annotations

import re

from . import catalog as c
from .combatblocks import TAG_BACON_IN_COMBAT_PHASE
from .gamestate import GameState
from .packets import packet_name
from .proto import decode

CARD_ID = re.compile(r"[A-Za-z0-9_]{1,80}\Z")
ENTITY_TAGS = (12, 44, 45, 47, 48, 189, 190, 194, 202, 263, 292, 363, 1440)
CHOOSE_OPTION, CHOOSE_ENTITIES, NACK, ENTITIES_CHOSEN, ALL_OPTIONS, ENTITY_CHOICES = 2, 3, 10, 13, 14, 17


def visible_card(entity):
    return entity.card_id if entity and CARD_ID.fullmatch(entity.card_id) else None


def entity_row(entity_id, state):
    entity = state.entities.get(entity_id)
    card = visible_card(entity)
    return {"entity": str(entity_id), "card_id": card,
            "tags": {str(key): entity.tags[key] for key in ENTITY_TAGS if key in entity.tags} if card else {}}


def snapshot(state, player_id, extra):
    player = next((state.entities.get(p["Entity"]["Id"]) for p in
                   (state.create_game or {}).get("Players", []) if p.get("Id") == player_id), None)
    if player is None or c.TAG_PLAYER_ID not in player.tags:
        return None
    game = state.entities[state.game_entity_id]
    if game.tags.get(TAG_BACON_IN_COMBAT_PHASE) == 1:
        return None
    own = player.tags
    pid = own[c.TAG_PLAYER_ID]
    hero = state.entities.get(own.get(c.TAG_HERO_ENTITY))
    hero_tags = hero.tags if hero else {}
    shop_owners = {e.tags.get(c.TAG_CONTROLLER) for e in state.entities.values()
                   if e.card_id.startswith("TB_BaconShopBob") and e.tags.get(c.TAG_CARDTYPE) == 3
                   and e.tags.get(c.TAG_ZONE) == c.ZONE_PLAY} - {None, pid}
    board, hand, shop = [], [], []
    for entity in state.entities.values():
        if not visible_card(entity):
            continue
        tags = entity.tags
        owner, zone, kind = (tags.get(k) for k in (c.TAG_CONTROLLER, c.TAG_ZONE, c.TAG_CARDTYPE))
        if owner == pid and zone == c.ZONE_HAND:
            hand.append(entity)
        elif zone == c.ZONE_PLAY:
            if owner == pid and kind == c.CARDTYPE_MINION:
                board.append(entity)
            elif owner in shop_owners and kind in (4, 5):
                shop.append(entity)

    def rows(items):
        return [entity_row(e.id, state) for e in sorted(items, key=lambda e: (e.tags.get(c.TAG_ZONE_POSITION, 10000), e.id))]

    present = {e.id for e in board + hand + shop}
    gold = own[26] + own.get(295, 0) - own[25] if 26 in own and 25 in own else None
    return {"turn": game.tags.get(c.TAG_TURN), "tier": own.get(1377), "gold": gold,
            "hero": visible_card(hero), "health": hero_tags.get(c.TAG_HEALTH),
            "damage": hero_tags.get(c.TAG_DAMAGE), "armor": hero_tags.get(292),
            "board": rows(board), "hand": rows(hand), "shop": rows(shop),
            "extra_entities": [entity_row(eid, state) for eid in sorted(extra - present)],
            "missing": ["opponent_hidden_state", "complete_effect_counters", "certified_gym_state"]}


def option_row(option):
    option_type = option.get("Type_")
    if option_type == 2:
        return {"entity": "0", "type": "2", "error": "-1", "targets": []}
    main = option.get("MainOption", {})
    if option_type != 3 or main.get("PlayError") != 0 or not main.get("Id"):
        return None
    return {"entity": str(main["Id"]), "type": "3", "error": "-1",
            "targets": [{"entity": str(t["Id"]), "error": "-1"} for t in main.get("Targets", [])
                        if t.get("PlayError") == 0 and t.get("Id")],
            "sub_options": bool(option.get("SubOptions"))}


def action_family(card, entity_id, before, tags):
    if card in ("TB_BaconShop_DragBuy", "TB_BaconShop_DragBuy_Spell"):
        return "buy"
    if card == "TB_BaconShop_DragSell":
        return "sell"
    if card.startswith("TB_BaconShopTechUp") and card.endswith("_Button"):
        return "upgrade"
    if card in ("TB_BaconShop_Refresh", "TB_BaconShop_Reroll", "TB_BaconShop_8p_Reroll_Button"):
        return "refresh"
    if "BaconShop" in card and ("Freeze" in card or "LockAll" in card):
        return "freeze"
    if any(row["entity"] == entity_id for row in before["hand"]):
        return "play" if tags.get(c.TAG_CARDTYPE) == 4 else "cast"
    return "hero_power" if tags.get(c.TAG_CARDTYPE) == 10 else "other"


def read_action(menu, sent, state, player_id):
    if menu is None or sent.get("Id") != menu.get("Id") or sent.get("SubOption", -1) != -1:
        return None
    options = menu.get("Options", [])
    index = sent.get("Index", 0)
    if not 0 <= index < len(options):
        return None
    chosen = option_row(options[index])
    if not chosen or chosen["entity"] == "0" or chosen.get("sub_options"):
        return None
    source = int(chosen["entity"])
    target = sent.get("Target", 0)
    targets = {int(t["entity"]) for t in chosen["targets"]}
    if (target and target not in targets) or (not target and targets):
        return None
    entity = state.entities.get(source)
    if not visible_card(entity):
        return None
    offered = [entry for opt in options if (entry := option_row(opt)) is not None]
    if len({entry["entity"] for entry in offered}) != len(offered):
        return None
    extra = {int(entry["entity"]) for entry in offered}
    extra.update(int(t["entity"]) for entry in offered for t in entry["targets"])
    before = snapshot(state, player_id, extra)
    if before is None:
        return None
    return {"kind": "action", "before": before, "server_options": offered, "server_options_verified": True,
            "action": {"family": action_family(entity.card_id, str(source), before, entity.tags),
                       "source_entity": str(source), "target_entity": str(target) if target else None,
                       "position": sent.get("Position", 0)}}


def read_choice(menu, sent, state, player_id):
    if not menu or menu.get("Id") != sent.get("Id") or menu.get("CountMin") != 1 or menu.get("CountMax") != 1:
        return None
    if menu.get("PlayerId") != player_id:
        return None
    blocked = set(menu.get("UnchoosableEntities", []))
    offered = [eid for eid in menu.get("Entities", []) if eid not in blocked]
    selected = sent.get("Entities", [])
    if len(selected) != 1 or selected[0] not in offered or len(set(offered)) != len(offered):
        return None
    before = snapshot(state, player_id, set())
    options = [entity_row(eid, state) for eid in offered]
    if before is None or not all(option["card_id"] for option in options):
        return None
    return {"kind": "choice", "before": before, "options": options,
            "choice_kind": "hero" if menu.get("ChoiceType") == 1 else "other",
            "choice_constraints": {"min": 1, "max": 1}, "selected_index": offered.index(selected[0]),
            "selected_entities": [str(selected[0])]}


def action_confirmed(row, history):
    action = row["action"]
    return any(block.get("Type") in (3, 7) and str(block.get("Source", 0)) == action["source_entity"]
               and str(block.get("Target", 0)) == (action["target_entity"] or "0")
               for item in history.get("List", []) if (block := item.get("PowerStart")))


def extract(rec, replay_id):
    """Only local C2S selections with exact menus and a matching server response."""
    if c.is_local_session(rec) or not c.is_battlegrounds(rec):
        return None
    gs = GameState()
    player_id = None
    menu = choice = pending_action = pending_choice = None
    decisions = []
    resets = iter(sorted(r["seq"] for r in rec.reconnects if type(r.get("seq")) is int))
    reset = next(resets, None)
    for packet in rec.packets:
        while reset is not None and reset < packet.seq:
            gs = GameState()
            menu = choice = pending_action = pending_choice = None
            reset = next(resets, None)
        kind = packet.type
        if packet.dir == "S2C" and kind == c.POWER_HISTORY:
            history = decode("PegasusGame.PowerHistory", packet.body)
            if pending_action and action_confirmed(pending_action, history):
                decisions.append(pending_action)
                pending_action = None
            gs.apply_power_history(history)
        elif packet.dir == "S2C" and kind == ALL_OPTIONS:
            menu = decode("PegasusGame.AllOptions", packet.body)
            choice = pending_action = pending_choice = None
        elif packet.dir == "S2C" and kind == ENTITY_CHOICES:
            candidate = decode("PegasusGame.EntityChoices", packet.body)
            if player_id is None:
                player_id = candidate.get("PlayerId")
            if candidate.get("PlayerId") == player_id:
                choice = candidate
                menu = pending_action = pending_choice = None
        elif packet.dir == "C2S" and kind in (CHOOSE_OPTION, CHOOSE_ENTITIES) and player_id is not None:
            sent = decode("PegasusGame." + packet_name(kind), packet.body)
            if kind == CHOOSE_OPTION:
                pending_action = read_action(menu, sent, gs, player_id)
                if pending_action:
                    pending_action.update(seq=packet.seq, server_action_verified=True)
                    menu = None
            else:
                row = read_choice(choice, sent, gs, player_id)
                if row:
                    pending_choice = (sent["Id"], {**row, "seq": packet.seq, "server_action_verified": True})
                    choice = None
        elif packet.dir == "S2C" and kind == ENTITIES_CHOSEN and pending_choice:
            ack = decode("PegasusGame.EntitiesChosen", packet.body)
            chosen = ack.get("ChooseEntities", {})
            choice_id, row = pending_choice
            if ack.get("PlayerId") == player_id and chosen.get("Id") == choice_id:
                if [str(eid) for eid in chosen.get("Entities", [])] == row["selected_entities"]:
                    decisions.append(row)
                pending_choice = None
        elif packet.dir == "S2C" and kind == NACK:
            pending_action = None
    if not decisions:
        return None
    client_version = str((rec.connect or {}).get("clientVersion", ""))
    build = int(m.group()) if (m := re.search(r"(?<!\d)\d{5,9}(?=\D|$)", client_version)) else None
    return {"version": 1, "replayId": replay_id, "build": build,
            "decisions": sorted(decisions, key=lambda row: row["seq"])}
