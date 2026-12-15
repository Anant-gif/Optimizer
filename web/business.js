"use strict";
const $=id=>document.getElementById(id);
const payload=JSON.parse($("prepared").textContent);
let categories=payload.countries?Object.values(payload.countries)[0]:payload.categories;
let workspace=categories?Object.values(categories)[0]:payload;
const byVolume=()=>data.objective==="maximize_volume";
const objective=()=>!data.selection?"Comparison only":byVolume()?"Maximize volume":"Maximize contribution";
const scenario=()=>data.selection&&(budget!==(data.budget==null?null:Number(data.budget))||limit!==data.day_limit);
const budgetState=()=>!data.selection?"":budget==null?"Budget unconfirmed":scenario()?"What-if limits":"Supplied limits";
const el=(tag,cls,...children)=>{const x=document.createElement(tag);x.className=cls;x.append(...children);return x};
const div=(cls,...children)=>el("div",cls,...children);
const p=t=>el("p","",t), b=t=>el("b","",t), small=t=>el("small","",t);
const unique=items=>[...new Set(items)];
const date=s=>new Date(s+"T12:00:00Z");
const fmtDate=(s,weekday=false)=>date(s).toLocaleDateString("en-GB",{timeZone:"UTC",weekday:weekday?"short":undefined,day:"numeric",month:"short"});
const span=o=>fmtDate(o.start,true)+(o.start===o.end?"":" – "+fmtDate(o.end,true));
const units=()=>data.unit==="piece"?"pieces":data.unit;
let shared=false,expanded=false;
const views=()=>shared?workspace.shared:workspace.views;
let data,selected,page,onlyEligible,displayed,best,budget,limit;
const format=(v,money=false,signed=false)=>v==null?"—":Number(v).toLocaleString("en-US",{
  style:money?"currency":"decimal",currency:data.currency,maximumFractionDigits:2,minimumFractionDigits:money?2:0,
  signDisplay:signed?"exceptZero":"auto"});
const cash=(v,signed=false)=>format(v,true,signed);
const uplift=r=>r.uplift_pct==null?"—":format(r.uplift_pct,false,true)+"%";
const planScope=r=>unique(r.offers.map(span)).length===1?
  unique(r.offers.map(o=>o.retailer)).join(", ")+" · "+span(r.offers[0]):subtitle(r);
const color=v=>Number(v)<0?"minus":Number(v)>0?"plus":"";
const titleOf=r=>!r.offers.length?"No promotion":shared?r.offers.length+" offer"+(r.offers.length===1?"":"s")+" · "+unique(r.offers.map(o=>o.discount)).map(x=>format(x)+"%").join(" / "):workspace.synthetic?format(r.offers[0].discount)+"% off · "+r.offers[0].duration+" days":r.name;
const subtitle=r=>shared&&r.offers.length?r.offers.map(o=>o.retailer+"/"+o.sku+" "+format(o.discount)+"%").join(" · "):!r.offers.length?"Sell at regular terms":r.offers.length>1?r.offers.length+" offers · "+r.days+" retailer–SKU days":
  r.offers[0].retailer+" / "+r.offers[0].sku+" · "+span(r.offers[0]);
