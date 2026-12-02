"use strict";
const $ = id => document.getElementById(id);
const dialog = document.querySelector("dialog");
let home, game = "", state, busy = false, submitEditor, historyKey;
async function api(path, data) {
  const response = await fetch("/api/" + path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "请求失败");
  return result;
}
function notice(msg) { $("status").textContent = msg; }
function make(tag, text) { const n=document.createElement(tag); n.textContent=text; return n; }
function list(id, entries) {
  $(id).replaceChildren(...entries.map(text=>{const n=make("div",text); n.className="row"; return n;}));
}
async function init(preferred) {
  home = await api("home",{});
  $("games").replaceChildren(...home.games.map(g=>new Option(g,g)));
  game = home.games.includes(preferred) ? preferred : home.games[0] || "";
  $("games").value = game;
  for(const id of ["card","import","message"]) $(id).disabled=!game;
  await refresh();
}
async function refresh() {
  if(!game) return;
  const requested = game;
  const next = await api("view",{game});
  if(requested!==game) return;
  state=next;
  $("title").textContent=game; $("dm").textContent="地下城主 · "+state.dm;
  $("scene").textContent=state.scene; $("pending").textContent=state.pending || "尚无待办决定。";
  renderPlayerPanel();
  list("library",state.sources.map(s=>s.kind+" · "+s.name));
  const key=JSON.stringify([game,state.history]);
  if(key!==historyKey) {
    historyKey=key;
    $("history").replaceChildren(...state.history.map(m=>{
      const p=make("p",""); p.append(make("b",m.role==="user"?"玩家":state.dm),document.createTextNode(m.content)); return p;
    }));
    $("history").scrollTop=$("history").scrollHeight;
  }
  draw(state.encounter);
}
function draw(b) {
  const canvas=$("map"), ctx=canvas.getContext("2d"), cell=30;
  ctx.clearRect(0,0,900,600); ctx.strokeStyle="#39453c";
  const land={wall:"#656662",water:"#345b68",woods:"#365840",cover:"#705d41",floor:"#47423a"};
  for(const t of b?.terrain || []){
    ctx.fillStyle=land[t.kind];ctx.fillRect(t.x*cell,t.y*cell,t.width*cell,t.height*cell);
    ctx.fillStyle="#e3decd";ctx.font="14px sans-serif";ctx.textAlign="left";
    ctx.fillText(t.label,t.x*cell+4,t.y*cell+16,t.width*cell-6);
  }
  ctx.beginPath();
  for(let x=0;x<=900;x+=cell){ctx.moveTo(x,0);ctx.lineTo(x,600);}
  for(let y=0;y<=600;y+=cell){ctx.moveTo(0,y);ctx.lineTo(900,y);}
  ctx.stroke();
  if(!b){$("turn").textContent="进入战斗后显示单位与先攻。";list("tokens",[]);return;}
  const current=b.order[b.turn_index];
  $("turn").textContent=b.name+" · 第 "+b.round+" 轮 · "+current+" 行动";
  const colors={pc:"#8bc0ef",npc:"#9bcca5",enemy:"#ec997e"};
  list("tokens",b.order.map((name,i)=>{
    const u=b.combatants[name], x=u.pos.x*cell+15,y=u.pos.y*cell+15;
    ctx.beginPath();ctx.arc(x,y,12,0,2*Math.PI);ctx.fillStyle=colors[u.side];ctx.fill();
    if(name===current){ctx.strokeStyle="#ffe6a5";ctx.lineWidth=3;ctx.stroke();ctx.lineWidth=1;}
    ctx.fillStyle="#111";ctx.textAlign="center";ctx.font="bold 16px sans-serif";ctx.fillText(String(i+1),x,y+5);
    return (i+1)+". "+name+" · ("+u.pos.x+", "+u.pos.y+") · HP "+state.cards[name].hp.current;
  }));
}
function field(key,title,value="",choices=null,type="text") {
  const l=make("label",title), input=document.createElement(choices?"select":"input");
  if(choices) input.append(...choices.map(x=>new Option(x,x))); else input.type=type;
  input.name=key;input.value=value;l.append(input);return l;
}
function edit(title,fields,fn,note="") {
  notice("");$("dialogTitle").textContent=title;
  $("fields").replaceChildren(...fields,make("p",note));submitEditor=fn;dialog.showModal();
}
$("cancel").onclick=()=>dialog.close();
$("editor").onsubmit=async ev=>{
  ev.preventDefault();$("save").disabled=true;
  try{await submitEditor(Object.fromEntries(new FormData(ev.target)));dialog.close();notice("已保存");}
  catch(err){$("fields").lastChild.textContent=err.message;}finally{$("save").disabled=false;}
};
$("new").onclick=()=>edit("建立战役",[field("game","战役名"),field("dm","地下城主",home.dms[0],home.dms)],async a=>{
  const r=await api("new",a);localStorage.setItem("table",r.game);await init(r.game);
});
$("settings").onclick=()=>edit("模型设置",[field("base","API Base URL",localStorage.getItem("base")||"https://api.openai.com/v1"),
  field("model","模型 ID",localStorage.getItem("model")||""),field("key","API Key","","","password")],
  async a=>{await api("config",a);localStorage.setItem("base",a.base);localStorage.setItem("model",a.model);},
  "使用支持工具调用的 Chat Completions 接口。密钥仅存于服务进程内。对话、角色和命中的资料片段会发给此服务。");
