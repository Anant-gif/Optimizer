"use strict";
const $ = id => document.getElementById(id);
const content = $("content");
const state = {view:"comparison", index:0, all:false, dirty:false, member:"all", page:0};
let input, report, draft, terms;
const node = (tag, cls="", ...children) => {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...children);
  return el;
};
const box = (cls,...children) => node("div",cls,...children);
const title = text => node("h2","",text);
const note = text => node("p","note",text);
const panel = (...items) => box("panel pad stack",...items);
const flex = (...items) => box("flex",...items);
const button = (text, action, style="") => {
  const el=node("button",style,text);
  el.type="button";
  el.onclick=action;
  return el;
};
function field(label, value, update, type="number", hint="") {
  const el=node("input");
  el.type=type;
  if (type==="number") el.step="any";
  el.value=value ?? "";
  el.placeholder=hint;
  el.oninput=()=>{update(el.value || null); changed();};
  return node("label","",label,el);
}
function check(label, value, update) {
  const el=node("input");
  el.type="checkbox";
  el.checked=value;
  el.onchange=()=>{update(el.checked);changed();};
  return node("label","check",el,label);
}
function select(label, options, value, update) {
  const el=node("select");
  options.forEach(([key,text])=>el.add(new Option(text,key)));
  el.value=value;
  el.onchange=()=>update(el.value);
  return node("label","",label,el);
}
function table(headings, rows) {
  const tr=node("tr");
  headings.forEach(heading=>tr.append(node("th","",heading)));
  const body=node("tbody");
  for (const values of rows) {
    const row=node("tr",values.style||"");
    values.forEach((value,i)=>{
      const cell=node("td",headings[i]==="Active days"?"count":"",value);
      cell.dataset.label=headings[i];
      row.append(cell);
    });
    body.append(row);
  }
  return box("scroll",node("table","",node("thead","",tr),body));
}
const label = text=>text.replaceAll("_"," ");
const fmt = (n,money=false,plus=false) => n==null?"—":Number(n).toLocaleString("en-US",{
  style:money?"currency":"decimal",currency:draft.currency,
  maximumFractionDigits:2,minimumFractionDigits:money?2:0,signDisplay:plus?"exceptZero":"auto"});
