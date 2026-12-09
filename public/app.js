"use strict";
const data=JSON.parse(document.querySelector("#atlas-data").textContent);
const {names,state,points,delta,merge,hackFields,matchesTrack,matchesQuery,directories,inDirectory}=AtlasModel;
const $=s=>document.querySelector(s);
const escapeHtml=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const esc=escapeHtml;
const paths={
 search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.2"/>',sparkles:'<path d="M12 3c.7 5 2.2 7 7 8-4.7 1-6.4 3-7 8-1-5-2.4-7-7-8 4.6-1 6.2-3 7-8zM19 2v4m-2-2h4"/>',layers:'<path d="m12 3 9 5-9 5-9-5 9-5zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',radar:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="m12 12 7-7"/>',sort:'<path d="M5 5h14M5 11h11M5 17h7"/>',list:'<path d="M8 6h12M8 12h12M8 18h12M4 6h.1M4 12h.1M4 18h.1"/>',hack:'<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-13-3 16"/>',expo:'<path d="M3 20h18M5 20V7l7-4 7 4v13M9 10v.2m6-.2v.2m-6 4v.2m6-.2v.2m-5 5v-2h4v2"/>',study:'<path d="m2 9 10-5 10 5-10 5L2 9zm4 2v5c3 4 9 4 12 0v-5m4-2v8"/>',pin:'<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.4"/>',date:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',bookmark:'<path d="M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4z"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',star:'<path d="m12 2 2.9 6.4 7 1-5 5 .9 7-5.8-3.2-6 3.2 1-7-5-5 7-1z"/>',org:'<path d="M3 21h18M5 21V6l10-3v18m0-12h4v12M8 9h3m-3 4h3m-3 4h3"/>'};
const ico=k=>'<svg class="ico" aria-hidden="true" viewBox="0 0 24 24">'+(paths[k]||"")+'</svg>';
document.querySelectorAll("[data-icon]").forEach(n=>n.innerHTML=ico(n.dataset.icon));
const now=new Date(), today=[now.getFullYear(),String(now.getMonth()+1).padStart(2,"0"),String(now.getDate()).padStart(2,"0")].join("-");
const events=merge(data.events||[], data.discovered||[]).map(hackFields).map(e=>({...e,...points(e,today),status:state(e,today)}));
const byId=new Map(events.map(e=>[e.id,e])), sources=data.sources||[], health=data.health||{}, graphics=data.graphics||{};
const usable=e=>!["已结束","报名已截止","提交已截止"].includes(e.status);
let saved;
try{const v=JSON.parse(localStorage.getItem("atlas.saved")||"[]");saved=new Set(Array.isArray(v)?v:[])}catch{saved=new Set()}
const ui={page:"home",cat:"hack",directory:"",limit:12};
const chip=e=>'<span class="score" title="活动推荐分">'+ico("star")+e.score+'</span>';
const smallDate=d=>d?d.replace(/-/g,"."):"日期待公布";
const where=e=>e.city||e.region||e.format||"地点待公布";
function feature(e){
 const date=e.category==="hack" && e.deadline?"截止 "+smallDate(e.deadline):smallDate(e.start);
 return '<button class="feature" data-event="'+esc(e.id)+'"><div class="featurePic"><img src="'+esc(graphics[e.category]||"img/"+e.category+".jpg")+'" alt=""><span class="picTag">'+ico(e.category)+names[e.category]+'</span></div><div class="featureBody"><div class="featureTitle"><strong>'+esc(e.title)+'</strong>'+chip(e)+'</div><div class="featureMeta"><span>'+ico("pin")+esc(where(e))+'</span><span>'+ico("date")+esc(date)+'</span></div></div></button>';
}
const best=(a,b)=>b.score-a.score||String(a.deadline||"9999").localeCompare(b.deadline||"9999")||a.id.localeCompare(b.id);
const preferred=["atlas-28i962gj-2027","ces-2027","eth-ssrf-2027"];
const picks=["hack","expo","study"].map((c,i)=>{const choice=byId.get(preferred[i]);return choice&&usable(choice)?choice:events.filter(e=>e.category===c&&usable(e)).sort(best)[0]}).filter(Boolean);
$("#features").innerHTML=picks.map(feature).join("");
const checked=events.map(e=>e.checked).filter(Boolean).sort().at(-1);
$("#dateStamp").textContent="黑客松与竞赛 "+events.filter(e=>e.category==="hack").length+" 项"+(checked?"  ·  最近核对 "+smallDate(checked):"");
function tabs(){
 $("#categories").innerHTML=Object.entries({all:"全部活动",...names}).map(([k,v])=>'<button aria-pressed="'+(k===ui.cat)+'" class="'+(k===ui.cat?"on":"")+'" data-cat="'+k+'">'+ico(k==="all"?"grid":k)+v+'</button>').join("");
}
const kinds=[...new Set(events.filter(e=>e.category==="hack" && e.kind).map(e=>e.kind))].sort();
$("#kind").insertAdjacentHTML("beforeend",kinds.map(k=>'<option>'+esc(k)+'</option>').join(""));
function renderDirectory(){
 const pane=$("#hackDirectory"), hack=ui.cat==="hack";
 pane.hidden=ui.page!=="home"||!(hack||ui.cat==="all");
 $("#trackLabel").hidden=!hack;
 $("#statusLabel").hidden=hack;
 $("#hackStatus").hidden=!hack;
 $("#kindLabel").hidden=!hack;
 if(pane.hidden)return;
 pane.innerHTML='<span class="directoryTitle">历届专题</span>'+directories.map(([label,key])=>{
   const count=events.filter(e=>inDirectory(e,key)).length;
   return count?'<button data-directory="'+esc(key)+'" aria-pressed="'+(ui.directory===key)+'">'+esc(label)+' <small>'+count+'</small></button>':"";
 }).join("");
}
const regions=[...new Set(events.map(e=>e.region).filter(Boolean))].sort();
$("#region").insertAdjacentHTML("beforeend",regions.map(r=>'<option>'+esc(r)+'</option>').join(""));
function row(e){
 const deadline=e.deadline||e.submissionDeadline;
 const deadlineLabel=e.deadline?"报名截止":"作品截止";
 const showDue=e.category==="hack" && usable(e) && deadline;
 const d=showDue?deadline:e.start||deadline, badge=d?'<small>'+Number(d.slice(5,7))+' 月</small><b>'+d.slice(8)+'</b>':'<small>日期</small><b>—</b>';
 return '<article class="eventRow"><div class="dateBlock" title="'+esc(d?(showDue?deadlineLabel+" ":e.start?"开始于 ":"截止于 ")+d:"日期待公布")+'">'+badge+'</div><div class="rowMain"><div class="tags"><span class="cat '+e.category+'">'+esc(e.kind||names[e.category])+'</span>'+(e.track?'<span class="direction">'+esc(e.track)+'</span>':'')+'<span class="state '+(e.status==="可报名"?"open":"")+'">'+e.status+'</span></div><button class="rowTitle" data-event="'+esc(e.id)+'">'+esc(e.title)+'</button><div class="meta"><span>'+ico("org")+esc(e.organizer||(e.sourceName?"来源 · "+e.sourceName:"主办方待核实"))+'</span><span>'+ico("pin")+esc(where(e))+'</span>'+(showDue?'<span class="rowDue">'+ico("date")+deadlineLabel+' '+esc(smallDate(deadline))+'</span>':e.start?'<span>'+ico("date")+'开始 '+esc(smallDate(e.start))+'</span>':'')+'</div></div><div class="rowRight">' +chip(e)+'<button class="iconButton '+(saved.has(e.id)?"saved":"")+'" data-save="'+esc(e.id)+'" aria-label="'+(saved.has(e.id)?"取消收藏":"收藏")+esc(e.title)+'" aria-pressed="'+saved.has(e.id)+'">'+ico("bookmark")+'</button></div></article>';
}
function inStatus(e,status){
 if(status==="all")return true;
 if(status==="open")return e.status==="可报名";
 if(status==="pending")return usable(e)&&e.status!=="可报名";
 return status==="current"?usable(e):!usable(e);
}
function renderStatusChoices(rows,status){
 const box=$("#hackStatus");
 box.replaceChildren();
 for(const option of $("#status").options){
   const button=document.createElement("button");
   button.dataset.status=option.value;
   button.setAttribute("aria-pressed",String(status===option.value));
   const count=document.createElement("strong");
   count.textContent=rows.filter(e=>inStatus(e,option.value)).length;
   button.append(option.textContent," ",count);
   box.append(button);
 }
}
function filtered(){
 const q=$("#query").value.trim().toLocaleLowerCase(),r=$("#region").value,s=$("#status").value,g=$("#stage").value;
 const stages={hs:/高中|中学生|高一|高二|高三|high.school|secondary/i,ug:/本科|大学生|undergrad/i,grad:/硕士|研究生|博士|\bgraduate student/i};
 const candidates=events.filter(e=>(ui.page!=="saved"||saved.has(e.id))&&(ui.cat==="all"||e.category===ui.cat)&&(!r||r===e.region)&&(!q||matchesQuery(e,q))&&(!ui.directory||inDirectory(e,ui.directory))&&(ui.cat!=="hack"||(matchesTrack(e,$("#track").value)&&(!$("#kind").value||e.kind===$("#kind").value)))&&(!g||stages[g].test((e.audience||"").split("·")[0])));
 if(ui.cat==="hack")renderStatusChoices(candidates,s);
 const list=candidates.filter(e=>inStatus(e,s));
 const sort=$("#sort").value;
 const dateKey=e=>(sort==="deadline"?(e.deadline||e.submissionDeadline):e.start)||"9999";
 const rank=(a,b)=>Number(usable(b))-Number(usable(a))||Number(b.status==="可报名")-Number(a.status==="可报名")||best(a,b);
 return list.sort(sort==="score"?(ui.cat==="hack"?rank:best):(a,b)=>dateKey(a).localeCompare(dateKey(b))||best(a,b));
}
function render(){
 const source=ui.page==="sources", home=ui.page==="home";
 $("#hero").hidden=!home;$("#picks").hidden=!home||!picks.length||ui.cat==="hack";$("#feed").hidden=source;$("#sources").hidden=!source;
 document.querySelectorAll(".bar nav button").forEach(b=>{b.classList.toggle("active",b.dataset.nav===ui.page);b.setAttribute("aria-current",b.dataset.nav===ui.page?"page":"false")});
 if(source){renderSources();return}
 tabs();renderDirectory();const list=filtered();
 $("#feedTitle").innerHTML='<i class="sectionIcon">'+ico(home?"layers":"bookmark")+'</i>'+(home?"活动索引":"我的收藏");
 $("#feedCount").textContent=list.length+" 项活动";
 const shown=ui.cat==="hack"?Math.max(100,ui.limit):ui.limit;
 $("#list").innerHTML=list.slice(0,shown).map(row).join("")||'<div class="empty">'+(ui.page==="saved"&&!saved.size?"尚未收藏活动。点击活动旁的书签即可保存。":"没有符合条件的活动。")+' <button class="linkButton" data-act="reset">清除筛选</button></div>';
 $("#more").hidden=list.length<=shown;
}
const soon=events.filter(usable).map(e=>{
 const due=e.deadline||e.submissionDeadline;
 return {e,due,label:e.deadline?"截止":"交作品"};
}).filter(x=>x.due && x.due>=today).sort((a,b)=>a.due.localeCompare(b.due)).slice(0,4);
$("#deadlines").innerHTML=soon.map(({e,due,label})=>'<button class="deadline" data-event="'+esc(e.id)+'"><strong>'+esc(e.title)+'</strong><span class="dlMeta"><b>'+(!delta(due,today)?"今日":"剩 "+delta(due,today)+" 天")+'</b>'+smallDate(due)+' '+label+'</span></button>').join("")||'<p class="small">近期暂无已确认的截止日。</p>';
$("#sourceSummary").textContent="已配置 "+sources.length+" 个采集入口。活动详情保留原始出处与最近核对日期。";
function link(url,title,cls=""){
 try{if(!/^https?:$/.test(new URL(url).protocol))return ""}catch{return ""}
 return '<a class="'+cls+'" target="_blank" rel="noopener noreferrer" href="'+esc(url)+'">'+esc(title)+'</a>';
}
function renderSources(){
 const logs=new Map((health.sources||[]).map(h=>[h.id,h]));
 const recent=(health.runs||[]).slice(-5).reverse();
 function localTime(value){
   if(!value)return "暂无记录";
   const d=new Date(value);
   return Number.isNaN(d.getTime())?"时间待核实":d.toLocaleString("zh-CN",{hour12:false,timeZoneName:"short"});
 }
 const runBox=$("#runSummary");
 runBox.innerHTML="";
 if(recent.length){
   const title=document.createElement("h3");
   title.textContent="最近抓取批次";
   runBox.append(title);
   for(const r of recent){
     const line=document.createElement("p");
     line.textContent=localTime(r.finishedAt)+" · 尝试 "+r.attempted+" 源，读到页面或接口 "+r.reached+" 源，解析 "+r.parsedRows+" 条，新增采集记录 "+r.addedRecords+" 条，部分完成 "+r.partial+" 源，失败 "+r.errors+" 源。";
     runBox.append(line);
   }
 }
 if(data.generatedAt){
   const note=document.createElement("p");
   note.textContent="离线快照生成于 "+localTime(data.generatedAt)+"。离线文件仅展示生成时的计划。";
   runBox.append(note);
 }else if(typeof data.continuousWorkerActive==="boolean"){
   const note=document.createElement("p");
   note.textContent="连续采集进程"+(data.continuousWorkerActive?"正在运行":"当前未检测到")+"。独立系统定时任务可按分钟触发单次检查。";
   runBox.append(note);
 }
 $("#sourceList").className="sourceGrid";$("#sourceList").innerHTML=sources.map(s=>{const h=logs.get(s.id);const status=({ok:"已采集",success:"已采集",error:"抓取失败",failed:"抓取失败",monitor:"仅监测",monitored:"仅监测",blocked:"抓取受阻",unchanged:"页面无变化",empty:"未发现活动",partial:"部分完成"})[h?.status]||h?.status||"尚无抓取记录";return '<article class="sourceCard"><h3>'+esc(s.name)+'</h3><span class="cat '+esc(s.category)+'">'+esc(names[s.category]||"活动")+'</span><p>'+esc(s.mode==='monitor'?'跟踪页面变更':'解析活动来源')+' · '+esc(status)+(typeof h?.count==="number"?" · "+h.count+" 条":"")+'</p>'+(s.coverage?'<p>'+esc(s.coverage)+'</p>':'')+(h?.detail?'<p>'+esc(/nodename nor servname|name resolution|getaddrinfo/i.test(h.detail)?"当前运行环境无法解析信源域名。":h.detail)+'</p>':'')+'<p>最近尝试 '+esc(localTime(h?.lastChecked||h?.lastAttempt||h?.checkedAt))+'</p>'+'<p>最近解析出活动 '+esc(localTime(h?.lastSuccess))+'</p><p>下次计划检查 '+esc(localTime(h?.nextDue))+'</p>'+(h?.snapshotVerified?'<p>'+esc(h.snapshotMethod||'官方页面快照')+' · '+esc(h.snapshotVerified)+' · '+esc(h.snapshotCount)+' 条</p>':'')+link(s.url,"打开信源")+'</article>'}).join("")||'<p>暂无信源记录。</p>';
}
function show(label,html){
 const d=$("#detail");$("#dialogLabel").textContent=label;$("#dialogBody").innerHTML=html;if(!d.open)d.showModal();d.scrollTop=0;
}
function facts(key,value,wide=false){return '<div class="'+(wide?"wide":"")+'"><dt>'+key+'</dt><dd>'+esc(value||"官方信息待补充")+'</dd></div>'}
function showEvent(id){
 const e=byId.get(id);if(!e)return;
 const why=e.outcome||e.summary||"可从原始来源进一步核对参与价值。";
 const entries=Object.entries(e.evidence||{}).filter(([,v])=>typeof v==="string");
 const extra=[...(e.additionalSources||[]),...(e.directoryUrl?[{url:e.directoryUrl,name:"活动目录依据"}]:[])].map(s=>typeof s==="string"?link(s,"补充来源"):link(s.url||s.sourceUrl,s.name||s.title||"补充来源")).filter(Boolean);
 show((e.kind||names[e.category])+' · '+e.status,'<h2>'+esc(e.title)+'</h2><p>'+esc(e.summary||"详见原始活动页面。")+'</p><dl class="facts">'+facts("主办方",e.organizer)+(e.track?facts("项目方向",e.track):"")+(e.platform?facts("赛事平台",e.platform):"")+(e.publicRole?facts("公共机构角色",e.publicRole,true):"")+facts("地点 / 形式",[where(e),e.format].filter((x,i,a)=>x&&a.indexOf(x)===i).join(" · "))+facts("活动日期",e.start?smallDate(e.start)+(e.end&&e.end!==e.start?" – "+smallDate(e.end):""):"待公布")+facts(e.submissionDeadline?"报名截止":"申请 / 提交截止",e.deadline?smallDate(e.deadline):"待公布")+(e.submissionDeadline?facts("作品提交截止",smallDate(e.submissionDeadline)):"")+facts("适合人群",e.audience,true)+facts("报名条件",e.eligibility,true)+facts("参与成果",e.outcome,true)+facts("费用与资助",e.fee,true)+'</dl><details class="scoreParts"><summary>推荐分 '+e.score+' / 100 · 查看依据</summary><p>'+esc(why)+'</p><ul>'+e.parts.map(p=>'<li>'+p[0]+'　'+p[2]+' / '+p[1]+'</li>').join("")+'</ul></details>'+(entries.length?'<details class="small"><summary>来源核对摘要</summary><ul>'+entries.map(([,v])=>'<li>'+esc(v)+'</li>').join("")+'</ul></details>':'')+'<p class="small">'+esc(e.sourceName||"原始来源")+' · 核对日期 '+esc(e.checked||"待核实")+'</p><div class="dialogActions">'+link(e.sourceUrl,"查看原始活动页","primary")+'<button class="linkButton" data-dialogsave="'+esc(id)+'">'+ico("bookmark")+(saved.has(id)?"取消收藏":"收藏活动")+'</button></div>'+(extra.length?'<p class="small">'+extra.join(" · ")+'</p>':''));
}
function method(){
 show("评分说明","<h2>活动推荐分如何计算？</h2><p>总分 100，按活动页面可核对的信息累计。同一份记录在同一天会得到相同分数。</p><dl>"+[
 ["来源可核对 · 15 分","主办方 5 分，HTTPS 原始链接 6 分，记录核对日期 4 分。"],
 ["参与成果 · 30 分","内容摘要 6 分，已知参与成果 12 分。另有 12 分取决于类别：黑客松看可提交、可运行或可演示的作品，展会看演示、主题演讲或行业对接等具体形式，高校项目看研究报告、课题组实践、展示或学分。"],
 ["适合人群 · 15 分","受众明确 7 分，报名条件明确 8 分。"],
 ["时间与可参与性 · 25 分","开始日期和截止或结束日期各 5 分。近期证实开放报名加 15 分，尚未开放加 9 分，报名待核实加 4 分。"],
 ["费用与形式 · 15 分","地点或形式明确 4 分，有费用或资助说明 5 分，说明含数字或明确免费、免学费再加 6 分。"]].map(([a,b])=>facts(a,b,true)).join("")+"</dl><p class='small'>未知字段计 0 分，定价高低和学校名次均不加分。高校项目的成果可供准备申请材料时参考，录取决定由申请院校作出。开放状态超过 30 天未经复核会转为待核实。</p>"+link("https://github.com/KKKKhazix/AIHOT","参考项目 AIHOT"));
}
function reset(page="home"){
 ui.page=page;ui.cat="all";ui.directory="";ui.limit=12;for(const k of ["region","stage","query","track","kind"])$("#"+k).value="";$("#sort").value="score";$("#status").value=page==="saved"?"all":"current";$("#queryBox").hidden=true;render();
}
function search(){reset("home");$("#queryBox").hidden=false;$("#status").value="all";render();$("#query").focus();$("#feed").scrollIntoView({block:"start"})}
function toggle(id){if(!byId.has(id))return;saved.has(id)?saved.delete(id):saved.add(id);try{localStorage.setItem("atlas.saved",JSON.stringify([...saved]))}catch{}render()}
document.addEventListener("click",ev=>{
 const b=ev.target.closest("button");if(!b){if(ev.target===$("#detail"))$("#detail").close();return}
 if(b.dataset.nav){reset(b.dataset.nav);if(b.dataset.nav==="home"){ui.cat="hack";render()}window.scrollTo(0,0)}
 if(b.dataset.cat){
   ui.cat=b.dataset.cat;ui.directory="";ui.limit=12;
   $("#track").value="";$("#kind").value="";
   $("#status").value=ui.page==="saved"||$("#query").value?"all":"current";
   render();
 }
 if(b.dataset.status){
   $("#status").value=b.dataset.status;
   ui.limit=12;
   render();
 }
 if(b.dataset.directory){
   const selected=ui.directory===b.dataset.directory?"":b.dataset.directory;
   reset("home");ui.cat="hack";ui.directory=selected;$("#status").value=selected?"all":"current";render();
 }
 if(b.dataset.event)showEvent(b.dataset.event);
 if(b.dataset.save)toggle(b.dataset.save);
 if(b.dataset.dialogsave){toggle(b.dataset.dialogsave);showEvent(b.dataset.dialogsave)}
 if(b.id==="more"){ui.limit=ui.cat==="hack"?Math.max(ui.limit,100)+50:ui.limit+12;render()}
 switch(b.dataset.act){
 case "method":method();break;case "search":search();break;case "close":$("#detail").close();break;
 case "reset":{
   const category=ui.cat;
   reset(ui.page);ui.cat=category;render();break;
 }case "closeSearch":$("#query").value="";$("#queryBox").hidden=true;render();break;
 case "credits":show("图片来源","<h2>活动主题配图</h2><p>三张封面均为 AI 生成的示意图。</p>"+(data.credits||[]).map(c=>'<p class="small">'+esc(c.description)+" · "+esc(c.source)+'</p>').join(""));break;
 }
});
for(const k of ["region","stage","status","sort","query","track","kind"])$("#"+k).addEventListener(k==="query"?"input":"change",()=>{ui.limit=12;render()});
document.addEventListener("keydown",e=>{if(e.key==="/"&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!$("#detail").open&&!["INPUT","TEXTAREA","SELECT"].includes(document.activeElement.tagName)){e.preventDefault();search()}});
render();
