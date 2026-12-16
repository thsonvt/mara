export const catalog = [
  {name:"Canyon Cielo", color:"Amber", price:135, sizes:"XS S M L XL", rating:4.6, reviews:421, eco:true, detail:"Recycled ripstop shell with a storm hood and sealed seams for all-day rain."},
  {name:"Harbor Watertight", color:"Slate blue", price:79.95, sizes:"S M L XL XXL", rating:4.5, reviews:918, detail:"Lightweight and packable with an adjustable hood. A budget pick for commuting and day hikes."},
  {name:"Rainier Ridge", color:"Sea glass", price:129, sizes:"XS S M L XL XXL", rating:4.7, reviews:756, eco:true, detail:"Recycled shell with underarm vents and a helmet-compatible hood for steep, active hikes."},
  {name:"Summit Traverse", color:"Ember", price:189, sizes:"S M L XL", rating:4.8, reviews:312, detail:"Reinforced shoulders and a three-layer shell for exposed alpine routes with a heavy pack."},
  {name:"Fern Creek", color:"Olive", price:99, sizes:"XS S L XL", rating:4.4, reviews:246, eco:true, detail:"Recycled fabric with a soft lining, deep pockets and a longer cut for rainy walks."},
  {name:"Midnight Drift", color:"Black", price:149, sizes:"S M L XL XXL", rating:4.6, reviews:530, detail:"Reflective trim, a low-profile hood and a breathable back panel for running and cycling."}
];

export const shoppers = {
  alice:{ name:"Alice Chen", activity:"Pacific Northwest backpacking", size:"M", max:200, priority:"storm" },
  bob:{ name:"Bob Martinez", activity:"Weekend hikes in Colorado", size:"L", max:100, priority:"value" },
  carol:{ name:"Carol Kim", activity:"Vermont trail running", size:"S", max:350, priority:"recycled" }
};

export const priorities = {
  storm:"Protection in sustained rain", value:"Lowest price",
  recycled:"Recycled materials and ventilation", light:"Lightweight and packable"
};
const sizes = ["XS","S","M","L","XL","XXL"];
export function validMemory(m) {
  return !!m && typeof m==="object" && !Array.isArray(m) && Object.entries(m).every(([k,v])=>
    (k==="size" && sizes.includes(v)) ||
    (k==="max" && Number.isInteger(v) && v>0 && v<=9999) ||
    (k==="priority" && typeof v==="string" && Object.hasOwn(priorities,v)));
}

const gift = q => /\b(gift|friend|someone else|partner|my (?:wife|husband|child|daughter|son|mom|dad|sister|brother))\b/i.test(q);
export function remember(q) {
  if(!/^remember\b/i.test(q) || gift(q) || /\b(no|not|never|avoid|without|don't)\b/i.test(q))return {};
  const facts={};
  const size=q.match(/\bsize(?: is)?\s+(XXL|XL|XS|S|M|L)\b/i);
  if(size)facts.size=size[1].toUpperCase();
  const budget=q.match(/\b(budget(?: is| of)?|up to|at most|under)\s*\$?(\d{1,4})\b(?!\.\d)/i);
  if(budget)facts.max=Number(budget[2]) - Number(budget[1].toLowerCase()==="under");
  if(/recycled|sustainable|eco-friendly/i.test(q))facts.priority="recycled";
  else if(/affordable|cheapest|low(?:est)? price/i.test(q))facts.priority="value";
  else if(/packable|lightweight/i.test(q))facts.priority="light";
  else if(/storm|heavy rain/i.test(q))facts.priority="storm";
  return validMemory(facts)?facts:{};
}

function requestedSize(question){
  const size=question.match(/(?<!['’])\b(?:size\s*)?(XXL|XL|XS|S|M|L|small|medium|large)\b/i)?.[1].toUpperCase();
  return ({SMALL:"S",MEDIUM:"M",LARGE:"L"})[size] || size;
}

export function context(question,profileId,memory={}) {
  if(!profileId || gift(question))return null;
  const profile={...shoppers[profileId],...memory};
  const cap=priceLimit(question);
  return {
    activity:profile.activity,
    size:requestedSize(question) || profile.size,
    budget:cap ? cap[0] : "up to $"+profile.max,
    priority:priorities[profile.priority]
  };
}

const priceLimit = question => question.match(/\b(under|less than|below|up to|at most|no more than|max(?:imum)?|budget(?: of)?)\s*:?\s*(?:usd\s*)?\$?(\d+(?:\.\d+)?)/i);

export function eligible(question, available = catalog.map((_,i) => i), profile=null) {
  const price = priceLimit(question) || (profile && priceLimit(profile.budget));
  const code = requestedSize(question) || profile?.size;
  return available.filter(i => {
    const p = catalog[i];
    if (!p || (code && !p.sizes.split(" ").includes(code))) return false;
    if (price && (/^(under|less than|below)$/i.test(price[1]) ? p.price >= +price[2] : p.price > +price[2])) return false;
    return !/\b(recycled|eco[- ]?friendly|sustainable)\b/i.test(question) || p.eco;
  });
}

export function shortlist(question, ids, profile=null) {
  const words = question.toLowerCase().match(/[a-z]{4,}/g) || [];
  const score = i => {
    const p=catalog[i];
    const weight=profile?.priority===priorities.storm ? Number(p.detail.includes("storm hood")) :
      profile?.priority===priorities.recycled ? Number(!!p.eco) + Number(p.detail.includes("vents")) :
      profile?.priority===priorities.light ? Number(p.detail.includes("packable")) :
      profile?.priority===priorities.value ? 80/p.price : 0;
    return words.reduce((n,w) => n + Number(p.detail.toLowerCase().includes(w)),weight);
  };
  return [...ids].sort((a,b) => /cheap|lowest|budget/i.test(question)
    ? catalog[a].price - catalog[b].price : score(b) - score(a) || catalog[a].price - catalog[b].price).slice(0,3);
}
