import {catalog,validMemory} from "./catalog.js";

const empty=()=>({facts:{},episodes:[]});
const key=id=>"plantis:mara:v1:"+id;

export function historyFor(id,storage) {
  let data=empty();
  let persistent=true;
  try {
    storage ??= window.localStorage;
    const raw=JSON.parse(storage.getItem(key(id)) || "null");
    if(raw && validMemory(raw.facts) && Array.isArray(raw.episodes)) {
      data.facts=raw.facts;
      data.episodes=raw.episodes.filter(e=>Number.isSafeInteger(e?.at) && e.at>0 &&
        e.at<=Date.now() && Array.isArray(e.picks) && e.picks.length>0 && e.picks.length<=3 &&
        e.picks.every(i=>Number.isInteger(i) && i>=0 && i<catalog.length)).slice(0,3);
    }
  } catch { persistent=false; }
  function save(next) {
    data=next;
    try {
      if(!data.episodes.length && !Object.keys(data.facts).length)storage.removeItem(key(id));
      else storage.setItem(key(id),JSON.stringify(data));
      persistent=true;
    } catch { persistent=false; }
  }
  return {
    get data(){return data},
    get persistent(){return persistent},
    learn(facts){
      if(!validMemory(facts))throw Error("Invalid preferences");
      save({...data,facts:{...data.facts,...facts}});
    },
    record(picks){
      save({...data,episodes:[{at:Date.now(),picks},...data.episodes].slice(0,3)});
    },
    clear(){save(empty())}
  };
}