const delta = (n,money=false) => node("span",n>0?"plus":n<0?"minus":"",fmt(n,money,true));
const date = value=>new Date(value+"T12:00:00Z");
const short = value=>date(value).toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"});
const member = m=>m.retailer_id+" / "+m.sku_id;
const same = (a,b)=>a.retailer_id===b.retailer_id&&a.sku_id===b.sku_id;
const memberOptions = ()=>draft.members.map((m,i)=>[i,member(m)]);
const calendarOptions = ()=>draft.calendars.map((c,i)=>[i,c.name]);
const policy = ()=>terms?.policy;
const current = ()=>draft.calendars[state.index];
const daysFor = i=>report.simulation.results[i].days;
const findings = {
  no_policy:"Comparison only. No selection policy is active.",
  budget_unknown:"Enter a budget to enable selection. A blank budget is unknown.",
  incomplete_candidates:"A candidate is missing a forecast or financial terms. Check all candidates before selecting.",
  no_feasible_calendar:"No candidate meets the current limits.",
  selected:"Highest feasible contribution",
  volume_only:"Volume only. Import economics to compare manufacturer contribution."
};
function message(text, error=false) {
  $("message").hidden=!text;
  $("message").textContent=text;
  $("message").className=error?"error":"";
}
function changed() {
  state.dirty=true;
  $("export").disabled=true;
  message("Inputs changed. Run the comparison to refresh forecasts and enable export.");
  if (["comparison","daily"].includes(state.view)) render();
}
function navigate(view,index=state.index) {
  Object.assign(state,{view,index,member:"all",page:0});
  render();
}
function toolbar() {
  const p=policy();
  $("capLabel").hidden=$("limitLabel").hidden=!p;
  $("capTitle").textContent="Budget ("+draft.currency+")";
  $("budget").value=p?.budget??"";
  $("limit").value=p?.max_active_member_days??"";
  $("scope").textContent=[draft.category[0].toUpperCase()+draft.category.slice(1),
    short(draft.start)+" – "+short(draft.end)+", "+draft.end.slice(0,4),draft.members.length+" retailer / SKU pairs",
    "As of "+draft.as_of].join("  ·  ");
}
$("budget").oninput=()=>{policy().budget=$("budget").value||null;changed();};
$("limit").oninput=()=>{policy().max_active_member_days=$("limit").value===""?null:Number($("limit").value);changed();};
$("nav").onclick=e=>{if(e.target.dataset.view&&report) navigate(e.target.dataset.view);};
function render() {
  document.querySelectorAll("nav button").forEach(el=>{
    if(el.dataset.view===state.view) el.setAttribute("aria-current","page");
    else el.removeAttribute("aria-current");
  });
  content.replaceChildren();
  if (state.dirty && ["comparison","daily","data","readiness"].includes(state.view)) {
    content.append(panel(title("Recalculate this plan"),note("The last results are hidden until the new inputs pass validation."),
      flex(button("Run comparison",()=>run(),"primary"),button("Discard edits",discard))));
    return;
  }
  ({comparison,calendars,terms:economics,daily,data:checks,mapping,readiness})[state.view]();
}
function hero(best) {
  const idx=draft.calendars.findIndex(c=>c.name===best[0]);
  const r=report.economics.results[idx], volume=report.simulation.results[idx];
  const item=(name,value)=>box("",node("small","",name),node("b","",value));
  const metric=policy().objective==="maximize_volume"?"volume":"contribution";
  const left=box("",box("eyebrow",(best.length>1?"Tied for best ":"Highest feasible ")+metric),
    title(best.join(" · ")),box("kpis",item("Extra contribution",fmt(r.vs_no_offers,true,true)),
      item("Forecast spend",fmt(r.forecast_spend,true)),item("Extra "+draft.volume_unit+(draft.volume_unit==="piece"?"s":""),fmt(volume.vs_no_offers,false,true))));
  const strip=box("strip");
  const active=new Set(daysFor(idx).filter(d=>d.campaign_id).map(d=>d.day));
  const dates=[...new Set(daysFor(idx).map(d=>d.day))];
  const start=Math.max(0,Math.min(dates.length-15,dates.findIndex(d=>active.has(d))-4));
  for(const d of dates.slice(start,start+15)){
    const slot=node("span",active.has(d)?"active":"",node("b","","SMTWTFS"[date(d).getUTCDay()]),String(+d.slice(8)));
    slot.title=d+(active.has(d)?" · Active":"");
    strip.append(slot);
  }
  const offers=draft.calendars[idx].offers;
  const depth=daysFor(idx).find(d=>d.campaign_id)?.depth;
  const discount=depth==null?"":fmt(Number(depth)*100)+"% off · ";
  const summary=offers.length===1?member(offers[0])+" · "+discount+short(offers[0].day)+" – "+short(offers[0].end):
    offers.length?offers.length+" offers across "+active.size+" dates":"No active promotions";
  const right=box("timeline",flex(node("strong","",summary),node("small","","vs. no offers")),strip,
    node("small","",best.length>1?"Metrics show the first tied calendar.":dates.length>15?"15-day excerpt · See Daily forecasts for all dates.":"Highlighted dates show active offers."));
  return box("hero",left,right);
}
function comparison(){
  const sim=report.simulation, finance=report.economics;
  const best=finance?.best_calendars||[];
  const status=finance?.selection||"volume_only";
  if(best.length) content.append(hero(best));
  else content.append(panel(title("No calendar selected"),note(findings[status])));
  const p=policy(), all=!p||state.all;
  const toggle=(text,value)=>button(text,()=>{state.all=value;render();},all===value?"on":"");
  const controls=p?box("switch",toggle("Candidates ("+p.candidates.length+")",false),toggle("All ("+draft.calendars.length+")",true)):null;
  const rows=[];
  const max=Math.max(1,...(finance?.results||[]).map(r=>Math.abs(Number(r.vs_no_offers))));
  const statuses={over_budget:"Over budget",over_day_limit:"Day limit",feasible:"Eligible",comparison_only:"Comparison",
    budget_unknown:"No budget",incomplete:"Incomplete"};
  const reasons=new Set();
  sim.results.forEach((r,i)=>{
    const f=finance?.results[i], win=best.includes(r.name);
    if(!all&&!p.candidates.includes(r.name))return;
    const link=button(r.name,()=>navigate("daily",i),"link");
    const flags=[...Object.keys(r.issues),...(f?.issues||[]),...r.warnings];
    for(const flag of flags)reasons.add(flag);
    link.title=flags.map(label).join(" · ")||"View daily forecasts";
    const extra=delta(f?.vs_no_offers,true);
    extra.classList.add("money");
    const bar=node("meter");bar.max=max;bar.value=Math.abs(Number(f?.vs_no_offers||0));
    bar.setAttribute("aria-label","Absolute change in contribution");
    const gain=node("span",Number(f?.vs_no_offers)<0?"minus":"",bar,extra);
    const missing=f?f.status==="incomplete"||f.forecast_spend==null:r.forecast==null;
    const text=win?"Selected":missing?"Incomplete":f?statuses[f.status]:"Forecast";
    const cls=win?"winner":missing||f?.status?.startsWith("over")?"warn":f?.status==="feasible"?"good":"";
    const row=[link,r.active_days,delta(r.vs_no_offers),
      ...(finance?[fmt(f.forecast_spend,true),f.totals?gain:"—"]:[fmt(r.direct_change),fmt(r.forecast)]),
      node("span","tag "+cls,text)];
    if(win)row.style="selected";
    rows.push(row);
  });
  const heading=flex(title("Calendar comparison"));
  if(controls) heading.append(controls);
  const columns=["Calendar","Active days","Extra volume",...(finance?["Spend","Extra contribution"]:["Direct lift","Forecast"]),"Status"];
  content.append(box("panel comparison",heading,table(columns,rows),
    box("foot","Select a calendar to see daily forecasts and eligibility. Changes are relative to no offers. Each active day counts once per retailer and SKU.")));
  const evidence=sim.response.training_events+" earlier campaigns · "+sim.training_rows.toLocaleString()+" training rows · "+draft.volume_unit+" / "+draft.currency;
  const notices=[];
  if($("source").textContent==="Synthetic data")notices.push("Illustrative forecasts and terms only.");
  if(reasons.has("zero_spillover_assumption"))notices.push("Some calendars assume zero effects on other sales.");
  if(reasons.has("unseen_start_or_duration"))notices.push("Some start dates or durations lack historical support.");
  if(!sim.approved_reference)notices.push("List price unapproved.");
  if(input.unchecked_coverage)notices.push("Reporting coverage unchecked.");
  if(Object.values(report.validation).some(v=>v&&Object.keys(v.warnings).length))notices.push("Source warnings present.");
  content.append(flex(box("",node("strong","",evidence),note(notices.join(" "))),button("Review data checks",()=>navigate("data"),"link")));
}
function calendarPicker(view){
  return select("Calendar",calendarOptions(),state.index,val=>navigate(view,Number(val)));
}
function rename(c,name){
  if(terms)for(const t of terms.offers)if(t.calendar===c.name)t.calendar=name;
  const p=policy()||state.savedPolicy;
  if(p)p.candidates=p.candidates.map(n=>n===c.name?name:n);
  if(draft.reference===c.name)draft.reference=name;
  c.name=name;
}
function cloneCalendar(){
  const original=current(),copy=structuredClone(original);
  let i=1;
  do {copy.name=original.name+" copy "+i++;}while(draft.calendars.some(c=>c.name===copy.name));
  if(terms)terms.offers.push(...terms.offers.filter(t=>t.calendar===original.name).map(t=>({...t,calendar:copy.name})));
  draft.calendars.push(copy);
  changed();navigate("calendars",draft.calendars.length-1);
}
function removeCalendar(){
  const c=current();
  if(!confirm("Remove "+c.name+" and its terms?"))return;
  if(terms)terms.offers=terms.offers.filter(t=>t.calendar!==c.name);
  const p=policy()||state.savedPolicy;
  if(p)p.candidates=p.candidates.filter(n=>n!==c.name);
  draft.calendars.splice(state.index,1);
  changed();navigate("calendars",0);
}
function offerTerm(c,o){
  if(!terms)return null;
  let t=terms.offers.find(t=>t.calendar===c.name&&same(t,o)&&t.campaign_id===o.campaign_id);
  if(!t){
    t={calendar:c.name,retailer_id:o.retailer_id,sku_id:o.sku_id,campaign_id:o.campaign_id,funding_per_unit:null,fixed_fee:null};
    terms.offers.push(t);
  }
  return t;
}
function pairField(o,term){
  return select("Retailer / SKU",memberOptions(),draft.members.findIndex(m=>same(m,o)),v=>{
    const target=draft.members[Number(v)];
    if(o.campaign_id&&current().offers.some(other=>other!==o&&same(other,target)&&other.campaign_id===o.campaign_id)){
      message("This member already uses the campaign ID. Add a new offer instead.",true);
      render();return;
    }
    const {retailer_id,sku_id}=target;
    Object.assign(o,{retailer_id,sku_id});
    if(term)Object.assign(term,{retailer_id,sku_id});
    changed();
  });
}
function prop(obj,key,name,type="number"){
  return field(name,obj[key],v=>obj[key]=v,type);
}
function calendars(){
  const c=current();
  const actions=box("control",calendarPicker("calendars"),button("Duplicate",cloneCalendar));
  if(c.name!==draft.reference)actions.append(button("Remove calendar",removeCalendar,"danger"));
  const name=field("Calendar name",c.name,()=>{},"text");
  const edit=name.querySelector("input");
  edit.oninput=()=>{changed();edit.setCustomValidity("");};
  edit.onchange=()=>{
    const value=edit.value.trim();
    if(!value||draft.calendars.some(other=>other!==c&&other.name===value)){
      edit.value=c.name;message("Choose a nonempty, unique calendar name. The original name was kept.",true);return;
    }
    rename(c,value);render();
  };
  const ref=select("Reference calendar",calendarOptions(),draft.calendars.findIndex(d=>d.name===draft.reference),
    v=>{draft.reference=draft.calendars[+v].name;changed();render();});
  const top=panel(actions,box("grid2",name,ref));
  if(policy())top.append(check("Include in selection",policy().candidates.includes(c.name),yes=>{
    if(yes)policy().candidates.push(c.name);
    else policy().candidates=policy().candidates.filter(n=>n!==c.name);
  }));
  top.append(check("Assume zero for remaining effects on other products, retailers and later days",c.assume_zero_remaining,
    yes=>c.assume_zero_remaining=yes),note("Names are editable labels. After changing a date or price, review the label, funding and dated adjustments. Leave seven days after the final offer."));
  content.append(top);
  const add=()=>{
    let id=1;
    while(c.offers.some(o=>o.campaign_id==="New"+id))id++;
    const {retailer_id,sku_id}=draft.members[0];
    c.offers.push({retailer_id,sku_id,country:draft.country,category:draft.category,currency:draft.currency,
      company_price_promo:true,bonus_pack_flag:false,company_promo_price:null,list_price:null,decision_date:draft.as_of,
      day:draft.start,end:draft.start,campaign_id:"New"+id});
    changed();render();
  };
  content.append(flex(title("Offer windows"),button("+ Add offer",add)));
  if(!c.offers.length)content.append(note("No offers. All dates use ordinary volume."));
  c.offers.forEach((o,i)=>{
    const t=offerTerm(c,o);
    const remove=()=>{
      if(t)terms.offers.splice(terms.offers.indexOf(t),1);
      c.offers.splice(i,1);changed();render();
    };
    const card=panel(flex(node("h3","","Campaign "+o.campaign_id+(o.bonus_pack_flag?" · Bonus mechanics unsupported":"")),
      button("Remove offer",remove,"link danger")),
      box("grid4",pairField(o,t),prop(o,"decision_date","Decision date","date"),prop(o,"day","First day","date"),prop(o,"end","Last day","date")));
    const prices=box("grid4",prop(o,"list_price","List / "+draft.price_unit),prop(o,"company_promo_price","Offer / "+draft.price_unit));
    if(t)prices.append(prop(t,"funding_per_unit","Funding / "+draft.volume_unit),prop(t,"fixed_fee","Fixed fee"));
    card.append(prices);content.append(card);
  });
  const adjustments=panel(flex(title("Other effects"),button("+ Add change",()=>{
    const {retailer_id,sku_id}=draft.members[0];
    c.adjustments.push({retailer_id,sku_id,day:c.offers[0]?.day||draft.start,change:null});changed();render();
  })),note("Supply signed volume changes for affected member dates. Active offer response is calculated separately."));
  c.adjustments.forEach((a,i)=>adjustments.append(box("grid4",pairField(a),prop(a,"day","Date","date"),prop(a,"change","Volume change"),
    button("Remove change",()=>{c.adjustments.splice(i,1);changed();render();},"link danger"))));
  content.append(adjustments);
}
function economics(){
  if(!terms){
    content.append(panel(title("Volume only"),note("Import an economics case with your planning files to value the calendars.")));
    return;
  }
  const toggle=check("Select among named candidates",!!policy(),enabled=>{
    if(enabled)terms.policy=state.savedPolicy||{objective:"maximize_contribution",budget:null,max_active_member_days:null,candidates:[]};
    else{state.savedPolicy=terms.policy;terms.policy=null;}
    toolbar();render();
  });
  const policyCard=panel(title("Selection policy"),toggle,note("The budget covers funding and fees across the full horizon. Blank means unknown. An empty active day limit leaves days unrestricted."));
  if(policy()){
    policyCard.append(select("Country objective",[["maximize_contribution","Maximize contribution"],
      ["maximize_volume","Maximize volume"]],policy().objective,v=>{policy().objective=v;changed();}));
    const choices=box("grid2");
    draft.calendars.forEach(c=>choices.append(check(c.name,policy().candidates.includes(c.name),yes=>{
      if(yes)policy().candidates.push(c.name);
      else policy().candidates=policy().candidates.filter(n=>n!==c.name);
    })));
    policyCard.append(node("h3","sub","Eligible alternatives to compare"),choices);
  }
  content.append(policyCard);
  const rates=panel(title("Manufacturer terms · "+draft.currency+" per "+draft.volume_unit),
    note("Receipts exclude promotion funding and fees. Enter variable costs on the same physical basis. Blank rates stay unknown."));
  for(const m of draft.members){
    let u=terms.units.find(t=>same(t,m));
    if(!u){u={retailer_id:m.retailer_id,sku_id:m.sku_id};terms.units.push(u);}
    rates.append(box("grid3 sub",node("h3","",member(m)),prop(u,"receipt_before_funding","Receipt before funding"),prop(u,"variable_cost","Variable cost")));
  }
  content.append(rates);
  const fees=panel(title("Funding and fees"),note("Funding applies to every promoted unit. The fixed fee applies once per offer window."));
  for(const c of draft.calendars)for(const o of c.offers){
    const t=offerTerm(c,o);
    fees.append(box("grid3 sub",box("",node("h3","",c.name),note(member(o)+" · "+o.campaign_id)),prop(t,"funding_per_unit","Funding / "+draft.volume_unit),prop(t,"fixed_fee","Fixed fee")));
  }
  content.append(fees);
}
function daily(){
  const i=state.index,r=report.simulation.results[i],f=report.economics?.results[i];
  const filters=box("control",calendarPicker("daily"),select("Retailer / SKU",[["all","All members"],...memberOptions()],state.member,
    v=>{state.member=v;state.page=0;render();}),button("Edit calendar",()=>navigate("calendars")));
  const summary=panel(filters);
  const stats=box("grid4");
  for(const [key,value] of [["Direct lift",fmt(r.direct_change,false,true)],["Other effects",fmt(r.adjustment,false,true)],
    ["Portfolio forecast",fmt(r.forecast)],["vs. reference volume",fmt(r.vs_reference,false,true)]]){
    stats.append(box("",node("small","",key),node("b","stat",value)));
  }
  summary.append(stats);
  if(f)summary.append(note("Status · "+label(f.status)+"   |   Contribution "+fmt(f.totals?.contribution,true)+
    "   |   vs. reference "+fmt(f.vs_reference,true,true)+"   |   Funding "+fmt(f.totals?.funding,true)+"   |   Fees "+fmt(f.totals?.fixed_fees,true)));
  const flags=[...new Set([...Object.keys(r.issues),...(f?.issues||[]),...r.warnings])];
  if(input.unchecked_coverage)flags.push("reporting_coverage_unchecked");
  if(flags.length)summary.append(box("alert",flags.map(label).join(" · ")));
  const filtered=r.days.filter(d=>state.member==="all"||same(d,draft.members[+state.member]));
  const start=state.page*50;
  const rows=filtered.slice(start,start+50).map(d=>[d.day,member(d),d.campaign_id||"—",d.depth==null?"—":fmt(Number(d.depth)*100)+"%",
    fmt(d.baseline),delta(d.direct_change),delta(d.adjustment),label(d.adjustment_source),fmt(d.forecast),d.issues.map(label).join(", ")||"—"]);
  const prev=button("Previous",()=>{state.page--;render();}),next=button("Next",()=>{state.page++;render();});
  prev.disabled=!state.page;next.disabled=start+50>=filtered.length;
  content.append(summary,box("panel",flex(title("Daily volume · "+draft.volume_unit),flex(prev,box("note",(start+1)+"–"+(start+rows.length)+" of "+filtered.length),next)),
    table(["Date","Retailer / SKU","Offer","Depth","Baseline","Direct","Other","Source","Forecast","Issues"],rows),
    box("foot","The filter applies to daily rows. Summary figures cover the entire calendar. A dash indicates an unavailable or inapplicable value.")));
}
function checks(){
  const s=report.simulation,r=s.response;
  const rows=Object.entries(report.validation).filter(([,v])=>v).map(([key,v])=>[
    key==="sales"?"Sellout":"Plans",fmt(v.rows),fmt(v.accepted),Object.entries(v.warnings).map(([k,n])=>label(k)+" × "+n).join(" · ")||"None"]);
  content.append(box("panel",flex(title("Input validation")),table(["Source","Rows","Accepted","Warnings"],rows),
    box("foot","All input rows are validated. Only records dated through "+draft.as_of+" are used to fit the model.")));
  const pct=v=>v==null?"—":fmt(Number(v)*100)+"%";
  content.append(panel(title("Forecast support"),note("History through "+s.history_through+" · "+fmt(s.training_rows)+" training rows · "+r.training_events+
    " earlier campaigns · "+r.training_series+" series · observed depth "+pct(r.minimum_depth)+" to "+pct(r.maximum_depth)),
    note("The model varies baseline sales by weekday and learns a pooled response to planned discount. Timing effects, substitution and post-event losses need separate evidence."),
    check("Use verified comparable list and company offer prices",input.approve_list,v=>input.approve_list=v),
    check("Allow history without reporting-store counts",input.unchecked_coverage,v=>input.unchecked_coverage=v),
    note("Billed stores are selling stores. The reported regular price and realized shopper discount do not determine a planned company offer.")));
  content.append(box("panel",flex(title("Calendar diagnostics")),table(["Calendar","Warnings","Issues"],
    s.results.map((x,i)=>[button(x.name,()=>navigate("daily",i),"link"),x.warnings.map(label).join(" · ")||"None",
      [...new Set([...Object.keys(x.issues),...(report.economics?.results[i].issues||[])])].map(label).join(" · ")||"None"]))));
}
function discard(){
  draft=structuredClone(report.simulation.case);
  terms=structuredClone(report.economics?.case??null);
  input.approve_list=!!report.simulation.approved_reference;
  input.unchecked_coverage=report.simulation.settings.min_reporting_stores==null;
  Object.assign(state,{savedPolicy:null,dirty:false});
  message("");toolbar();$("export").disabled=false;
  navigate("comparison",0);
}
function snapshot(){
  return {...input,simulation:JSON.stringify(draft),economics:terms?JSON.stringify(terms):null};
}
function busy(on){
  document.body.classList.toggle("busy",on);
  for(const target of [document.querySelector("main"),document.querySelector("header"),$("files")]) target.inert=on;
}
async function post(path,data){
  const res=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  if(!res.ok)throw Error((await res.json()).error);
  return res;
}
async function run(newInput=null,synthetic=false){
  busy(true);
  try{
    const next=newInput||snapshot();
    if(!newInput&&policy()&&(!$("limit").validity.valid||!$("budget").validity.valid)){
      throw Error("Use a nonnegative budget and whole active days, or leave the limits blank.");
    }
    const result=await (await post("/run",next)).json();
    report=result;input=next;
    if(newInput){
      state.all=false;
      $("source").textContent=synthetic?"Synthetic data":"Imported data";
      $("upload").close();$("files").reset();
    }
    $("version").textContent="Promo Optimizer "+report.version+" · Local Python engine";
    $("run").disabled=false;
    discard();
    message("Comparison updated. Export includes planning inputs and results. Raw history is excluded.");
    if(newInput)message("");
  }catch(error){
    if($("upload").open){$("fileError").hidden=false;$("fileError").textContent=error.message;}
    else message(error.message,true);
  }finally{busy(false);}
}
async function loadDemo(){
  try{await run(await (await fetch("/demo")).json(),true);}
  catch(err){message(err.message,true);}
}
$("run").onclick=()=>run();
$("export").onclick=async()=>{
  if(state.dirty)return;
  busy(true);
  try{
    const res=await post("/export",input);
    const url=URL.createObjectURL(await res.blob());
    const a=node("a");a.href=url;a.download="promotion-run-"+draft.as_of+".zip";a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }catch(error){message(error.message,true);}finally{busy(false);}
};
$("import").onclick=()=>{$("fileError").hidden=true;$("upload").showModal();};
$("close").onclick=()=>$("upload").close();
$("restoreDemo").onclick=()=>{if(confirm("Replace current data and edits with the synthetic example?"))loadDemo();};
$("files").onsubmit=async event=>{
  event.preventDefault();
  const form=$("files"),data={};
  $("fileError").hidden=true;
  try{
    const total=Array.from(form.elements).reduce((n,el)=>n+(el.files?.[0]?.size||0),0);
    if(total>16*1024*1024)throw Error("Choose a smaller extract. The request limit is 16 MiB.");
    for(const el of form.elements){
      if(el.type==="file")data[el.name]=el.files[0]?await el.files[0].text():null;
      if(el.type==="checkbox")data[el.name]=el.checked;
    }
    await run(data,false);
  }catch(error){$("fileError").hidden=false;$("fileError").textContent=error.message;}
};
loadDemo();

