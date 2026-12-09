"use strict";
const AtlasModel = (() => {
  const names = {hack:"黑客松",expo:"展会活动",study:"高校项目"};
  const known = value => typeof value === "string" && value.trim() && !/^(未知|待公布|待确认|待核实|详见官网|见官网|以官网为准|暂未公布|未披露|未说明)$/.test(value.trim());
  const delta = (a, b) => Math.round((Date.parse(a+"T00:00:00Z") - Date.parse(b+"T00:00:00Z"))/86400000);
  function state(e, today) {
    if(e.end && e.end < today) return "已结束";
    if(e.submissionDeadline && e.submissionDeadline < today && !e.deadline) return "提交已截止";
    if((e.deadline && e.deadline < today) || e.registration === "closed") return "报名已截止";
    if(e.registration === "open" && (e.registrationChecked || e.checked) && delta(today,e.registrationChecked || e.checked)<=30) return "可报名";
    if(e.registration === "upcoming" && (e.registrationChecked || e.checked) && delta(today,e.registrationChecked || e.checked)<=30) return "尚未开放";
    return "报名待核实";
  }
  function points(e,today) {
    const status=state(e,today);
    const artifacts={
      hack:/提交|演示|原型|作品|可运行|预测文件|控制程序|机器人及|prototype|submission|demo/i,
      expo:/演示|主题演讲|行业会议|采购对接|论坛|keynote|pitch/i,
      study:/海报|报告|研究项目|课题组|结果展示|成绩单|可修.*学分|学位学分|[0-9]+\s*个?.{0,8}学分|poster|transcript/i
    };
    const parts=[
      ["来源可核对", 15, (known(e.organizer)?5:0) + (/^https:\/\//i.test(e.sourceUrl)?6:0) + (e.checked?4:0)],
      ["参与成果", 30, (known(e.summary)?6:0) + (known(e.outcome)?12:0) + (artifacts[e.category]?.test(e.outcome||"")?12:0)],
      ["适合人群", 15, (known(e.audience)?7:0) + (known(e.eligibility)?8:0)],
      ["时间与可参与性", 25, (e.start?5:0)+(e.deadline||e.submissionDeadline||e.end?5:0)+(status==="可报名"?15:status==="尚未开放"?9:status==="报名待核实"?4:0)],
      ["费用与形式", 15, (known(e.city)||known(e.format)?4:0)+(known(e.fee)?5:0)+(/[0-9０-９]|免费|免学费|免.{0,20}学费|free of charge/i.test(e.fee||"")?6:0)]
    ];
    return {parts,score:parts.reduce((sum,p)=>sum+p[2],0)};
  }
  function hackFields(e) {
    if(e.category!=="hack")return e;
    const platform=e.platform||({mlh:"Major League Hacking",devpost:"Devpost",hackster:"Hackster.io",kaggle:"Kaggle"})[e.sourceId];
    const tags=e.tags||[];
    const track=e.track||(tags.includes("硬件")?"含硬件赛道":"");
    const kind=e.kind||({mlh:"黑客松",ethglobal:"黑客松",hackster:"硬件创新赛",devpost:"开发者挑战赛"})[e.sourceId];
    return {...e,platform,track,kind};
  }
  function matchesTrack(e, selected) {
    if(!selected)return true;
    if(selected==="硬件")return ["硬件","软硬结合","含硬件赛道"].includes(e.track);
    if(selected==="软件")return ["软件","软硬结合"].includes(e.track);
    return e.track===selected;
  }
  function searchText(event) {
    return [event.title,event.organizer,event.city,event.summary,event.audience,event.outcome,
      event.sourceName,event.sourceUrl,event.platform,event.track,event.kind,event.publicRole,...(event.tags||[]),...(event.aliases||[])].filter(Boolean).join(" ").normalize("NFKC").toLowerCase();
  }
  function matchesQuery(event, raw) {
    const words=raw.normalize("NFKC").trim().toLowerCase().replace(/\bkanggle\b/g,"kaggle").split(/\s+/);
    const text=searchText(event);
    return words.every(word=>text.includes(word));
  }
  const directories=[
    ["魔搭 AI+∞","AI+∞"],["小红书","小红书"],["哔哩哔哩","bilibili"],
    ["杭州 GOAI","GOAI"],["Kaggle","Kaggle"],["公共部门参与","publicRole"]
  ];
  function inDirectory(e,key) {
    if(e.category!=="hack")return false;
    if(key==="publicRole")return Boolean(e.publicRole);
    if(key==="Kaggle")return /^https?:\/\/(?:www\.)?kaggle\.com\//i.test(e.sourceUrl||"")||e.platform==="Kaggle";
    if(key==="bilibili")return /哔哩哔哩|bilibili/i.test([e.title,e.organizer,e.platform].join(" "));
    return [e.title,e.organizer,...(e.seriesAliases||[])].join(" ").toLowerCase().includes(key.toLowerCase());
  }
  function canonical(raw) {
    try{const u=new URL(raw);u.hash="";[...u.searchParams.keys()].filter(k=>/^utm_|^(ref|fbclid)$/.test(k)).forEach(k=>u.searchParams.delete(k));u.searchParams.sort();return u.href.replace(/\/$/,"");}catch{return "";}
  }
  function merge(seeds,found) {
    const result=[], indices=new Map();
    for(const e of [...seeds,...found]) {
      if(!e.id || !names[e.category] || !/^https?:\/\//i.test(e.sourceUrl)) continue;
      const url=canonical(e.sourceUrl), title=(e.title||"").toLowerCase().replace(/\s/g,"");
      const keys=["id|"+e.id, url+"|title|"+title+"|"+(e.edition||e.start||"")];
      if(e.start) keys.push(e.category+"|"+title+"|"+e.start);
      if(e.edition) keys.push(url+"|edition|"+e.edition);
      for(const src of [e.sourceUrl,...(e.additionalSources||[]).filter(x=>typeof x==="string")]){
        let u;
        try{u=new URL(src)}catch{continue}
        const host=u.hostname.replace(/^www\./,"");
        const slug=host==="kaggle.com"&&u.pathname.match(/^\/competitions\/([^/]+)/);
        const eventId=host==="modelscope.cn"&&u.pathname.match(/^\/events\/(\d+)/);
        const round=host==="mseo-ai-inf.ms.show"&&u.pathname.match(/^\/editions\/(\d+)/);
        const challenge=host==="hackster.io"&&u.pathname.match(/^\/contests\/([^/]+)/);
        if(slug)keys.push("kaggle|"+slug[1]);
        if(/^[a-z0-9-]+\.devpost\.com$/i.test(host) && host!=="info.devpost.com" &&
           /^\/(?:rules|details|overview)?\/?$/.test(u.pathname))keys.push("devpost|"+host);
        if(eventId)keys.push("modelscope|"+eventId[1]);
        if(round)keys.push("aistudio|"+round[1]);
        if(challenge)keys.push("hackster|"+challenge[1]);
      }
      const index=keys.map(key=>indices.get(key)).find(i=>i!==undefined);
      if(index===undefined){
        keys.forEach(key=>indices.set(key,result.length));
        result.push({...e});
      }else{
        const previous=result[index], newer=(e.checked||"")>(previous.checked||"");
        const registrationChecked=previous.registrationChecked||previous.checked;
        for(const field of ["start","end","deadline","city","region","format","summary","audience","outcome","eligibility","fee","track","kind","platform","submissionDeadline","directoryUrl"]){
          const temporal=["start","end","deadline"].includes(field);
          if(known(e[field]) && (!known(previous[field]) || (temporal&&newer))) previous[field]=e[field];
        }
        if(e.registration && e.registration!=="unknown" && (e.registrationChecked||e.checked)>=registrationChecked){
          previous.registration=e.registration;
          previous.registrationChecked=e.registrationChecked||e.checked;
        }else if(registrationChecked){previous.registrationChecked=registrationChecked}
        if(newer)previous.checked=e.checked;
        keys.forEach(key=>indices.set(key,index));
      }
    }
    return result;
  }
  return {names,state,points,delta,merge,hackFields,matchesTrack,searchText,matchesQuery,directories,inDirectory};
})();
if(typeof module!=="undefined")module.exports=AtlasModel;