$("card").onclick=()=>edit("创建角色卡",[field("name","姓名"),field("profession","职业","战士"),field("hp","初始生命","10",null,"number"),
  field("ac","护甲等级","10",null,"number"),field("abilities","力量 / 敏捷 / 体质 / 智力 / 感知 / 魅力","15,14,13,12,10,8"),field("background","背景"),field("skills","熟练技能（以顿号分隔）"),field("ability","施法属性（可留空）","",["","int","wis","cha","str","dex","con"]),field("spells","已知法术（以顿号分隔）"),field("slots","一至九环法术位上限（依次填，逗号分隔）")],
  async a=>{const values=a.abilities.split(/[,，\s]+/).map(Number);if(values.length!==6)throw Error("请填写六项属性");
    const {skills,ability,spells,slots,...basic}=a;
    const split=text=>text.split(/[,，、]+/).map(x=>x.trim()).filter(Boolean);
    await api("card",{game,training:{skills:split(skills),ability,spells:split(spells),slots:split(slots).map(Number)},card:{...basic,hp:Number(a.hp),ac:Number(a.ac),abilities:Object.fromEntries(["str","dex","con","int","wis","cha"].map((k,i)=>[k,values[i]]))}});await refresh();});
$("import").onclick=()=>edit("导入资料",[field("kind","分类","规则",["规则","模组","世界观"]),field("file","文件","",null,"file")],async a=>{
  if(!a.file.size || a.file.size>16*1024*1024)throw Error("请选择 16 MiB 以内的文件");
  const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(a.file);});
  await api("import",{game,name:a.file.name,kind:a.kind,data});await refresh();
},"支持 UTF-8 TXT、Markdown 和文字版 PDF。同名资料会更新。");
$("games").onchange=async()=>{game=$("games").value;localStorage.setItem("table",game);await refresh();};
$("chat").onsubmit=async ev=>{
  ev.preventDefault();if(busy||!game)return;busy=true;const button=ev.target.querySelector("button");button.disabled=true;$("games").disabled=true;
  notice("DM 正在处理这一轮行动…");
  try{await api("chat",{game,message:$("message").value});$("message").value="";await refresh();notice("");}
  catch(err){notice(err.message);}finally{busy=false;button.disabled=false;$("games").disabled=false;}
};
init(localStorage.getItem("table")).catch(err=>notice(err.message));
setInterval(()=>{if(!busy && !document.hidden && !dialog.open)refresh().catch(err=>notice(err.message));},2500);