function choices(id,items,label,initial,pretty=x=>x){
  const target=$(id);
  target.replaceChildren(new Option(label,""));
  items.forEach(v=>target.add(new Option(pretty(v),v)));
  target.value=initial||"";
}
function reset(){
  expanded=false;
  showBudgets(false);
  $("impact").value="0";data=views()[0];
  $("modes").hidden=!workspace.shared;
  $("single").setAttribute("aria-pressed",String(!shared));
  $("shared").setAttribute("aria-pressed",String(shared));
  $("compareTitle").textContent=shared?"Compare calendars":"Compare offers";
  for(const id of ["retailer","product","start","duration"])$(id).parentElement.hidden=shared;
  $("budget").closest(".filters").classList.toggle("joint",shared);
  $("impact").options[1].textContent=shared?"Lose 60 pieces per offer":"Assume lost sales";
  const windows=data.options.flatMap(r=>r.offers);
  const defaults=shared?{}:(workspace.defaults||{});
  choices("retailer",unique(windows.map(o=>o.retailer)).sort(),"All retailers",defaults.retailer);
  choices("product",unique(windows.map(o=>o.sku)).sort(),"All products",defaults.sku,sku=>{
    const sizes=unique(data.members.filter(m=>m.sku===sku).map(m=>m.pack));
    return sizes.length===1&&sizes[0]!=null&&data.price_unit==="pack"?sku+" · "+sizes[0]+" "+units():sku;
  });
  choices("start",unique(windows.map(o=>o.start)).sort(),"Any date",defaults.start,v=>fmtDate(v,true));
  choices("duration",unique(windows.map(o=>o.duration)).sort((a,b)=>a-b),"Any duration",defaults.duration,v=>v+(v===1?" day":" days"));
  $("budget").value=data.budget??"";$("limit").value=data.day_limit??"";
  $("budgetTitle").textContent=(shared?"Shared budget":categories?data.category[0].toUpperCase()+data.category.slice(1)+" budget":"Budget")+" ("+data.currency+")";
  $("policy").hidden=!data.selection;
  $("objective").textContent=objective();
  $("budgetLabel").hidden=$("limitLabel").hidden=$("switch").hidden=!data.selection;
  $("source").textContent=workspace.synthetic||payload.illustrative?"Synthetic example":"Prepared plans";
  $("impactBox").hidden=!workspace.synthetic;
  $("scope").textContent=data.category[0].toUpperCase()+data.category.slice(1)+"  ·  "+(workspace.synthetic?"":data.country+"  ·  ")+fmtDate(data.start)+" – "+fmtDate(data.end)+", "+data.end.slice(0,4)+"  ·  "+data.currency;
  if(shared)$("scope").textContent="Diapers · 13–27 April 2026 · Offers on 17–19 April · INR";
  $("date").textContent="Planned as of "+data.as_of+(data.method==="catboost"?" · CatBoost pilot":"");
  onlyEligible=false;refresh();
}
function inScope(r){
  if(shared)return true;
  return !r.offers.length||r.offers.some(o=>(!$("retailer").value||o.retailer===$("retailer").value)&&
    (!$("product").value||o.sku===$("product").value)&&(!$("start").value||o.start===$("start").value)&&
    (!$("duration").value||String(o.duration)===$("duration").value));
}
function status(r){
  if(!r.candidate)return "Compare only";
  if(limit!=null&&r.days>limit)return "Day limit";
  if(r.rank==null||r.minimum_budget==null)return "Unknown";
  if(budget==null)return "Budget pending";
  return Number(r.minimum_budget)>budget?"Over budget":"Eligible";
}
function rank(r){
  if(best.includes(r))return best.length>1?"Tied best":scenario()?"What-if best":"Best fit";
  return status(r);
}
function badge(r){
  const t=rank(r);
  return el("span","pill "+(best.includes(r)?"win":t==="Eligible"?"ok":t==="Compare only"?"":"warn"),t);
}
function kpi(name,value,caption){return div("stat",small(name),b(value),div("",caption))}
function headline(reason){
  const hero=$("summary");hero.classList.toggle("empty",!best.length);
  if(!best.length){
    hero.replaceChildren(div("",div("label","Comparison"),el("h2","",reason[0]),p(reason[1])));
    return;
  }
  const win=best[0];
  const metric=byVolume()?"volume":"contribution";
  const label=best.length>1?best.length+" options tied · first shown":"Highest "+metric+" within limits";
  const volume=kpi("Extra volume",format(win.lift,false,true),units()+" · "+uplift(win));
  const profit=kpi("Extra contribution",cash(win.contribution,true),win.contribution==null?"Terms pending":"vs. no promotion");
  hero.replaceChildren(div("",div("label",(scenario()?"What-if · ":"")+label),
    el("h2","",titleOf(win)),small(subtitle(win))),
    ...(byVolume()?[volume,profit]:[profit,volume]),
    kpi("Promotion spend",cash(win.spend),"of "+cash(budget)));
}
function volumeHeadline(r){
  const hero=$("summary");
  hero.classList.remove("empty");
  hero.replaceChildren(div("",div("label","Selected plan · "+units()),
    el("h2","",titleOf(r)),small(planScope(r))),
    kpi("No promotion",format(data.baseline),units()),
    kpi("With plan",format(r.volume),units()),
    kpi("Extra volume",format(r.lift,false,true),uplift(r)+" vs. no promotion"));
}
function refresh(){
  data=views()[Number($("impact").value)];
  const invalid=!$("limit").validity.valid||!$("budget").validity.valid;
  limit=$("limit").value===""?null:Number($("limit").value);
  budget=$("budget").value===""?null:Number($("budget").value);
  page=0;best=[];
  $("budgetState").textContent=invalid?"Check limits":budgetState()+" · "+data.category+" only";
  $("feasible").disabled=budget==null;
  if(budget==null)onlyEligible=false;
  $("live").textContent=invalid?"Enter a nonnegative budget with up to two decimals and a whole number of promotion days.":"";
  const matched=invalid?[]:data.options.filter(inScope);
  const eligible=matched.filter(r=>status(r)==="Eligible");
  const incomplete=matched.some(r=>status(r)==="Unknown");
  let reason;
  if(invalid)reason=["Check planning limits","Re-enter the limits to compare plans."];
  else if(!matched.length)reason=["No matching offers","Try a different product, date or duration."];
  else if(!data.selection)reason=["Compare the available plans",data.financial?"No selection objective is active.":"Volume forecasts only. No commercial terms were supplied."];
  else if(budget==null)reason=["Budget unconfirmed","Compare plans now or enter a what-if budget for "+data.category+"."];
  else if(incomplete)reason=["No recommendation yet","A candidate needs a complete forecast or commercial terms. Select it under All to see why."];
  else if(!eligible.length)reason=["No eligible plan","Check the budget, active days and available offers."];
  else best=eligible.filter(r=>r.rank===eligible[0].rank);
  if(matched.length&&matched.every(r=>!r.offers.length))$("live").textContent="Only the no-promotion alternative matches those filters.";
  displayed=onlyEligible?eligible:[...eligible,...matched.filter(r=>status(r)!=="Eligible")];
  selected=best[0]||displayed[0]||null;
  $("export").disabled=$("print").disabled=!displayed.length;
  $("all").setAttribute("aria-pressed",String(!onlyEligible));
  $("feasible").setAttribute("aria-pressed",String(onlyEligible));
  headline(reason);
  allocation(best[0]);
  $("count").textContent=data.selection?eligible.length+" within limits · "+matched.length+" options":"Showing "+displayed.length+" alternatives";
  $("comparisonNote").textContent="Changes are relative to no promotion. Select an offer for details."+
   (!shared&&data.options.some(r=>r.offers.length>1)?" Filters find plans containing the selected offer. Totals include the whole plan.":"");
  budgetComparison(matched);
  paint();
  const notes=[];
  if(shared)notes.push(Number($("impact").value)?"Each promoted product loses 30 pieces at its retailer on each of the next two days. All other secondary effects are zero.":"Each retailer and pack can take 10%, 15%, 20% or no discount. No sales shifts across products, retailers or later dates are assumed.");
  else if(workspace.synthetic)notes.push(Number($("impact").value)?
    "Lost sales scenario. The other product at the same retailer loses 40 pieces per offer day. The promoted product loses 30 pieces on each of the next two days. Other effects are zero.":
    "The example assumes no impact on other products, retailers or later sales. Switch Other sales to test possible losses.");
  if(data.selection&&byVolume())notes.push("Volume is the objective. A qualifying plan can reduce contribution.");
  if(data.selection)notes.push((limit==null?"":"Each retailer and product on offer uses one day of the cap per active date. ")+"Spending includes funding on all promoted units and one fee per offer.");
  if(workspace.synthetic)notes.push("Synthetic forecasts and terms only. Changing funding or demand may change the preferred offer.");
  notes.push("Volume uplift covers the full period and all included retailers and products, compared with no promotion."+
    (data.financial?"":" No financial ranking is applied."));
  if(payload.countries&&payload.illustrative)notes.push("Both demo countries use identical sales and terms. Category budgets are separate.");
  else if(payload.illustrative)notes.push("Synthetic example. Each category uses its own sales and offer history. No additional sales shifts are assumed.");
  if(data.method==="catboost")notes.push("Experimental CatBoost estimates. Forecast differences do not establish causal uplift.");
  if(data.unchecked)notes.push("Store reporting coverage is unverified.");
  $("assumptions").replaceChildren(...notes.map(p));
}
function allocation(win){
  const panel=$("allocation");
  panel.hidden=!shared||!win;
  panel.replaceChildren();
  if(panel.hidden)return;
  const slots=div("mix");
  for(const m of data.members){
    const o=win.offers.find(w=>w.retailer===m.retailer&&w.sku===m.sku);
    slots.append(div("slot"+(o?" active":""),small(m.retailer+" / "+m.sku+" · "+m.pack+" pieces"),
      b(o?format(o.discount)+"% off":"No promotion"),small(o?cash(o.spend)+" spend":"No spend")));
  }
  const trial=el("button","",budget===9000?"Compare ₹8,000 budget":"Compare ₹9,000 budget");
  trial.onclick=()=>{$("budget").value=budget===9000?8000:9000;refresh()};
  panel.append(div("flex",el("h2","","Recommended weekend calendar"),trial),slots);
}
function paint(){
  const columns=[shared?"Calendar":"Offer","Extra "+units(),...(data.financial?["Spend","Extra contribution"]:["Volume uplift","Total volume"]),"Status"];
  const table=el("table","",el("thead","",el("tr","",...columns.map(t=>el("th","",t)))));
  const body=el("tbody","");
  for(const r of displayed.slice(page*6,page*6+6)){
    const link=el("button","",titleOf(r));
    link.setAttribute("aria-label","Inspect "+titleOf(r)+" "+subtitle(r));
    link.setAttribute("aria-pressed",String(selected===r));
    const tr=el("tr",selected===r?"focus":"");
    const cells=[div("",link,small(data.financial?subtitle(r):planScope(r))),format(r.lift,false,true),
      data.financial?cash(r.spend):uplift(r),
      data.financial?cash(r.contribution,true):format(r.volume),badge(r)];
    cells.forEach((value,i)=>{
      const td=el("td",i===3&&data.financial?color(r.contribution):"",value);
      td.dataset.label=i===3&&data.financial?"Contribution":columns[i];tr.append(td);
    });
    tr.onclick=()=>{
      selected=r;
      Array.from(body.rows).forEach(row=>{
        row.classList.toggle("focus",row===tr);
        row.querySelector("button").setAttribute("aria-pressed",String(row===tr));
      });
      detail();
      if(innerWidth<=1100)$(expanded?"review":"detail").scrollIntoView({block:"start"});
    };
    body.append(tr);
  }
  table.append(body);
  $("rows").replaceChildren(displayed.length?table:div("inside","No options in this view."));
  $("pages").hidden=displayed.length<=6;$("pages").replaceChildren();
  if(displayed.length>6){
    const prev=el("button","","Previous"),next=el("button","","Next");
    prev.disabled=page===0;next.disabled=(page+1)*6>=displayed.length;
    const turn=n=>{page+=n;selected=displayed[page*6];paint()};
    prev.onclick=()=>turn(-1);next.onclick=()=>turn(1);
    $("pages").append(prev,small("Page "+(page+1)+" of "+Math.ceil(displayed.length/6)),next);
  }
  detail();
}
function line(name,value,total=false,negative=false){
  return div("line"+(total?" total":""),el("span","",name),el("b",negative?"minus":"",value));
}
function responseCurve(){
  const panel=$("curve");
  panel.hidden=true;
  panel.replaceChildren();
  if(!selected||!data.curves)return;
  const group=data.curves.find(items=>items.some(p=>p.name===selected.name));
  if(!group)return;
  const visible=new Set(displayed.map(r=>r.name));
  const points=group.filter(p=>visible.has(p.name));
  if(points.length<2)return;
  const index=points.findIndex(p=>p.name===selected.name);
  const point=points[index],previous=points[index-1];
  const change=previous?Number(point.catboost)-Number(previous.catboost):null;
  const heading=div("",el("h2","","Discount response"),p("Extra "+units()+" vs. no promotion · Same products, retailers and dates"));
  const legend=div("legend",small("CatBoost"),small("Linear"));
  panel.append(div("flex",heading,legend));
  const plot=div("plot"),values=points.flatMap(p=>[Number(p.catboost),Number(p.linear)]);
  const low=Math.min(0,...values),high=Math.max(0,...values);
  const y=v=>92-80*(Number(v)-low)/(high-low||1);
  const first=Number(points[0].depth),range=Number(points[points.length-1].depth)-first;
  if(range<=0)return;
  const x=p=>100*(Number(p.depth)-first)/range;
  const svg=(tag,attrs)=>{
    const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
    return node;
  };
  const chart=svg("svg",{viewBox:"0 0 100 100",preserveAspectRatio:"none","aria-hidden":"true"});
  const levels=high===low?[0]:[low,(low+high)/2,high];
  for(const level of levels){
    const tick=small(level.toLocaleString("en-US",{notation:"compact",maximumFractionDigits:1}));
    tick.className="tick";tick.style.top=y(level)+"%";
    plot.append(tick);
    chart.append(svg("line",{x1:0,x2:100,y1:y(level),y2:y(level),stroke:"#dbe6e2","vector-effect":"non-scaling-stroke"}));
  }
  for(const key of ["linear","catboost"]){
    chart.append(svg("polyline",{points:points.map(p=>x(p)+","+y(p[key])).join(" "),
      fill:"none",stroke:key==="linear"?"#8d6233":"#00755c","stroke-width":key==="linear"?2:3,
      "stroke-dasharray":key==="linear"?"6 4":"none","vector-effect":"non-scaling-stroke"}));
  }
  plot.append(chart);
  for(const item of points){
    const label=format(item.depth)+"%";
    const button=el("button","",label);
    button.setAttribute("aria-pressed",String(item===point));
    const title=label+" off · CatBoost "+format(item.catboost)+" · Linear "+format(item.linear)+" "+units();
    button.title=title;button.setAttribute("aria-label",title);
    const mark=div("mark",button);
    mark.style.left=x(item)+"%";
    mark.style.setProperty("--level",y(item.catboost)+"%");
    if(item===point)mark.classList.add("current");
    button.onclick=()=>{
      const row=displayed.findIndex(r=>r.name===item.name);
      if(row<0)return;
      selected=displayed[row];page=Math.floor(row/6);paint();
      panel.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    };
    plot.append(mark);
  }
  const gap=Math.min(...points.slice(1).map((p,i)=>x(p)-x(points[i])));
  const info=div("responseText",small("At "+format(point.depth)+"% off"),
    b(format(point.catboost,false,true)+" "+units()),small("Linear estimate "+format(point.linear,false,true)),
    p(previous?format(change,false,true)+" "+units()+" from increasing the discount from "+
      format(previous.depth)+"% to "+format(point.depth)+"%.":"Lowest comparable discount in this plan."));
  const scroll=div("plotScroll",plot);
  if(gap<25)plot.style.minWidth=Math.min(20000,5200/gap)+"px";
  panel.append(div("responseBody",scroll,info),
    small("Select a discount to inspect its plan. Lines connect supplied options. Estimates use "+data.training_events+" earlier campaigns."));
  panel.hidden=false;
  scroll.scrollLeft=plot.offsetWidth*x(point)/100-scroll.clientWidth/2;
}
function detail(){
  responseCurve();
  review();
  const panel=$("detail"),r=selected;
  panel.replaceChildren();
  if(!r){panel.append(el("h2","","Offer details"),p("Choose a comparison to review sales and costs."));return}
  if(!data.financial)volumeHeadline(r);
  panel.append(div("flex",el("h2","","Offer details"),badge(r)));
  if(!r.offers.length)panel.append(div("offer",el("h3","","No promotion"),p("No additional funding or promotional fees.")));
  if(!workspace.synthetic&&r.offers.length)panel.append(p(r.name));
  for(const o of r.offers){
    const price=div("price");
    if(o.listing!=null)price.append(el("del","",cash(o.listing)));
    price.append(o.price==null?"Price unavailable":cash(o.price));
    const discount=o.discount==null?"":format(o.discount)+"% off";
    const offer=div("offer",el("h3","",o.retailer+" / "+o.sku+" · "+span(o)),
      div("flex",price,el("span","plus",discount)),p("Price per "+data.price_unit));
    if(o.funding!=null&&o.fee!=null)offer.append(p(cash(o.funding)+" funding per "+data.unit+" · "+cash(o.fee)+" fee"));
    panel.append(offer);
  }
  if(r.offers.length){
    const start=date(data.start),last=date(data.end);
    const days=div("days");
    const first=r.offers.map(o=>o.start).sort()[0];
    start.setTime(Math.max(+start,Math.min(+last-14*86400000,+date(first)-4*86400000)));
    for(let i=0;i<15&&start<=last;i++,start.setUTCDate(start.getUTCDate()+1)){
      const key=start.toISOString().slice(0,10),active=r.offers.some(o=>o.start<=key&&key<=o.end);
      const slot=el("span",active?"on":"",small("SMTWTFS"[start.getUTCDay()]),String(start.getUTCDate()));
      slot.title=key+(active?" · Active":"");days.append(slot);
    }
    panel.append(days);
  }
  panel.append(div("lines",el("h3","","Volume · "+units()),line("Direct lift",format(r.direct,false,true)),
    line("Other sales",format(r.other,false,true)),line("Extra volume",format(r.lift,false,true)),line("Volume uplift",uplift(r)),line("Portfolio forecast",format(r.volume))));
  if(r.bridge){
    const t=r.bridge;
    panel.append(div("lines",el("h3","","Contribution vs. no promotion"),
      line("Extra receipts",cash(t.receipts,true)),line("Variable cost change",cash(t.costs,true)),
      line("Unit funding",cash(t.funding,true)),line("Offer fees",cash(t.fees,true)),
      line("Extra contribution",cash(r.contribution,true),true,Number(r.contribution)<0)));
  }
  if(r.funding_ceiling!=null)panel.append(div("tip",b("Break-even funding"),p(Number(r.funding_ceiling)<0?
    "Even zero funding would leave a loss.":"Up to "+cash(r.funding_ceiling)+" per "+data.unit+" if sales and fees hold. Budget limits still apply.")));
  if(status(r)==="Over budget")panel.append(div("hint","Minimum budget for this plan is "+cash(r.minimum_budget)+"."));
  if(r.limits.length)panel.append(div("hint",r.limits.join(" ")));
  if(!workspace.synthetic&&(r.assumed_zero||r.adjustments)){
    panel.append(div("hint",[r.assumed_zero?"Unspecified effects on other sales are assumed to be zero.":"",
      r.adjustments?"This plan includes assumed changes to other sales.":""].join(" ").trim()));
  }
  if(Number(r.contribution)<0)panel.append(div("hint","This option earns less contribution than running no promotion."));
}
function planName(r){
  if(!workspace.synthetic)return r.name;
  return r.offers.length?titleOf(r)+" · "+subtitle(r):"No promotion";
}
function termsCell(o){
  if(!o)return small("No offer");
  const pricing=[o.discount==null?null:format(o.discount)+"% off",o.bonus?"Bonus pack":null,
    o.price==null?null:cash(o.price)+" / "+data.price_unit].filter(Boolean);
  const box=div("terms",b(pricing.join(" · ")||"Offer price unavailable"),
    small(span(o)+(o.listing==null?"":" · List "+cash(o.listing))));
  if(data.financial)box.append(small(cash(o.funding)+" / "+data.unit+" funding · "+cash(o.fee)+" fee"));
  return box;
}
function review(){
  const panel=$("review"),r=selected;
  panel.hidden=!r;
  panel.replaceChildren();
  if(!r)return;
  const ref=data.options.find(o=>o.name===data.reference),diff=r.review;
  const toggle=el("button","",expanded?"Hide changes":"Review changes");
  toggle.setAttribute("aria-expanded",String(expanded));
  toggle.onclick=()=>{expanded=!expanded;review();$("review").querySelector("button").focus({preventScroll:true})};
  const heading=div("",el("h2","","Compared with the reference plan"),p(planName(ref)));
  panel.append(div("flex",heading,toggle));
  const metric=(name,value,cls="")=>div("",small(name),el("b",cls,value));
  const metrics=div("metrics",div("which",badge(r),p(planName(r))));
  metrics.append(metric("Change in "+units(),format(diff.volume,false,true)));
  if(data.financial)metrics.append(metric("Change in spend",cash(diff.spend,true)),
    metric("Change in contribution",cash(diff.contribution,true),color(diff.contribution)));
  else metrics.append(metric("Change in active days",format(diff.days,false,true)));
  panel.append(metrics);
  if(!expanded)return;
  const rows=div("changes");
  for(const item of diff.actions){
    const o=item.proposed||item.prior;
    rows.append(div("change",div("identity",el("span","pill "+item.action,item.action),
      b(o.retailer+" / "+o.sku),small(workspace.synthetic?"":o.campaign)),
      div("",small("Reference"),termsCell(item.prior)),div("",small("Selected"),termsCell(item.proposed))));
  }
  panel.append(rows);
  if(!diff.actions.length)panel.append(p("Neither plan contains an offer."));
  if(diff.volume==null||(data.financial&&diff.contribution==null))
    panel.append(div("hint","A dash means this comparison lacks a complete forecast or the required terms."));
  if(!workspace.synthetic){
    const limitations=unique([...ref.limits,...r.limits]);
    if(ref.assumed_zero||r.assumed_zero)limitations.push("Unspecified effects on other sales are assumed to be zero where declared.");
    if(ref.adjustments||r.adjustments)limitations.push("At least one calendar includes supplied sales adjustments.");
    if(limitations.length)panel.append(div("hint",limitations.join(" ")));
  }
  if(ref.name===r.name)panel.append(p("The selected plan is the reference. Select another row to compare it."));
  const save=el("button","accent","Download action list");
  save.onclick=()=>exportActions(ref,r);
  save.disabled=!diff.actions.length;
  panel.append(div("flex end",small("Reference status · "+rank(ref)+"  /  Differences use unrounded totals."),save));
}
function exportActions(ref,r){
  const columns=["Start","End","List price","Offer price","Discount %","Bonus pack","Funding per unit","Fee","Spend"];
  const offer=o=>o?[o.start,o.end,o.listing,o.price,decimal(o.discount),o.bonus,o.funding,o.fee,decimal(o.spend)]:columns.map(()=>"");
  const rows=[["Reference plan","Reference status","Selected plan","Selected status","Action","Retailer","SKU","Campaign",
    ...columns.map(k=>"Reference "+k),...columns.map(k=>"Selected "+k),"Currency","Price unit","Volume unit",
    "Budget","Active day cap","Reference assumptions","Selected assumptions","Reference limitations",
    "Selected limitations","As of","Country","Category","Source","Response model","Objective","Limit status"]];
  for(const {action,prior,proposed} of r.review.actions){
    const o=proposed||prior;
    rows.push([ref.name,rank(ref),r.name,rank(r),action,o.retailer,o.sku,o.campaign,...offer(prior),...offer(proposed),
      data.currency,data.price_unit,data.unit,budget,limit,assumptionsFor(ref),assumptionsFor(r),
      ref.limits.join(" "),r.limits.join(" "),data.as_of,data.country,data.category,$("source").textContent,data.method,objective(),budgetState()]);
  }
  download(rows,"promotion-actions");
}
const decimal=v=>v==null?"":Number(v).toFixed(2);
const assumptionsFor=r=>workspace.synthetic?$("impact").selectedOptions[0].textContent:
  [r.adjustments?"Supplied changes":"",r.assumed_zero?"Other effects set to zero":""].filter(Boolean).join(" / ");
