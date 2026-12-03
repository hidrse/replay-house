"""Synthetic training extraction regressions: python -m tools.check_training."""
from pathlib import Path
import unittest

from hsserver import catalog as c
from hsserver.proto import encode
from hsserver.recording import RecordedPacket, Recording
from hsserver.training import extract


def tags(values):
    return [{"Name": key, "Value": value} for key, value in values.items()]


def recording(card, *, in_hand=False, confirmed=True, rejected=False):
    rec = Recording(Path("synthetic.jsonl"), connect={
        "nextGameType": "GT_BATTLEGROUNDS", "clientVersion": "123456",
    })

    def packet(kind, name, body, direction="S2C"):
        seq = len(rec.packets) + 1
        rec.packets.append(RecordedPacket(seq, seq * 100, direction, kind,
                                          encode("PegasusGame." + name, body)))

    packet(17, "EntityChoices", {"PlayerId": 5})
    packet(19, "PowerHistory", {"List": [
        {"CreateGame": {
            "GameEntity": {"Id": 1, "Tags": tags({c.TAG_TURN: 1})},
            "Players": [{"Id": 5, "Entity": {
                "Id": 2, "Tags": tags({c.TAG_PLAYER_ID: 5}),
            }}],
        }},
        {"FullEntity": {"Entity": 4, "Name": card, "Tags": tags({
            c.TAG_CONTROLLER: 5, c.TAG_CARDTYPE: 5,
            c.TAG_ZONE: c.ZONE_HAND if in_hand else c.ZONE_PLAY,
        })}},
    ]})
    packet(14, "AllOptions", {"Id": 1, "Options": [{
        "Type_": 3, "MainOption": {"Id": 4, "PlayError": 0},
    }]})
    packet(2, "ChooseOption", {"Id": 1, "Index": 0}, "C2S")
    if rejected:
        seq = len(rec.packets) + 1
        rec.packets.append(RecordedPacket(seq, seq * 100, "S2C", 10, b""))
    if confirmed:
        packet(19, "PowerHistory", {"List": [{
            "PowerStart": {"Type": 7, "Source": 4, "Target": 0},
        }]})
    return rec


class TrainingTests(unittest.TestCase):
    def test_confirmed_action_families(self):
        for card, in_hand, family in (
            ("TB_BaconShop_DragBuy", False, "buy"),
            ("TB_BaconShop_DragBuy_Spell", False, "buy"),
            ("SYNTHETIC_SPELL", True, "cast"),
            ("TB_BaconShop_DragBuy_Unknown", False, "other"),
        ):
            with self.subTest(card=card):
                result = extract(recording(card, in_hand=in_hand), "synthetic-replay")
                self.assertIsNotNone(result)
                self.assertEqual(len(result["decisions"]), 1)
                row = result["decisions"][0]
                self.assertEqual(row["action"]["family"], family)
                self.assertEqual(row["action"]["source_entity"], "4")
                self.assertTrue(row["server_options_verified"])
                self.assertTrue(row["server_action_verified"])

    def test_unconfirmed_purchase_is_not_exported(self):
        self.assertIsNone(extract(recording("TB_BaconShop_DragBuy_Spell",
                                           confirmed=False), "synthetic-replay"))

    def test_rejected_purchase_is_not_exported(self):
        self.assertIsNone(extract(recording("TB_BaconShop_DragBuy_Spell",
                                           rejected=True), "synthetic-replay"))


if __name__ == "__main__":
    unittest.main()
