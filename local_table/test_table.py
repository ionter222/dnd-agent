import base64
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import app
import bridge
import engine as e


class TableTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.dict(os.environ,DND_TABLE_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.db=e.database()
        self.addCleanup(self.db.close)
        e.create(self.db,"河谷",e.DMS[0])
        app.configure("http://localhost:9001/v1","mock","")

    def test_bridge_handshake_and_tools(self):
        messages=[dict(jsonrpc="2.0",id=1,method="initialize",params={"protocolVersion":"2025-03-26"}),
                  dict(jsonrpc="2.0",method="notifications/initialized"),
                  dict(jsonrpc="2.0",id=2,method="tools/list"),
                  dict(jsonrpc="2.0",id=3,method="tools/call",params={"name":"list_games","arguments":{}})]
        stream="".join(e.dumps(m)+"\n" for m in messages)
        proc=subprocess.run([sys.executable,bridge.__file__],input=stream,text=True,capture_output=True,check=True)
        init,tools,games=map(json.loads,proc.stdout.splitlines())
        self.assertEqual(init["result"]["protocolVersion"],"2025-03-26")
        self.assertIn("start_battle",[t["name"] for t in tools["result"]["tools"]])
        self.assertIn("河谷",games["result"]["content"][0]["text"])

    def test_chat_battle_then_external_move(self):
        rev,s=e.load(self.db,"河谷")
        for n in ["游侠","矿贼"]:
            e.character(s,n,"战士",12,14)
        e.save(self.db,rev,s)
        units=[dict(name="游侠",side="pc",x=0,y=1),dict(name="矿贼",side="enemy",x=4,y=1)]
        replies=iter([dict(role="assistant",tool_calls=[dict(id="a",type="function",function=dict(
            name="start_battle",arguments=e.dumps(dict(title="矿道",units=units))))]),
            dict(role="assistant",content="火把亮了起来。")])
        app.chat(self.db,"河谷","进入矿道",lambda *_:next(replies))
        rev,s=e.load(self.db,"河谷")
        actor=e.combat.current_actor(s["encounter"])
        bridge.call("move_token",dict(game="河谷",name=actor,x=2,y=1))
        _,latest=e.load(self.db,"河谷")
        self.assertEqual(latest["encounter"]["combatants"][actor]["pos"],dict(x=2,y=1))
        self.assertEqual(latest["history"][-1]["content"],"火把亮了起来。")
        with self.assertRaises(ValueError):
            e.save(self.db,rev,s)

    def test_failed_chat_rolls_back(self):
        calls=iter([dict(role="assistant",tool_calls=[dict(id="a",function=dict(name="checkpoint",
                     arguments=e.dumps(dict(scene="未知",pending="离开？"))))])])
        with self.assertRaises(StopIteration):
            app.chat(self.db,"河谷","走",lambda *_:next(calls))
        self.assertEqual(e.load(self.db,"河谷")[1]["scene"],"")

    def test_player_check_uses_card_and_persists_both_d20s(self):
        rev, state = e.load(self.db, "河谷")
        e.character(state, "向导", "游侠", 12, 13)
        card = state["cards"]["向导"]
        card["skill_profs"] = card["skill_expertise"] = ["察觉"]
        e.save(self.db, rev, state)
        result = app.player.roll_for_player(self.db, "河谷", {
            "kind":"skills", "key":"察觉", "actor":"向导", "mode":"advantage",
            "expression":"1d20+99"})
        dice = result["dice"][0]["results"]
        self.assertEqual(len(dice), 2)
        self.assertEqual(result["total"], max(dice) + 4)
        self.assertEqual(e.load(self.db,"河谷")[1]["player_rolls"], [result])

    def test_invalid_roll_does_not_change_game(self):
        for expr in ("3", "400d6", "abc"):
            with self.assertRaises(ValueError):
                app.player.roll_for_player(self.db,"河谷", {"expression":expr})
        self.assertNotIn("player_rolls", e.load(self.db,"河谷")[1])

    def test_import_and_isolation(self):
        e.import_doc(self.db,"河谷","矿坑.md","模组",base64.b64encode("井底有一道铁门".encode()))
        self.assertEqual(e.search(self.db,"河谷","铁门")[0]["source"],"矿坑.md")
        e.create(self.db,"别团",e.DMS[0])
        self.assertEqual(e.search(self.db,"别团","铁门"),[])


if __name__=="__main__":
    unittest.main()
