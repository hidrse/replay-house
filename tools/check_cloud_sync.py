"""Exercise board export and ensure raw account data never enters the web timeline."""
import base64
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hsserver.cloud_sync import timeline
from hsserver.proto import encode


def tags(values):
    return [{"Name": key, "Value": value} for key, value in values.items()]


def packet(seq, ms, kind, message, direction="S2C"):
    return {"kind": "packet", "seq": seq, "ms": ms, "dir": direction, "type": kind,
            "body": base64.b64encode(message).decode()}


def history(seq, ms, entries):
    return packet(seq, ms, 19, encode("PegasusGame.PowerHistory", {"List": entries}))


def main():
    setup = {"GameEntity": {"Id": 1, "Tags": tags({20: 1})},
             "Players": [{"Id": 5, "Entity": {"Id": 2, "Tags": tags({30: 5, 27: 3})}}]}
    hero = {"Entity": 3, "Name": "TB_BaconShop_HERO_01", "Tags": tags({1373: 2})}
    minion = {"Entity": 4, "Name": "EX1_001", "Tags": tags({202: 4, 50: 5, 49: 1, 47: 2, 45: 3})}
    records = [
        {"kind": "connect", "auroraPassword": "PRIVATE_TEST_PASSWORD", "address": "private.test.invalid",
         "nextGameType": "GT_BATTLEGROUNDS"},
        packet(1, 1, 168, b"PRIVATE_TEST_HANDSHAKE", "C2S"),
        packet(2, 50, 17, encode("PegasusGame.EntityChoices", {"PlayerId": 5})),
        history(3, 100, [{"CreateGame": setup}, {"FullEntity": hero}]),
        history(4, 600, [{"FullEntity": minion}]),
        history(5, 1100, [{"TagChange": {"Entity": 2, "Tag": 17, "Value": 5}}]),
    ]
    with TemporaryDirectory() as folder:
        path = Path(folder) / "fixture.jsonl"
        path.write_text("\n".join(map(json.dumps, records[:-1])), encoding="utf-8")
        assert timeline(path) is None, "an unfinished recording must not upload"
        path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
        replay = timeline(path)
        assert replay["place"] == 2 and replay["durationMs"] == 1000
        assert [frame["ms"] for frame in replay["frames"]] == [0, 500, 1000]
        assert replay["frames"][1]["board"] == [["EX1_001", 2, 3, 0, ""]]
        body = json.dumps(replay)
        assert "PRIVATE_TEST" not in body and "private.test.invalid" not in body
        assert {"version", "hero", "place", "durationMs", "frames"} == replay.keys()
        if len(sys.argv) > 1:
            Path(sys.argv[1]).write_text(body, encoding="utf-8")
    print("Board timeline, final placement and account-data exclusion passed")


if __name__ == "__main__":
    main()
