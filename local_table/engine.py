"""Shared, transactional game operations for the browser and MCP."""
import base64
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".opencode/skill"
for skill in ("character-sheet", "combat", "dice-roll", "rules-reference"):
    sys.path.insert(0, str(SKILLS / skill / "scripts"))
import combat
import roll
import rules
import sheet

PERSONAS = ROOT / ".opencode/agent/personas"
DMS = ["经典 DM", *sorted(p.stem for p in PERSONAS.glob("*.md"))]


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False)


def database():
    home = Path(os.environ.get("DND_TABLE_HOME", Path.home() / ".dnd-agent"))
    home.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(home / "table.sqlite", timeout=10)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS games(name TEXT PRIMARY KEY, rev INTEGER, body TEXT);
    CREATE TABLE IF NOT EXISTS docs(game TEXT, name TEXT, kind TEXT, pages TEXT,
                                    PRIMARY KEY(game,name));
    """)
    return db


def label(value, limit=80):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"请输入 1 至 {limit} 个字符")
    return value.strip()


def integer(v, low, high):
    if type(v) is not int or not low <= v <= high:
        raise ValueError(f"数值须在 {low} 至 {high} 之间")
    return v


def games(db):
    return [row[0] for row in db.execute("SELECT name FROM games ORDER BY name")]


def create(db, game, dm):
    game = label(game)
    if dm not in DMS:
        raise ValueError("未知 DM")
    state = dict(name=game, dm=dm, cards={}, encounter=None, scene="", pending="", history=[])
    with db:
        db.execute("INSERT INTO games VALUES (?,0,?)", (game, dumps(state)))
    return game


def load(db, game):
    row = db.execute("SELECT rev,body FROM games WHERE name=?", (game,)).fetchone()
    if not row:
        raise ValueError("找不到战役")
    return row[0], json.loads(row[1])


def save(db, rev, state):
    with db:
        result = db.execute("UPDATE games SET rev=rev+1,body=? WHERE name=? AND rev=?",
                            (dumps(state), state["name"], rev))
        if result.rowcount != 1:
            raise ValueError("其他窗口已更新此战役，请刷新后重试")


def sources(db, game):
    return [dict(name=n, kind=k) for n,k in db.execute(
        "SELECT name,kind FROM docs WHERE game=? ORDER BY name", (game,))]


def import_doc(db, game, name, kind, data):
    load(db, game)
    name = label(name, 180)
    ext = Path(name).suffix.lower()
    if kind not in ("规则", "模组", "世界观") or ext not in (".txt", ".md", ".pdf"):
        raise ValueError("支持 TXT、Markdown 或文字版 PDF")
    raw = base64.b64decode(data, validate=True)
    if len(raw) > 16 * 1024**2:
        raise ValueError("每份资料上限 16 MiB")
    if ext == ".pdf":
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.pdf"
            path.write_bytes(raw)
            pages = rules.extract_pdf(path)
    else:
        pages = raw.decode("utf-8-sig").split("\f")
    if not any(p.strip() for p in pages):
        raise ValueError("未提取到文字，请先对扫描件做 OCR")
    with db:
        db.execute("INSERT INTO docs VALUES (?,?,?,?) ON CONFLICT(game,name) DO UPDATE SET kind=excluded.kind,pages=excluded.pages",
                   (game,name,kind,dumps(pages)))


def search(db, game, query):
    terms = label(query, 160).lower().split()
    hits = []
    for name, pages in db.execute("SELECT name,pages FROM docs WHERE game=?", (game,)):
        for page, body in enumerate(json.loads(pages), 1):
            for start in range(0,len(body),680):
                excerpt = body[start:start+800]
                score = sum(excerpt.lower().count(t) for t in terms)
                if score:
                    hits.append((score,name,page,excerpt))
    return [dict(source=n,page=p,text=t) for _,n,p,t in sorted(hits,key=lambda h:-h[0])[:4]]


def overview(s):
    return {k:v for k,v in s.items() if k not in ("history","encounter")} | {
        "encounter": s["encounter"], "history":s["history"][-12:]}


def character(s, name, profession, hp, ac, background="", abilities=None):
    name = label(name)
    if name in s["cards"]:
        raise ValueError("角色已存在")
    c = sheet.default_sheet(name)
    c["classes"][0]["name"] = label(profession)
    c["hp"]["max"] = c["hp"]["current"] = integer(hp,1,1000)
    c["ac"]["base"] = integer(ac,1,40)
    c["background"] = str(background)[:2000]
    if abilities is not None:
        if set(abilities) != set(c["abilities"]):
            raise ValueError("请填写六项属性 str/dex/con/int/wis/cha")
        c["abilities"] = {k:integer(v,1,30) for k,v in abilities.items()}
    s["cards"][name] = c
    return name


def battle(s, title, units):
    if s["encounter"] is not None:
        raise ValueError("请先结束当前遭遇")
    if not isinstance(units,list) or not 1 <= len(units) <= 60:
        raise ValueError("每场遭遇需要 1–60 个单位")
    b = combat.default_combat(label(title))
    used = set()
    for u in units:
        n = label(u["name"])
        side = u["side"]
        pos = (integer(u["x"],0,29), integer(u["y"],0,19))
        if n not in s["cards"] or n in b["combatants"] or side not in ("pc","npc","enemy") or pos in used:
            raise ValueError("参战者须有角色卡、阵营正确且姓名及起始位置唯一")
        used.add(pos)
        bonus = (s["cards"][n]["abilities"]["dex"]-10)//2
        b["combatants"][n] = dict(sheet=n, side=side,pos=dict(zip(("x","y"),pos)),
             initiative=random.SystemRandom().randint(1,20)+bonus, conditions=[], reaction_used=False,dead=False)
    combat.begin_combat(b)
    s["encounter"] = b
    return {"order":b["order"],"round":1}


def execute(db, s, action, args):
    b = s["encounter"]
    if action == "table_state":
        return overview(s) | {"sources":sources(db,s["name"])}
    if action == "lookup":
        return search(db,s["name"],args["query"])
    if action == "roll_dice":
        expr = label(args["expression"],80)
        terms = roll.parse_expression(expr)
        if sum(getattr(t,"count",0) for t in terms)>200:
            raise ValueError("单次最多 200 枚骰子")
        return roll.render_text(roll.roll_terms(terms,random.SystemRandom()))
    if action == "create_card":
        return character(s,**args)
    if action == "checkpoint":
        s["scene"] = label(args["scene"],2000)
        s["pending"] = str(args["pending"])[:1500]
        return s["scene"]
    if action == "start_battle":
        return battle(s,**args)
    if action == "change_hp":
        return sheet.apply_hp(s["cards"][args["name"]],integer(args["delta"],-1000,1000))
    if not b:
        raise ValueError("当前没有战斗")
    if action == "draw_terrain":
        kind = args["kind"]
        if kind not in ("wall", "water", "woods", "cover", "floor"):
            raise ValueError("未知地形")
        x, y = integer(args["x"], 0, 29), integer(args["y"], 0, 19)
        tile = dict(label=label(args["label"]), kind=kind, x=x, y=y,
                    width=integer(args["width"], 1, 30-x), height=integer(args["height"], 1, 20-y))
        terrain = b.setdefault("terrain", [])
        terrain[:] = [t for t in terrain if t["label"] != tile["label"]]
        terrain.append(tile)
        return tile
    if action == "move_token":
        n = args["name"]
        x,y = integer(args["x"],0,29), integer(args["y"],0,19)
        c = b["combatants"][n]
        dist = max(abs(x-c["pos"]["x"]),abs(y-c["pos"]["y"]))*b["grid"]["cell_ft"]
        if n!=combat.current_actor(b) or dist+c.get("moved",0)>s["cards"][n]["speed"]:
            raise ValueError("请检查行动顺序与本回合剩余移动距离")
        if any(v["pos"]=={"x":x,"y":y} for key,v in b["combatants"].items() if key!=n):
            raise ValueError("目标格已被占用")
        c["moved"] = c.get("moved",0)+dist
        c["pos"] = {"x":x,"y":y}
        return c["pos"]
    if action == "next_turn":
        actor = combat.next_turn(b)
        b["combatants"][actor]["moved"] = 0
        return actor
    if action == "end_battle":
        s["encounter"] = None
        return b["name"]
    raise ValueError("未知操作")
