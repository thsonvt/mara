"use client";

import { useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Icon } from "@leafygreen-ui/icon";
import { ChatNavbar } from "./ChatNavbar";
import { getJackets, type Jacket } from "../lib/api";

const photos = new Map([
  ["Cotopaxi Cielo Rain Jacket", "cielo"],
  ["Columbia Watertight II Jacket", "watertight"],
  ["REI Co-op Rainier Rain Jacket", "rainier"],
  ["Patagonia Torrentshell 3L Jacket", "torrentshell"],
  ["Marmot PreCip Eco Jacket", "precip"],
  ["The North Face Venture 2 Jacket", "venture"],
  ["Outdoor Research Helium Rain Jacket", "helium"],
  ["Arc'teryx Beta LT Jacket", "beta"],
  ["Salomon Bonatti Waterproof Jacket", "bonatti"],
  ["Arc'teryx Zeta SL Jacket", "zeta"],
]);

type Line = { name: string; size: string; quantity: number };
type Props = Omit<ComponentProps<typeof ChatNavbar>, "onCart" | "count" | "query" | "onSearch" | "onBrowse"> & {
  children: ReactNode;
  recommendedNames: string[];
};

function Photo({ item }: { item: Jacket }) {
  const slug = photos.get(item.name);
  return slug ? <img src={`/gear/${slug}.jpg`} alt={item.name} /> : <span>Photo unavailable</span>;
}

function Rating({ item }: { item: Jacket }) {
  return <div className="rating" aria-label={`${item.rating} out of 5 stars, ${item.reviews_count} reviews`}>
    <span className="stars" aria-hidden><span style={{width: `${item.rating * 20}%`}}>★★★★★</span>★★★★★</span>
    {item.rating} <span>({item.reviews_count.toLocaleString("en-US")})</span>
  </div>;
}

function Price({ value }: { value: number }) {
  const [amount, cents] = value.toFixed(2).split(".");
  return <div className="shop-price" aria-label={`$${value.toFixed(2)}`}><sup>$</sup>{amount}<sup>{cents}</sup></div>;
}