function saveText(name,text){
  const link=node("a");
  link.href=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
  link.download=name;link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
function mapping(){
  let dataset="sellout",source="",recipe;
  const file=node("input"),load=node("input"),body=box("stack"),result=box("stack");
  file.type=load.type="file";file.accept=".csv";load.accept=".json";
  const kind=select("Source",[["sellout","Sellout"],["plan","Archived decisions"]],dataset,v=>{
    dataset=v;file.value=load.value=source="";body.replaceChildren();result.replaceChildren();
  });
  async function inspect(saved){
    body.replaceChildren();result.replaceChildren();
    if(!source){result.append(note("Select a source first."));return}
    try{
      const info=await(await post("/mapping",{source,recipe:{dataset}})).json();
      if(saved&&saved.dataset!==dataset)throw Error("Choose a draft for this source type.");
      const defaults={country:"",category:"",currency:"",quantity_unit:"",volume_unit:"",price_unit:"",company_price_basis:"unknown"};
      recipe={dataset,columns:saved?.columns??info.columns,settings:{...defaults,...saved?.settings}};
      const scope=box("grid3"),fields=box("grid3");
      for(const [key,value] of Object.entries(recipe.settings)){
        const el=node("input");el.value=value;
        el.oninput=()=>{recipe.settings[key]=el.value.trim();result.replaceChildren()};
        scope.append(node("label","",label(key),el));
      }
      for(const [key,required] of Object.entries(info.fields)){
        if(!info.headers.includes(recipe.columns[key]))delete recipe.columns[key];
        fields.append(select(label(key)+(required?" *":""),[["","Unmapped"],...info.headers.map(h=>[h,h])],recipe.columns[key]??"",v=>{
          if(v)recipe.columns[key]=v;else delete recipe.columns[key];
          result.replaceChildren();
        }));
      }
      body.append(title("Scope and units"),note("Use diapers or tissues, a three-letter currency, and piece, pack, kg or g. Price basis can be consumer, manufacturer or unknown."),scope,
        title("Match source headers"),note("Check all suggested matches. Required fields have a star. Leave a calculated promo flag and billed stores outside company offer and reporting fields."),fields,
        flex(button("Save draft",()=>saveText(dataset+"-draft.json",JSON.stringify(recipe,null,2))),button("Prepare files",async()=>{
          result.replaceChildren();
          try{
            const response=await(await post("/mapping",{source,recipe,prepare:true})).json();
            result.append(note(response.report.accepted+" rows accepted. Only mapped fields and scope constants are included."),
              flex(button("Download YAML",()=>saveText(dataset+".yaml",response.mapping)),
                button("Prepared CSV",()=>saveText(dataset==="sellout"?"sales.csv":"plans.csv",response.prepared))));
            if(response.starter)result.append(button("Starter calendar",()=>saveText("simulation.json",JSON.stringify(response.starter,null,2))));
          }catch(err){result.append(box("alert",err.message))}
        },"primary")));
    }catch(err){result.append(box("alert",err.message))}
  }
  file.onchange=async()=>{source=await file.files[0]?.text();load.value="";await inspect()};
  load.onchange=async()=>{
    try{await inspect(JSON.parse(await load.files[0].text()))}
    catch(err){result.replaceChildren(box("alert","Choose a saved JSON draft."))}
  };
  const sample=button("Try sample CSV",async()=>{
    const demo=await(await fetch("/demo")).json();
    source=dataset==="sellout"?demo.sales.replace(",stores",",reporting_stores"):demo.plans;
    file.value=load.value="";
    await inspect({dataset,settings:{country:"DEMO",category:"diapers",currency:"INR",quantity_unit:"pack",
      volume_unit:"piece",price_unit:"pack",company_price_basis:"consumer"}});
  });
  content.append(panel(title("Map columns"),note("Work locally with a CSV or just its header. Use the prepared CSV together with the matching YAML under Import data."),
    box("grid3",kind,node("label","","Source CSV",file),node("label","","Load saved draft",load)),flex(sample),body,result));
}
function readiness(){
  const date=node("input"),search=node("input"),review=node("input"),result=box("stack");
  date.type="date";date.value=report.readiness.as_of;
  search.type="search";search.placeholder="Retailer or SKU";review.type="checkbox";
  let snapshot=report.readiness;
  function paint(){
    const r=snapshot;
    const rows=r.series.filter(s=>(!review.checked||s.issues.length||s.response!=="local + pooled")&&
      (s.retailer+" "+s.sku).toLowerCase().includes(search.value.toLowerCase()));
    result.replaceChildren(note("As of "+r.as_of+" · "+r.training_events+" usable campaigns · Pooled depth range "+
      (r.min_depth==null?"unavailable":fmt(r.min_depth*100)+"% to "+fmt(r.max_depth*100)+"%")),
      table(["Retailer / SKU","Baseline days","Weekday counts · Mon to Sun","Local campaigns","Response evidence","Issues"],
        rows.map(s=>[s.retailer+" / "+s.sku,s.available_days+" / "+s.total_days,s.weekday_counts.join(" · "),
          s.campaigns,s.response,s.issues.map(label).join(", ")||"—"])));
  }
  search.oninput=review.onchange=paint;
  const preview=button("Preview cutoff",async()=>{
    try{snapshot=await(await post("/readiness",{inputs:input,as_of:date.value})).json();paint()}
    catch(err){result.replaceChildren(box("alert",err.message))}
  });
  content.append(panel(title("Forecast readiness"),note("These counts describe the history available to the pooled forecast. Previewing another cutoff leaves the current plan unchanged."),
    box("control",node("label","","Cutoff",date),preview,node("label","","Find a pair",search),node("label","check",review,"Needs review")),result));
  paint();
}
