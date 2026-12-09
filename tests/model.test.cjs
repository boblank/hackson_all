const {test}=require("node:test");
const assert=require("node:assert/strict");
const {merge,points,state}=require("../public/model.js");

const base={id:"seed",category:"study",sourceUrl:"https://example.edu/program",title:"Research Visit",checked:"2026-12-08",registration:"open"};
test("closing date and registration verification age",()=>{
  assert.equal(state({...base,deadline:"2026-12-08"},"2026-12-08"),"可报名");
  assert.equal(state({...base,deadline:"2026-12-08"},"2026-12-09"),"报名已截止");
  assert.equal(state({...base,checked:"2027-02-01",registrationChecked:"2026-12-08"},"2027-02-01"),"报名待核实");
});
test("editions survive shared pages and titles; identical events collapse",()=>{
  const first={...base,start:"2027-06-01",edition:"2027"};
  const next={...base,id:"next",start:"2028-06-01",edition:"2028"};
  const another={...base,id:"another",title:"Exchange",start:first.start};
  const copy={...first,id:"copy",sourceUrl:"https://example.edu/apply"};
  assert.deepEqual(merge([first],[next,another,copy]).map(e=>e.id),["seed","next","another"]);
});
test("new page checks preserve the earlier verification date for inherited open status",()=>{
  const update={...base,id:"new",checked:"2027-02-02",registration:"unknown"};
  const [e]=merge([base],[update]);
  assert.equal(e.checked,update.checked);
  assert.equal(state(e,"2027-02-02"),"报名待核实");
});
test("scores are reproducible, bounded and explainable",()=>{
  const seeds=require("../data/events.json"), found=require("../data/discovered.json");
  for(const e of merge(seeds,found)){
    const result=points(e,"2026-12-08");
    assert.deepEqual(result,points(e,"2026-12-08"));
    assert.equal(result.parts.reduce((s,p)=>s+p[2],0),result.score);
    assert.ok(result.score>=0&&result.score<=100);
  }
});
test("the requested hackathon directories resolve real events, including archives",()=>{
  const m=require("../public/model.js");
  const rows=m.merge(require("../data/events.json"),require("../data/discovered.json")).map(m.hackFields);
  const inSeries=key=>rows.filter(e=>m.inDirectory(e,key));
  assert.ok(inSeries("AI+∞").length>=3);
  assert.ok(inSeries("小红书").some(e=>m.state(e,"2026-12-09")==="已结束"));
  assert.ok(inSeries("bilibili").some(e=>e.title.includes("S2")));
  assert.ok(inSeries("GOAI").some(e=>e.organizer.includes("基金会")));
  assert.ok(inSeries("Kaggle").filter(e=>e.kind==="数据竞赛").length>=4);
  for(const e of inSeries("Kaggle"))assert.ok(m.matchesQuery(e,"kanggle"));
  assert.equal(m.inDirectory({category:"hack",title:"其他赛事",organizer:"其他主办方",aliases:["小红书"]},"小红书"),false);
  assert.ok(rows.some(e=>e.track==="硬件"&&m.matchesTrack(e,"硬件")));
  assert.ok(rows.some(e=>e.track==="软硬结合"&&m.matchesTrack(e,"硬件")&&m.matchesTrack(e,"软件")));
});
test("Kaggle rules and overview represent the same competition; different slugs remain distinct",()=>{
  const entry={...base,category:"hack",sourceUrl:"https://www.kaggle.com/competitions/challenge-a/overview/rules"};
  const discovery={...entry,id:"a",title:"Another language",sourceUrl:"https://kaggle.com/competitions/challenge-a"};
  const next={...entry,id:"b",sourceUrl:"https://kaggle.com/competitions/challenge-b"};
  assert.equal(merge([entry],[discovery,next]).length,2);
});
test("an expired submission window cannot be shown as accepting new participants",()=>{
  assert.equal(state({...base,submissionDeadline:"2026-12-08"},"2026-12-09"),"提交已截止");
});

test("Devpost rules and the competition page count once across sources",()=>{
  const rules={...base,id:"rules",sourceUrl:"https://sample.devpost.com/rules"};
  const page={...base,id:"sample",title:"English title",sourceUrl:"https://sample.devpost.com/"};
  const other={...page,id:"another",title:"Another",sourceUrl:"https://another.devpost.com/"};
  assert.equal(merge([rules],[page,other]).length,2);
});
