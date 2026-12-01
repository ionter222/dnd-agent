"""MCP stdio bridge. No provider credentials needed."""
from contextlib import closing
import json
import sys
from pathlib import Path
import engine as e
from toolspec import TOOLS, READ_ONLY, S, obj, tool

CATALOG = [tool("list_games","列出本地战役与可选 DM"),tool("new_game","创建一个独立的战役",game=S,dm=S)]
for definition in TOOLS:
    schema = definition["inputSchema"]
    CATALOG.append(definition | {"inputSchema":obj(game=S,**schema["properties"])})


def call(name, args):
    with closing(e.database()) as db:
        if name=="list_games":
            return {"games":e.games(db),"dms":e.DMS}
        game=args.pop("game")
        if name=="new_game":
            return e.create(db,game,args["dm"])
        rev,s=e.load(db,game)
        result=e.execute(db,s,name,args)
        if name not in READ_ONLY and name!="roll_dice":
            e.save(db,rev,s)
        return result


def dispatch(msg):
    method=msg.get("method")
    if "id" not in msg:
        return None
    response={"jsonrpc":"2.0","id":msg["id"]}
    if method=="initialize":
        version=msg.get("params",{}).get("protocolVersion")
        versions=("2025-11-25","2025-06-18","2025-03-26","2024-11-05")
        result={"protocolVersion":version if version in versions else versions[0],"capabilities":{"tools":{}},
                "serverInfo":{"name":"dnd-table","version":"1.0.0"},
                "instructions":"First list_games and choose the player's table. Use table_state, lookup and roll_dice. Persist scenes with checkpoint and combat with start_battle/move_token. Never decide for a player. Open the local web table to see live positions."}
    elif method=="tools/list":
        result={"tools":CATALOG}
    elif method=="ping":
        result={}
    elif method=="tools/call":
        try:
            p=msg["params"]
            value=call(p["name"],dict(p.get("arguments",{})))
            result={"content":[{"type":"text","text":e.dumps(value)}]}
        except (ValueError,KeyError,TypeError,e.sqlite3.Error) as exc:
            result={"isError":True,"content":[{"type":"text","text":str(exc)}]}
    else:
        return response | {"error":{"code":-32601,"message":"Method not found"}}
    return response | {"result":result}


def config(host):
    command=sys.executable
    args=[str(Path(__file__).resolve())]
    proc=dict(command=command,args=args)
    if host=="codex":
        return "[mcp_servers.dnd_table]\ncommand = "+json.dumps(command)+"\nargs = "+json.dumps(args)
    if host=="dsh":
        return e.dumps([{"id":"mcp-dnd","name":"@deepseek-ai/dsh-mcp-client","config":{
            "serverName":"dnd_table","transport":"stdio",**proc}}])
    if host=="opencode":
        return e.dumps({"mcp":{"dnd_table":{"type":"local","command":[command,*args],"enabled":True}}})
    if host in ("antigravity","claude"):
        return e.dumps({"mcpServers":{"dnd_table":proc}})
    raise SystemExit("配置选项：codex / dsh / opencode / antigravity / claude")


if __name__=="__main__":
    if sys.argv[1:2]==["config"] and len(sys.argv)==3:
        print(config(sys.argv[2]))
    else:
        for line in sys.stdin:
            try:
                response=dispatch(json.loads(line))
            except (ValueError,TypeError,AttributeError):
                response={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid JSON-RPC"}}
            if response is not None:
                print(e.dumps(response),flush=True)
