"""Schemas shared by chat completions and stdio MCP."""
S = {"type":"string"}
I = {"type":"integer"}


def obj(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def tool(tool_name, description, **fields):
    return dict(name=tool_name,description=description,inputSchema=obj(**fields))


TOOLS = [
    tool("table_state","读取角色、战斗、场景、待玩家决定的事项、资料目录与近期记录。"),
    tool("lookup","在本战役导入的资料中查找关键词，返回原文、文件名与页码。",query=S),
    tool("roll_dice","真实掷骰，如 1d20+3。",expression=S),
    tool("checkpoint","存下当前场景和留给玩家的决定；无待办时 pending 为空。",scene=S,pending=S),
    tool("create_card","按玩家确认的属性建卡；DM 可为 NPC 建卡。",name=S,profession=S,hp=I,ac=I,background=S,
         abilities=obj(**{k:I for k in ("str","dex","con","int","wis","cha")})),
    tool("start_battle","使用已有角色卡建立遭遇。阵营 pc/npc/enemy，x 为 0–29，y 为 0–19。引擎掷先攻并绘图。",
         title=S,units={"type":"array","items":obj(name=S,side=S,x=I,y=I)}),
    tool("draw_terrain","在当前地图画矩形地形。坐标单位为格；kind 为 wall/water/woods/cover/floor。仅作图示。",label=S,kind=S,x=I,y=I,width=I,height=I),
    tool("move_token","移动当前行动者至指定格，刷新地图。",name=S,x=I,y=I),
    tool("change_hp","按有符号差值更新生命值，负数受伤，正数治疗。",name=S,delta=I),
    tool("next_turn","轮到下一位行动者。"),
    tool("end_battle","结束当前遭遇并收起地图。"),
]
READ_ONLY = {"table_state","lookup"}
