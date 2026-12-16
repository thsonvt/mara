import {historyFor} from "./memory.js";
import {catalog,context,eligible,priorities,remember,shoppers,shortlist} from "./catalog.js";
const $ = selector => document.querySelector(selector);
const money = value => "$"+value.toFixed(2);
const modal=$("dialog"), content=$("#content"), thread=$(".thread"), input=$("#question");
const indices=catalog.map((_,i)=>i);
let filter="all", picks=[], turn=0;
const shoppersMenu=$("#shopper");
const states=new Map();
let profileId, history, cart, saved;
for(const [id,profile] of Object.entries(shoppers))shoppersMenu.add(new Option(profile.name,id));
function switchShopper(id) {
  profileId=id;
  if(!states.has(id))states.set(id,{cart:new Map(),saved:new Set(),history:historyFor(id)});
  ({cart,saved,history}=states.get(id));
  $("#count").textContent=[...cart.values()].reduce((a,b)=>a+b,0);
  reset();
}
function describe(facts) {
  return [facts.size && "Size "+facts.size,facts.max && "Up to $"+facts.max,priorities[facts.priority]].filter(Boolean).join(" · ");
}
function refreshProfile(){
  const profile=shoppers[profileId], {facts,episodes}=history.data;
  $("#greeting").textContent="Hi, "+profile.name.split(" ")[0]+"!";
  $("#bio").textContent=profile.activity;
  $("#preferences").textContent=describe({...profile,...facts});
  $("#memory").textContent="Memory ("+(episodes.length+Object.keys(facts).length)+")";
  $("#recall").hidden=!episodes.length;
  $("#teach").textContent=facts.priority==="light"?"Remember I prefer recycled jackets.":"Remember I prefer lightweight jackets.";
}
function memoryPanel(){
  const profile=shoppers[profileId], {facts,episodes}=history.data;
  show(`<div class="explain memory-view"><h2>${profile.name}’s memory</h2>
    <h3>Sample profile</h3><p>${profile.activity}<br>${describe(profile)}</p>
    <h3>Long-term preferences</h3><p>${describe(facts)||"No extra preferences saved yet."}</p>
    <p>Try “Remember my size is L” or “Remember my budget is $120”. A one-time request won’t change the profile.</p>
    <h3>Past shortlists · Episodic memory</h3>
    ${episodes.map((e,i)=>`<button class="episode" data-episode="${i}"><small>${new Date(e.at).toLocaleString()}</small>${e.picks.map(k=>catalog[k].name).join(" · ")}</button>`).join("")||"<p>Ask for a recommendation to save your first shortlist.</p>"}
    <p>${history.persistent?"This browser remembers preferences and the last three shortlists for each demo shopper. Anyone using this browser can switch profiles.":"Browser storage is unavailable. Changes may not persist."} No full conversations are saved.</p>
    <button class="memory-action" id="forget">Forget ${profile.name.split(" ")[0]}’s demo memory</button>
    <button class="add" id="back">Back to shopping</button></div>`);
  $("#forget").onclick=()=>{ history.clear();reset();memoryPanel(); };
  $("#back").onclick=()=>modal.close();
  content.querySelectorAll("[data-episode]").forEach(btn=>btn.onclick=()=>{
    modal.close();focusChat();ask("What did you recommend last time?",episodes[+btn.dataset.episode]);
  });
}
const photo=i=>`<span role="img" aria-label="${catalog[i].color} jacket" class="jacket j${i}"></span>`;
function details(i) {
  const p=catalog[i], [amount,cents]=p.price.toFixed(2).split(".");
  return `<p>${p.color} · Waterproof</p><h2>${p.name}</h2>
    <div class="rating" aria-label="${p.rating} stars, ${p.reviews} reviews"><span class="stars" aria-hidden="true"><span>★★★★</span>★★★★★</span>${p.rating} <span>(${p.reviews})</span></div>
    <div class="shop-price" aria-label="${money(p.price)}"><sup>$</sup>${amount}<sup>${cents}</sup></div>`;
}
function render() {
  document.querySelectorAll("[data-filter]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.filter===filter));
  const terms=$("#query").value.toLowerCase().trim().split(/\s+/);
  const ids=[...new Set([...picks,...indices])].filter(i=>{
    const p=catalog[i];
    if(filter==="budget" && p.price>=100 || filter==="eco" && !p.eco || filter==="saved" && !saved.has(i))return false;
    const text=[p.name,p.color,p.detail,"waterproof rain jackets"].join(" ").toLowerCase();
    return terms.every(x=>text.includes(x));
  });
  const sort=$("#sort").selectedIndex;
  if(sort)ids.sort((a,b)=>sort===1 ? catalog[b].rating-catalog[a].rating : (sort===2?1:-1)*(catalog[a].price-catalog[b].price));
  // Only local catalog entries and fixed labels enter markup. Questions and replies use textContent.
  $("#products").innerHTML=ids.map(i=>`<article class="shop-card">
    <button class="stage" data-open="${i}" aria-label="View ${catalog[i].name}">${photo(i)}</button>
    ${picks.includes(i)?'<span class="pick">Shortlist</span>':""}
    <button class="heart" data-save="${i}" aria-pressed="${saved.has(i)}" aria-label="Save ${catalog[i].name}">${saved.has(i)?"♥":"♡"}</button>
    <div class="shop-copy">${details(i)}<button class="add" data-open="${i}">Choose size</button></div>
    </article>`).join("") || '<div class="empty-shop">No matches here. <button id="all">Show all jackets</button></div>';
  if($("#all"))$("#all").onclick=browse;
}
function browse() {
  filter="all"; $("#sort").selectedIndex=0; $("#query").value=""; render(); $(".shop").scrollTop=0;
}
function show(html) {
  content.innerHTML=html;
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
function view(i) {
  const p=catalog[i];
  show(`<div class="product-view"><div class="stage">${photo(i)}</div>
    <div>${details(i)}<p>${p.detail}</p><fieldset><legend>Select size</legend>
    ${p.sizes.split(" ").map(size=>`<button aria-pressed="false">${size}</button>`).join("")}</fieldset>
    <button id="add" class="add" disabled>Add to cart</button></div></div>`);
  let size;
  const sizes=content.querySelectorAll("fieldset button");
  for(const btn of sizes)btn.onclick=()=>{
    size=btn.textContent;
    for(const b of sizes)b.setAttribute("aria-pressed",b===btn);
    $("#add").disabled=false;
  };
  $("#add").onclick=()=>change(i+"-"+size,1);
}
function change(key,by) {
  const qty=(cart.get(key)||0)+by;
  if(qty>0)cart.set(key,qty);else cart.delete(key);
  $("#count").textContent=[...cart.values()].reduce((a,b)=>a+b,0);
  basket();
}
function basket() {
  let total=0;
  const rows=[...cart].map(([key,qty])=>{
    const [i,size]=key.split("-"), p=catalog[i];
    total+=Math.round(p.price*100)*qty;
    return `<div class="cart-row">${photo(i)}<div><strong>${p.name}</strong><p>Size ${size} · ${money(p.price)}</p>
      <button data-key="${key}" data-by="-1" aria-label="Decrease quantity">−</button>${qty}
      <button data-key="${key}" data-by="1" aria-label="Increase quantity">+</button>
      <button data-key="${key}" data-by="-${qty}">Remove</button></div></div>`;
  });
  show(`<div class="cart-view"><h2>Shopping cart</h2>${rows.join("")||"Your cart is empty."}
    <h3>Subtotal ${money(total/100)}</h3><p>Demo only. No orders or payments.</p>
    <button class="add" id="continue">Continue shopping</button></div>`);
  $("#continue").onclick=()=>modal.close();
}
function explain(){
  show(`<div class="explain"><h2>How this Plantis demo works</h2>
    <p><b>Personalization.</b> Switch between Alice, Bob and Carol. The advisor uses their size, budget and priorities. Try “Remember I prefer lightweight jackets”, start a new chat and ask for a recommendation again. Memory in the MongoDB reference app lives in MongoDB. This public demo uses browser storage.</p>
    <p><b>1. Check your constraints.</b> The storefront filters six sample jackets by size, price and material. All prices are in USD.</p>
    <p><b>2. Rank the matches.</b> A Cloudflare Worker asks a language model to compare eligible items. The store checks the selected catalog IDs and displays prices from the catalog. Each reply identifies whether it used live AI or local rules.</p>
    <p><b>3. Leave the decision to you.</b> Try a size, compare items or add them to your demo cart. No purchases are possible.</p>
    <p>This simplified demonstration is inspired by <a href="https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/">MongoDB’s MARA architecture</a>. The public version uses a static catalog and one model call. It has no connection to the private multi-agent system.</p>
    <p>Cloudflare AI Gateway routes questions to Gemma 4 on Workers AI. Gateway logs record request metadata with prompt and response storage disabled. Avoid personal information. The app stores your demo preferences and last three shortlists per shopper in this browser. It sends the current question, profile ID, saved preferences and candidate IDs to the function. Use Memory to erase saved preferences and past shortlists. Chat text and the cart stay in this tab. D1 stores daily quota counters.</p>
    <p>Jacket images and products are illustrative. Forest photograph by <a href="https://unsplash.com/photos/pine-forest-in-thick-mist-GvvhfzaiEHg">Alex Kulikov</a>.</p>
    <a href="https://plantis.dev">Visit Plantis ↗</a></div>`);
}
function focusChat() { $(".advisor").classList.add("chat-open"); input.focus(); }
function message(type,text) {
  const el=document.createElement("div");el.className=type;el.textContent=text;$("#messages").append(el);
  thread.scrollTop=thread.scrollHeight;return el;
}
function busy(value) { $("#send").disabled=value; input.disabled=value; }
function cards(answer){
  for(const i of picks){
    const btn=document.createElement("button");btn.className="match";btn.dataset.open=i;
    btn.innerHTML=photo(i)+catalog[i].name+" · "+money(catalog[i].price);answer.append(btn);
  }
}
async function ask(text,episode) {
  if(!text || input.disabled)return;
  const id=++turn;
  const memory=history.data.facts;
  input.value="";$(".chat-intro").hidden=true;
  message("user",text);
  if(/^remember\b/i.test(text)){
    const facts=remember(text);
    if(!Object.keys(facts).length){
      message("assistant","Try “Remember my size is M”, “Remember my budget is $120” or “Remember I prefer recycled jackets”. I won’t save a gift request.");
      return;
    }
    history.learn(facts);refreshProfile();
    message("assistant",`I’ll remember this for ${shoppers[profileId].name}: ${describe(facts)}. ${history.persistent?"Start a new chat to try it.":"Storage is unavailable, so this lasts only in this tab."}`);
    return;
  }
  if(episode || /\b(last time|last shortlist|previous (?:picks|shortlist|recommendations))\b/i.test(text)){
    const past=episode||history.data.episodes[0];
    if(!past){message("assistant","No past shortlist for this shopper yet. Try asking for a hiking jacket.");return;}
    picks=past.picks;
    const answer=message("assistant",`From ${shoppers[profileId].name}’s shortlist on ${new Date(past.at).toLocaleString()}. Recalled from this browser.`);
    cards(answer);browse();thread.scrollTop=answer.offsetTop-14;return;
  }
  const available=picks.length && /\b(these|those|them|which one|of the|cheaper|other one)\b/i.test(text) ? picks : indices;
  const profile=context(text,profileId,memory);
  const ids=eligible(text,available,profile);
  busy(true);
  const answer=message("assistant","Checking the catalog…");
  let result, gatewayId;
  if(ids.length)try {
    const res=await fetch("/api/advise",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:text,available,profileId,memory}),signal:AbortSignal.timeout(12000)});
    if(res.ok) {
      result=await res.json();
      gatewayId=res.headers.get("cf-aig-log-id");
    }
  }catch { /* Catalog-only matching also works without a network response. */ }
  if(id!==turn)return;
  const live=result?.mode==="ai" && Array.isArray(result.picks) && result.picks.length && result.picks.every(i=>ids.includes(i));
  picks=live?result.picks:shortlist(text,ids,profile);
  answer.textContent=live?result.advice:!ids.length?"No jackets match those requirements. Try a different size or price.":catalog[picks[0]].name+" is my first pick. "+catalog[picks[0]].detail;
  const note=document.createElement("p");note.className="context-note";
  note.textContent=profile?`${shoppers[profileId].name} · Size ${profile.size} · ${profile.budget} · ${profile.priority}`:"Gift search · Personal defaults set aside";
  answer.append(note);
  cards(answer);
  if(picks.length && profile){history.record(picks);refreshProfile();}
  const label=document.createElement("p");label.className="source";
  label.textContent=live?"Live AI · Catalog prices":result?.reason==="limit"?"AI limit reached · Catalog rules only":"Catalog rules only · No AI ranking";
  answer.append(label);
  if(gatewayId) {
    const trace=document.createElement("details");
    trace.className="source";
    const summary=document.createElement("summary");
    summary.textContent="Gateway request ID";
    const code=document.createElement("code");
    code.textContent=gatewayId;
    trace.append(summary,code);
    answer.append(trace);
  }
  browse();busy(false);thread.scrollTop=answer.offsetTop-14;
}
function reset(){
  turn++;busy(false);picks=[];refreshProfile();thread.scrollTop=0;input.value="";$("#messages").replaceChildren();$(".chat-intro").hidden=false;browse();
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button"); if(!b)return;
  const {open,save,filter:mode,key,by}=b.dataset;
  if(open!==undefined)view(+open);
  if(save!==undefined){if(saved.has(+save))saved.delete(+save);else saved.add(+save);render();}
  if(mode){filter=mode;render();}
  if(key)change(key,+by);
});
$(".shop-close").onclick=()=>modal.close();
$("#home").onclick=$("#browse").onclick=browse;
$("#query").oninput=$("#sort").onchange=render;
$("#search").onsubmit=e=>{e.preventDefault();render();$(".shop").scrollTop=0;};
$("#cart").onclick=basket;
$("#ask").onclick=focusChat;
$("#close").onclick=()=>$(".advisor").classList.remove("chat-open");
$("#about").onclick=$("#privacy").onclick=explain;
$("#reset").onclick=$("#clear").onclick=reset;
$("#chat").onsubmit=e=>{e.preventDefault();ask(input.value.trim());};
document.querySelectorAll(".suggestion").forEach(b=>b.onclick=()=>ask(b.textContent));
$("#memory").onclick=memoryPanel;
shoppersMenu.onchange=()=>switchShopper(shoppersMenu.value);
switchShopper(shoppersMenu.value);