function exportCsv(){
  const fields=["Mode","Spend per offer","Plan","Status","Inspected","Retailer","Product","Start","End","List price","Offer price",
    "Discount %","Price unit","Funding per volume unit","Offer fee","Maximum break-even funding per unit",
    "Extra volume","Total volume","Spend","Extra contribution","Currency","Volume unit",
    "Reference plan","Change in volume","Change in spend","Change in contribution","Minimum budget","Budget","Active day cap","Other sales assumptions","Limitations","As of","Source",
    "Country","Category","Period start","Period end","No promotion volume","Volume uplift %","Response model","Linear extra volume","Objective","Limit status"];
  const rows=[fields];

  const linear=new Map((data.curves||[]).flat().map(point=>[point.name,point.linear]));
  for(const r of displayed){
    const join=(k,fmt=v=>v??"")=>r.offers.every(o=>o[k]==null)?"":r.offers.map(o=>fmt(o[k])).join(" | ");
    rows.push([shared?"Shared budget":workspace.synthetic?"Single offer":"Prepared plans",join("spend",decimal),r.name,rank(r),r===selected?"Yes":"",join("retailer"),join("sku"),join("start"),join("end"),join("listing"),join("price"),
      join("discount",decimal),data.price_unit,join("funding"),join("fee"),Number(r.funding_ceiling)<0?"Loss at zero":r.funding_ceiling,
      decimal(r.lift),decimal(r.volume),decimal(r.spend),decimal(r.contribution),data.currency,data.unit,data.reference,decimal(r.review.volume),decimal(r.review.spend),decimal(r.review.contribution),
      r.minimum_budget,budget,limit,
      assumptionsFor(r),
      r.limits.join(" "),data.as_of,$("source").textContent,
      data.country,data.category,data.start,data.end,decimal(data.baseline),decimal(r.uplift_pct),data.method,decimal(linear.get(r.name)),objective(),budgetState()]);
  }
  download(rows,"promotion-options");
}
function download(rows,prefix){
  const clean=v=>{
    const s=String(v??"");
    const safe=/^\s*[=+@-]/.test(s)&&!/^[-+]?[0-9]+(\.[0-9]+)?$/.test(s)?"'"+s:s;
    return '"'+safe.replace(/"/g,'""')+'"';
  };
  const blob=new Blob(["\ufeff"+rows.map(row=>row.map(clean).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"});
  const a=el("a",""),url=URL.createObjectURL(blob);
  a.href=url;a.download=prefix+"-"+(payload.countries?data.country.replace(/[^a-zA-Z0-9_-]/g,"_")+"-":"")+data.category+"-"+data.as_of+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
for(const key of ["retailer","product","start","duration","impact","budget","limit"])$(key).oninput=refresh;
$("single").onclick=()=>{shared=false;reset()};
$("shared").onclick=()=>{shared=true;reset()};
$("reset").onclick=reset;
$("all").onclick=()=>{onlyEligible=false;refresh()};
$("feasible").onclick=()=>{onlyEligible=true;refresh()};
$("print").onclick=()=>window.print();
$("export").onclick=exportCsv;
if(payload.countries){
  $("countryLabel").hidden=false;
  const selector=$("country");
  for(const name of Object.keys(payload.countries))selector.add(new Option(name,name));
  selector.onchange=()=>{
    categories=payload.countries[selector.value];
    workspace=categories[data.category]||Object.values(categories)[0];
    categoryButtons();
    reset();
  };
}
function categoryButtons(){
  const bar=$("categories");
  bar.replaceChildren();
  bar.hidden=!categories||Object.keys(categories).length<2;
  if(bar.hidden)return;
  for(const [name,category] of Object.entries(categories)){
    const button=el("button","",name[0].toUpperCase()+name.slice(1));
    button.setAttribute("aria-pressed",String(workspace===category));
    button.onclick=()=>{
      if(workspace===category)return;
      workspace=category;
      for(const item of bar.children)item.setAttribute("aria-pressed",String(item===button));
      shared=false;
      reset();
    };
    bar.append(button);
  }
}

function showBudgets(open){
  $("budgetPanel").hidden=!open;
  $("compareBudgets").setAttribute("aria-expanded",String(open));
  $("compareBudgets").textContent=open?"Hide budgets":"Compare budgets";
  if(open)budgetComparison(data.options.filter(inScope));
}
function revealCurrentStep(){
  const panel=$("steps"),row=panel.querySelector(".focus");
  const first=row?.previousElementSibling||row;
  panel.scrollTop=first?first.offsetTop-panel.querySelector("thead").offsetHeight:0;
}
function tryBudget(row){
  $("budget").value=row.minimum_budget;
  refresh();
  $("budget").focus({preventScroll:true});
  const target=innerWidth<=650?$("summary"):$("budget").closest(".filters");
  target.scrollIntoView({block:"nearest"});
}
function budgetComparison(matched){
  const steps=data.selection?budgetSteps(matched,limit):[];
  const box=$("budgets"),text=$("budgetText"),trial=$("trial");
  box.hidden=!steps.length;
  trial.replaceChildren();
  text.replaceChildren();
  $("steps").replaceChildren();
  $("exportBudgets").onclick=null;
  if(box.hidden)return;
  const win=best[0],next=steps.find(r=>Number(r.minimum_budget)>budget);
  if(budget==null){
    text.append(b("Explore possible budgets"),p("Select a spending limit below to try a scenario. No budget is confirmed."));
  }else if(next){
    const button=el("button","accent","Try "+cash(next.minimum_budget)+" budget");
    button.onclick=()=>tryBudget(next);
    trial.append(button);
    if(!win){
      text.append(b("First feasible plan at "+cash(next.minimum_budget)),p(planName(next)));
    }else{
      const change=key=>next[key]==null||win[key]==null?null:Number(next[key])-Number(win[key]);
      const delta=change("contribution");
      text.append(b("Next improvement needs "+cash(Number(next.minimum_budget)-budget)+" more budget"),
        p(planName(next)),div("gains",small(cash(change("spend"),true)+" spend"),
          small(format(change("volume"),false,true)+" "+units()),
          el("small",color(delta),delta==null?"Contribution pending":cash(delta,true)+" contribution"),
          small("vs. current best")));
    }
  }else{
    text.append(b("No higher budget needed"),p("The highest "+(byVolume()?"volume":"contribution")+
      " among these plans is available at "+cash(win.minimum_budget)+"."));
  }
  if($("budgetPanel").hidden)return;
  const table=el("table",""),body=el("tbody","");
  table.setAttribute("aria-label","Minimum budgets for the available plans");
  const columns=["Plan","Spend","Extra "+units(),"Extra contribution","Minimum budget"];
  table.append(el("thead","",el("tr","",...columns.map(label=>el("th","",label)))),body);
  for(const row of steps){
    const button=el("button","",cash(row.minimum_budget));
    button.setAttribute("aria-label","Try budget "+cash(row.minimum_budget)+" for "+planName(row));
    button.onclick=()=>tryBudget(row);
    const name=div("",b(titleOf(row)),small(subtitle(row)));
    if(row===win)name.prepend(el("span","pill ok","Current best"));
    const tr=el("tr",row===win?"focus":"");
    const cells=[name,cash(row.spend),format(row.lift,false,true),cash(row.contribution,true),button];
    cells.forEach((v,i)=>{
      const td=el("td",i===3?color(row.contribution):"",v);
      td.dataset.label=columns[i];tr.append(td);
    });
    body.append(tr);
  }
  $("steps").append(table);
  revealCurrentStep();
  $("exportBudgets").onclick=()=>exportBudgets(steps,win);
}
function exportBudgets(steps,current){
  const rows=[["Country","Category","Currency","Volume unit","Objective","Plan","Minimum budget",
    "Forecast spend","Extra volume","Extra contribution","Active days","Current best","Current budget",
    "Active day cap","Limit status","Period start","Period end","Retailer filter","SKU filter",
    "Start filter","Duration filter","Other sales assumptions","Limitations","Source","As of","Response model"]];
  for(const r of steps){
    rows.push([data.country,data.category,data.currency,data.unit,objective(),r.name,r.minimum_budget,
      decimal(r.spend),decimal(r.lift),decimal(r.contribution),r.days,r===current?"Yes":"",budget,
      limit,budgetState(),data.start,data.end,...["retailer","product","start","duration"].map(k=>$(k).value),
      assumptionsFor(r),r.limits.join(" "),$("source").textContent,data.as_of,data.method]);
  }
  download(rows,"promotion-budgets");
}
$("compareBudgets").onclick=()=>showBudgets($("budgetPanel").hidden);
categoryButtons();
reset();
// Keep the populated preview visible unless the full initial render succeeds.
document.querySelector("main").hidden=false;
$("tools").hidden=false;
$("snapshot").hidden=true;
if(data.curves)responseCurve();
