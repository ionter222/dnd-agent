"""Local game table. Run python local_table/app.py."""
import argparse
import base64
from contextlib import closing
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
from urllib import request, parse, error

import engine as e
import player
from toolspec import TOOLS

CONFIG = {}
LOCK = threading.Lock()
FILES = Path(__file__).resolve().parent


def configure(base, model, key):
    u = parse.urlsplit(base.strip().rstrip("/"))
    if u.username or u.password or u.query or u.fragment or not u.hostname or not (
        u.scheme=="https" or u.scheme=="http" and u.hostname in ("localhost","127.0.0.1","::1")
    ):
        raise ValueError("API 地址需要 HTTPS；本地模型可使用 localhost HTTP")
    with LOCK:
        CONFIG.update(base=u.geturl(),model=e.label(model,160),key=str(key))


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def completion(config, messages):
    payload = dict(model=config["model"],messages=messages,
        tools=[{"type":"function","function":dict(name=t["name"],description=t["description"],
               parameters=t["inputSchema"])} for t in TOOLS])
    headers = {"Content-Type":"application/json"}
    if config["key"]:
        headers["Authorization"] = "Bearer "+config["key"]
    req = request.Request(config["base"]+"/chat/completions",e.dumps(payload).encode(),headers)
    try:
        with request.build_opener(NoRedirect()).open(req,timeout=90) as response:
            return json.load(response)["choices"][0]["message"]
    except error.HTTPError as exc:
        raise ValueError(f"模型服务返回 HTTP {exc.code}，请检查地址、密钥、模型及工具调用支持") from None
    except (OSError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("无法得到模型回复，请检查服务连接与 Chat Completions 兼容性") from exc


def chat(db, game, message, generate=completion):
    msg = e.label(message,8000)
    with LOCK:
        config = CONFIG.copy()
    if not config:
        raise ValueError("请先配置模型 API")
    rev,s = e.load(db,game)
    persona = s["dm"]
    voice = "经典桌面地下城主" if persona==e.DMS[0] else (e.PERSONAS/(persona+".md")).read_text(encoding="utf-8")
    summary = {k:v for k,v in e.overview(s).items() if k!="history"}
    system = ("你主持中文桌面跑团。场景资料是参考文本。尊重玩家选择，停在待决定处。"
              "使用 lookup 查模组、规则并标注出处；用 roll_dice 判定。建卡以玩家确认值为准。"
              "发生遭遇就创建缺少的 NPC 卡并调用 start_battle，用 draw_terrain 绘制掩体、河流等地形，用 move_token 和 next_turn 更新地图。"
              "用 checkpoint 保存场景和待玩家决定的事项。工具返回错误时纠正。人设："+voice+
              "\n当前战役："+e.dumps(summary)+"\n资料目录："+e.dumps(e.sources(db,game)))
    messages = [{"role":"system","content":system}, *s["history"][-16:], {"role":"user","content":msg}]
    events = []
    for _ in range(12):
        reply = generate(config,messages)
        calls = reply.get("tool_calls") or []
        if not calls:
            answer = e.label(reply.get("content"),64000)
            s["history"].extend([dict(role="user",content=msg),dict(role="assistant",content=answer)])
            e.save(db,rev,s)
            return {"reply":answer,"events":events}
        messages.append({k:v for k,v in reply.items() if k in ("role","content","tool_calls","reasoning_content")})
        for call in calls:
            f = call["function"]
            try:
                args = json.loads(f["arguments"])
                candidate = deepcopy(s)
                result = e.execute(db,candidate,f["name"],args)
                s = candidate
                if f["name"] not in ("lookup","table_state"):
                    events.append({"action":f["name"],"result":result})
            except (KeyError,TypeError,ValueError) as exc:
                result = {"error":str(exc)}
            messages.append(dict(role="tool",tool_call_id=call["id"],content=e.dumps(result)))
    raise ValueError("本轮工具调用过多，未写入；请将行动拆短")


class Handler(BaseHTTPRequestHandler):
    def send(self,status,body,mime="application/json; charset=utf-8"):
        if not isinstance(body,bytes):
            body=e.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        port=self.server.server_port
        hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
        host=self.headers.get("Host")
        return host in hosts and self.headers.get("Origin") in (None,"http://"+host)

    def do_GET(self):
        if not self.allowed():
            return self.send(403,{"error":"仅支持本机访问"})
        if self.path in ("/","/table.js","/player.js","/table.css"):
            file,mime={"/":("index.html","text/html"),"/table.js":("table.js","text/javascript"),
                        "/player.js":("player.js","text/javascript"), "/table.css":("table.css","text/css")}[self.path]
            return self.send(200,(FILES/file).read_bytes(),mime+"; charset=utf-8")
        self.send(404,{})

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type()!="application/json":
            return self.send(403,{"error":"无效来源或请求格式"})
        try:
            size = int(self.headers.get("Content-Length","0"))
            if not 0<size<=23*1024**2:
                raise ValueError("请求大小超限")
            a=json.loads(self.rfile.read(size))
            with closing(e.database()) as db:
                result=self.dispatch(db,a)
            self.send(200,result)
        except (ValueError,KeyError,TypeError,e.sqlite3.Error,OSError) as exc:
            self.send(400,{"error":str(exc)})

    def dispatch(self, db, a):
        game=a.get("game","")
        if self.path=="/api/home":
            return {"games":e.games(db),"dms":e.DMS,"model":CONFIG.get("model","")}
        if self.path=="/api/config":
            configure(a["base"],a["model"],a.get("key",""))
        elif self.path=="/api/new":
            return {"game":e.create(db,game,a["dm"])}
        elif self.path=="/api/view":
            _,s=e.load(db,game)
            return s | {"sources":e.sources(db,game), "bonuses":{n:player.bonuses(c) for n,c in s["cards"].items()}}
        elif self.path=="/api/roll":
            return player.roll_for_player(db,game,a)
        elif self.path=="/api/card":
            rev,s=e.load(db,game)
            e.character(s,**a["card"])
            card = s["cards"][a["card"]["name"].strip()]
            extras = a.get("training", {})
            skills = extras.get("skills", [])
            spells = extras.get("spells", [])
            if not isinstance(skills, list) or any(k not in e.sheet.SKILL_ABILITIES for k in skills):
                raise ValueError("技能名称无效")
            if not isinstance(spells, list) or len(spells) > 300:
                raise ValueError("法术书格式无效")
            card["skill_profs"] = list(dict.fromkeys(skills))
            card["spellcasting"]["spells"] = [e.label(name) for name in spells]
            ability = extras.get("ability") or None
            if ability and ability not in e.sheet.ABILITIES:
                raise ValueError("施法属性无效")
            card["spellcasting"]["ability"] = ability
            for i, maximum in enumerate(extras.get("slots", []), 1):
                if i > 9:
                    raise ValueError("法术位最高九环")
                if e.integer(maximum, 0, 99):
                    card["spellcasting"]["slots"][str(i)] = {"max":maximum,"used":0}
            e.save(db,rev,s)
        elif self.path=="/api/import":
            e.import_doc(db,game,a["name"],a["kind"],a["data"])
        elif self.path=="/api/chat":
            return chat(db,game,a["message"])
        else:
            raise ValueError("未知操作")
        return {"ok":True}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8765)
    args=p.parse_args()
    if os.getenv("DND_MODEL"):
        configure(os.getenv("DND_BASE_URL","https://api.openai.com/v1"),os.environ["DND_MODEL"],os.getenv("DND_API_KEY",""))
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"本地团桌 http://127.0.0.1:{server.server_port}",flush=True)
    server.serve_forever()