export function Storefront({ children, recommendedNames, ...nav }: Props) {
  const [catalog, setCatalog] = useState<Jacket[]>();
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [sort, setSort] = useState("Featured");
  const [size, setSize] = useState("");
  const [item, setItem] = useState<Jacket>();
  const [cart, setCart] = useState<Line[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const dialog = useRef<HTMLDialogElement>(null);
  const shop = useRef<HTMLElement>(null);
  const key = "trail-store-" + nav.selectedUser.id;

  useEffect(() => {
    getJackets().then(setCatalog).catch(() => setFailed(true));
  }, []);
  useEffect(() => {
    try {
      const state = JSON.parse(localStorage.getItem(key) || "{}");
      setCart(Array.isArray(state.cart) ? state.cart : []);
      setSaved(Array.isArray(state.saved) ? state.saved : []);
    } catch { setCart([]); setSaved([]); }
    browse();
    dialog.current?.close();
  }, [key]);

  function persist(nextCart: Line[], nextSaved: string[]) {
    setCart(nextCart);
    setSaved(nextSaved);
    try { localStorage.setItem(key, JSON.stringify({ cart: nextCart, saved: nextSaved })); }
    catch { /* The cart still works in memory when browser storage is disabled. */ }
  }

  const jackets = catalog ?? [];
  const picks = recommendedNames.filter(name => jackets.some(j => j.name === name));
  function browse() {
    setQuery(""); setFilter("All"); setSort("Featured");
    shop.current?.scrollTo(0, 0);
  }
  function showPicks() {
    browse();
    setFilter("Advisor picks");
  }
  useEffect(() => {
    if (picks.length) showPicks();
    else browse();
  }, [recommendedNames, picks.length]);

  const words = query.trim().toLowerCase().split(/\s+/);
  const order = filter === "Advisor picks" ? picks : [...photos.keys()];
  const visible = jackets.filter(j => {
    if (filter === "Advisor picks") return picks.includes(j.name);
    if (filter === "Under $100" && j.price >= 100) return false;
    if (filter === "Eco-friendly" && !j.attributes.eco_friendly) return false;
    if (filter === "Saved" && !saved.includes(j.name)) return false;
    const text = (j.name + " " + j.description + " waterproof rain jackets").toLowerCase();
    return words.every(word => text.includes(word));
  }).sort((a,b) => {
    if (sort === "Price: low to high") return a.price - b.price;
    if (sort === "Price: high to low") return b.price - a.price;
    if (sort === "Top rated") return b.rating - a.rating;
    return order.indexOf(a.name) - order.indexOf(b.name);
  });
  const lines = cart.flatMap(line => {
    const jacket = jackets.find(j => j.name === line.name);
    return jacket ? [{...line, jacket}] : [];
  });
  const count = lines.reduce((n, line) => n + line.quantity, 0);

  function adjust(name: string, size: string, by: number) {
    const matches = (line: Line) => line.name === name && line.size === size;
    const next = cart.some(matches)
      ? cart.map(line => matches(line) ? {...line, quantity: line.quantity + by} : line)
      : [...cart, { name, size, quantity: by }];
    persist(next.filter(line => line.quantity > 0), saved);
  }

  function open(jacket?: Jacket) {
    setItem(jacket); setSize("");
    dialog.current?.showModal();
  }

  return <div className="store">
    <ChatNavbar {...nav} count={count} onCart={() => open()} query={query}
      onSearch={value => {
        if (filter === "Advisor picks") setFilter("All");
        setQuery(value);
        shop.current?.scrollTo(0,0);
      }} onBrowse={browse} />
    <div className="shop-body">
      <main className="shop" ref={shop}>
        <div className="store-hero">
          <div>Outdoor gear <span> / </span> Outerwear</div>
          <h1>Rain jackets</h1>
          <p>Waterproof layers for days on the trail.</p>
        </div>
        <div className="catalog-bar">
          <div className="shop-filters">
            {picks.length > 0 && <button aria-pressed={filter === "Advisor picks"} onClick={showPicks}>
              Advisor picks ({picks.length})
            </button>}
            {["All", "Under $100", "Eco-friendly", "Saved"].map(label =>
              <button key={label} aria-pressed={filter === label} onClick={() => setFilter(label)}>
                {label === "All" ? `All (${jackets.length})` : label}
              </button>)}
          </div>
          <select aria-label="Sort rain jackets" value={sort} onChange={e => setSort(e.target.value)}>
            {["Featured", "Top rated", "Price: low to high", "Price: high to low"].map(label => <option key={label}>{label}</option>)}
          </select>
        </div>
        {!visible.length && <div className="empty-shop" role="status">
          {failed ? "The catalog is unavailable. Please refresh." : !catalog ? "Loading jackets…" :
            <>{filter === "Saved" && !saved.length ? "Use the heart on a jacket to save it here." : "No jackets match these filters."} <button onClick={browse}>Show all jackets</button></>}
        </div>}
        <div className="shop-grid">
          {visible.map(j => {
            const liked = saved.includes(j.name);
            return <article className="shop-card" key={j.name}>
              <button className="stage" aria-label={`View ${j.name}`} onClick={() => open(j)}><Photo item={j}/></button>
              {picks.includes(j.name) && <span className="pick">Advisor pick</span>}
              <button className="heart" aria-label={`Save ${j.name}`} aria-pressed={liked}
                onClick={() => persist(cart, liked ? saved.filter(name => name !== j.name) : [...saved,j.name])}>
                <svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8" fill={liked ? "currentColor" : "none"} aria-hidden><path d="M12 21 3 12C-2 5 6-1 12 6 18-1 26 5 21 12Z"/></svg>
              </button>
              <div className="shop-copy">
                <p>{j.brand}</p>
                <h2><button onClick={() => open(j)}>{j.name.slice(j.brand.length).trim()}</button></h2>
                <Rating item={j}/>
                <Price value={j.price}/>
                <button className="add" aria-label={`Choose size for ${j.name}`} onClick={() => open(j)}>Choose size</button>
              </div>
            </article>;
          })}
        </div>
        <p className="shop-note">Demo catalog · Prices in USD · Photos may show a different color or season. <a href="/gear/sources.txt">Photo credits</a></p>
      </main>
      {children}
    </div>
    <dialog className="shop-modal" ref={dialog} aria-label={item?.name ?? "Shopping cart"}>
      <button className="shop-close" aria-label="Close" onClick={() => dialog.current?.close()}><Icon glyph="X"/></button>
      {item ? <div className="product-view">
        <div className="stage"><Photo item={item}/></div>
        <div>
          <h2>{item.name}</h2><Rating item={item}/><Price value={item.price}/>
          <p>{item.description}</p>
          <fieldset><legend>Select size</legend>
            {item.size_options.map(s => <button key={s} aria-pressed={size === s} onClick={() => setSize(s)}>{s}</button>)}
          </fieldset>
          <button className="add" disabled={!size} onClick={() => {adjust(item.name,size,1);setItem(undefined);}}>Add to cart</button>
        </div>
      </div> : <div className="cart-view">
        <h2>Shopping cart ({count})</h2>
        {lines.map(({jacket, size, quantity}) => <div className="cart-row" key={jacket.name+size}>
          <Photo item={jacket}/>
          <div><strong>{jacket.name}</strong><p>Size {size} · ${jacket.price.toFixed(2)}</p>
            <button aria-label={`Decrease ${jacket.name} size ${size}`} onClick={() => adjust(jacket.name,size,-1)}>−</button>
            {quantity}
            <button aria-label={`Increase ${jacket.name} size ${size}`} onClick={() => adjust(jacket.name,size,1)}>+</button>
            <button onClick={() => adjust(jacket.name,size,-quantity)}>Remove</button>
          </div>
        </div>)}
        {count ? <h3>Subtotal ${(lines.reduce((sum,l) => sum + Math.round(l.jacket.price*100)*l.quantity,0)/100).toFixed(2)}</h3> : <p>Your cart is empty.</p>}
        <p>Demo cart only. No orders or payments.</p>
        <button className="add" onClick={() => dialog.current?.close()}>Continue shopping</button>
      </div>}
    </dialog>
  </div>;
}
