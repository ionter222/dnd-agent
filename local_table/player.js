"use strict";
const abilityNames = {str:"力量",dex:"敏捷",con:"体质",int:"智力",wis:"感知",cha:"魅力"};
const labels = {name:"名称",level:"等级",subclass:"子职业",bonus:"加值",range:"射程",damage:"伤害",
  damage_type:"伤害类型",qty:"数量",traits:"特质",ideals:"理想",bonds:"羁绊",flaws:"缺陷",
  rounds:"剩余回合",prepared:"已准备",description:"说明",school:"学派",duration:"持续时间",
  die:"骰型",total:"总数",used:"已用",base:"基础",temp:"临时",successes:"成功",failures:"失败"};
const signed = n => n>=0 ? "+"+n : String(n);
let panelKey, rosterKey, sheetKey, sheetActor, rolling=false;

function pretty(value) {
  if(Array.isArray(value)) return value.map(pretty).filter(Boolean).join("；") || "无";
  if(value && typeof value==="object") return Object.entries(value).map(([k,v])=>(labels[k]||k)+" "+pretty(v)).join(" · ") || "无";
  if(typeof value==="boolean") return value?"是":"否";
  return value==null || value==="" ? "无" : String(value);
}
function row(parent,title,value) {
  const line=make("div","");line.className="statrow";
  line.append(make("span",title),make("strong",pretty(value))); parent.append(line);
}
function section(parent,title) {
  const group=make("section","");group.append(make("h3",title));parent.append(group);return group;
}
function resultText(r) {
  const terms=r.dice.map(d=>d.detail).join("，");
  return (r.actor||"玩家")+" · "+r.title+" · "+r.expression+" = "+r.total+"（"+terms+(r.modifier?"，修正 "+signed(r.modifier):"")+"）";
}
function showRoll(parent,r) {
  parent.replaceChildren();
  if(!r) return;
  const badge=make("strong",String(r.total));badge.className="dicetotal";
  parent.append(badge,make("span",resultText(r)));
}
async function playerRoll(data) {
  if(rolling || busy || !game){notice("请先选择战役，或等待当前行动完成");return;}
  const requested=game;
  rolling=true;
  try {
    const r=await api("roll",{game,...data});
    if(requested!==game)return;
    if($("folio").open)showRoll($("checkresult"),r);
    notice("");await refresh();
  } catch(err){notice(err.message);if($("folio").open)$("checkresult").textContent=err.message;}
  finally{rolling=false;}
}
function checkButtons(group, values, kind, card) {
  const buttons=make("div","");buttons.className="checkgrid";
  for(const [key,n] of Object.entries(values)){
    const rank=kind==="skills"?(card.skill_expertise?.includes(key)?"专精":card.skill_profs?.includes(key)?"熟练":""):
      card.save_profs?.includes(key)?"熟练":"";
    const b=make("button",(abilityNames[key]||key)+" "+signed(n)+(rank?" · "+rank:""));
    b.onclick=()=>playerRoll({kind,key,actor:card.name,mode:$("sheetmode").value});buttons.append(b);
  }group.append(buttons);
}
function drawSheet() {
  const c=state.cards[sheetActor];if(!c)return;
  const b=state.bonuses[sheetActor],unit=state.encounter?.combatants?.[sheetActor];
  const cache=JSON.stringify([game,c,b,unit]);if(cache===sheetKey)return;sheetKey=cache;
  const parent=$("sheetbody"),mode=$("sheetmode")?.value||"";
  parent.replaceChildren();$("folioName").textContent=c.name;
  const vitals=section(parent,"角色概览");
  for(const [k,v] of Object.entries({"职业":c.classes,"种族":c.race,"玩家":c.player,"背景":c.background,"阵营":c.alignment,"经验":c.xp,
    "生命":c.hp.current+" / "+c.hp.max+"（临时 "+(c.hp.temp||0)+"）","护甲":b.ac+"（"+pretty(c.ac)+"）","速度":c.speed+" 尺",
    "先攻":signed(b.initiative),"熟练加值":signed(b.proficiency),"被动察觉":b.perception}))row(vitals,k,v);
  const stats=section(parent,"六项属性");
  for(const [key,n] of Object.entries(c.abilities))row(stats,abilityNames[key]||key,n+"（"+signed(Math.floor((n-10)/2))+"）");
  const checks=section(parent,"技能与豁免");
  const modeLabel=make("label","检定模式");const select=$("dicemode").cloneNode(true);select.id="sheetmode";select.value=mode;modeLabel.append(select);checks.append(modeLabel,make("h4","技能检定"));
  checkButtons(checks,b.skills,"skills",c);checks.append(make("h4","属性豁免"));checkButtons(checks,b.saves,"saves",c);
  const book=section(parent,"法术书"),sc=c.spellcasting||{};
  row(book,"施法属性",abilityNames[sc.ability]||"无");row(book,"法术豁免 DC",b.spell_dc);
  row(book,"法术攻击",b.spell_attack==null?"无":signed(b.spell_attack));row(book,"专注",sc.concentration);
  row(book,"已记录法术",sc.spells||[]);
  const slots=Object.entries(sc.slots||{});
  if(!slots.length)row(book,"法术位","无");
  for(const [ring,v] of slots)row(book,ring+" 环",v.max-v.used+" / "+v.max+" 可用");
  const status=section(parent,"角色状态");row(status,"持续状态",c.conditions||[]);row(status,"战斗状态",unit?.conditions||[]);
  if(unit)row(status,"反应",unit.reaction_used?"本回合已用":"可用");
  row(status,"死亡豁免",c.death_saves);row(status,"生命骰",c.hit_dice);
  const gear=section(parent,"能力与装备");
  for(const [k,v] of Object.entries({"攻击":c.attacks,"特性":c.features,"工具熟练":c.tool_profs,"武器熟练":c.weapon_profs,
    "物品":c.inventory,"金币":c.gold,"语言":c.languages,"人格":c.personality,"笔记":c.notes}))row(gear,k,v);
  const more=make("details","");more.append(make("summary","查看完整角色卡数据"),make("pre",JSON.stringify(c,null,2)));parent.append(more);
}
function renderPlayerPanel() {
  const rows=Object.values(state.cards);
  const stamp=JSON.stringify([game,rows.map(c=>[c.name,c.classes,c.hp])]);
  if(rosterKey!==stamp){
    const previous=panelKey===game?$("roller").value:"";rosterKey=stamp;
    $("roller").replaceChildren(new Option("玩家",""),...rows.map(c=>new Option(c.name,c.name)));
    $("roller").value=state.cards[previous]?previous:"";
    $("roster").replaceChildren(...rows.map(c=>{
      const button=make("button",c.name+" · "+c.classes[0].name+" · HP "+c.hp.current+"/"+c.hp.max);
      button.onclick=()=>{sheetActor=c.name;sheetKey=null;$("roller").value=c.name;$("checkresult").replaceChildren();drawSheet();$("folio").showModal();};
      return button;
    }));
  }
  panelKey=game;
  const rolls=state.player_rolls||[];
  showRoll($("diceout"),rolls.at(-1));$("rolls").replaceChildren(...rolls.slice().reverse().map(r=>make("li",resultText(r))));
  if($("folio").open)drawSheet();
}
document.addEventListener("DOMContentLoaded",()=>{
  $("closefolio").onclick=()=>$("folio").close();
  $("diceform").onsubmit=ev=>{ev.preventDefault();playerRoll({actor:$("roller").value,expression:$("diceexpr").value,mode:$("dicemode").value});};
  for(const sides of [4,6,8,10,12,20,100]){
    const button=make("button","d"+sides);button.onclick=()=>{
      $("diceexpr").value="1d"+sides;
      if(sides!==20)$("dicemode").value="";
      $("diceform").requestSubmit();
    };$("quickdice").append(button);
  }
});
