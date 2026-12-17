"use client";

import { useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Icon } from "@leafygreen-ui/icon";
import { ChatNavbar } from "./ChatNavbar";
import { GearIllustration } from "./GearIllustration";
import { getProducts, type Product } from "../lib/api";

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
  hasReply: boolean;
};

function Photo({ item }: { item: Product }) {
  const slug = photos.get(item.name);
  return slug ? <img src={`/gear/${slug}.jpg`} alt={item.name} /> : <GearIllustration category={item.category}/>;
}

function Rating({ item }: { item: Product }) {
  return <div className="rating" aria-label={`${item.rating} out of 5 stars, ${item.reviews_count} reviews`}>
    <span className="stars" aria-hidden><span style={{width: `${item.rating * 20}%`}}>★★★★★</span>★★★★★</span>
    {item.rating} <span>({item.reviews_count.toLocaleString("en-US")})</span>
  </div>;
}

function Price({ value }: { value: number }) {
  const [amount, cents] = value.toFixed(2).split(".");
  return <div className="shop-price" aria-label={`$${value.toFixed(2)}`}><sup>$</sup>{amount}<sup>{cents}</sup></div>;
}

export function Storefront({ children, recommendedNames, hasReply, ...nav }: Props) {
  const [catalog, setCatalog] = useState<Product[]>();
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("Rain jackets");
  const [sort, setSort] = useState("Featured");
  const [size, setSize] = useState("");
  const [item, setItem] = useState<Product>();
  const [cart, setCart] = useState<Line[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const dialog = useRef<HTMLDialogElement>(null);
  const shop = useRef<HTMLElement>(null);
  const key = "trail-store-" + nav.selectedUser.id;

  useEffect(() => {
    getProducts().then(setCatalog).catch(() => setFailed(true));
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

  const products = catalog ?? [];
  const byName = new Map(products.map(product => [product.name, product]));
  const picks = recommendedNames.filter(name => byName.has(name));
  function browse() {
    setQuery(""); setFilter("Rain jackets"); setSort("Featured");
    shop.current?.scrollTo(0, 0);
  }
  function showPicks() {
    browse();
    setFilter("Advisor picks");
  }
  useEffect(() => {
    if (hasReply) showPicks();
    else browse();
  }, [recommendedNames, hasReply]);

  const words = query.trim().toLowerCase().split(/\s+/);
  const advising = filter === "Advisor picks";
  const featured = [...photos.keys()];
  const visible = (advising ? picks.map(name => byName.get(name)!) : products.filter(product => {
    if (filter === "Rain jackets" && product.category !== "rain_jackets") return false;
    if (filter === "Under $100" && product.price >= 100) return false;
    if (filter === "Eco-friendly" && !product.attributes.eco_friendly) return false;
    if (filter === "Saved" && !saved.includes(product.name)) return false;
    const text = [product.name, product.brand, product.description, product.category.replaceAll("_", " "),
      product.attributes.waterproof ? "waterproof" : ""].join(" ").toLowerCase();
    return words.every(word => text.includes(word));
  })).sort((a, b) => {
    if (sort === "Price: low to high") return a.price - b.price;
    if (sort === "Price: high to low") return b.price - a.price;
    if (sort === "Top rated") return b.rating - a.rating;
    if (advising) return 0; // Stable sort preserves the order of the advisor's reply.
    const rank = (name: string) => photos.has(name) ? featured.indexOf(name) : featured.length;
    return rank(a.name) - rank(b.name);
  });
  const category = advising && visible.length && visible.every(p => p.category === visible[0].category)
    ? visible[0].category : filter === "Rain jackets" ? "rain_jackets" : "";
  const heading = category ? category[0].toUpperCase() + category.slice(1).replaceAll("_", " ")
    : advising ? "Advisor picks" : filter === "Saved" ? "Saved gear" : "Outdoor gear";
  const lines = cart.flatMap(line => {
    const product = byName.get(line.name);
    return product ? [{...line, product}] : [];
  });
  const count = lines.reduce((n, line) => n + line.quantity, 0);

  function adjust(name: string, size: string, by: number) {
    const matches = (line: Line) => line.name === name && line.size === size;
    const next = cart.some(matches)
      ? cart.map(line => matches(line) ? {...line, quantity: line.quantity + by} : line)
      : [...cart, { name, size, quantity: by }];
    persist(next.filter(line => line.quantity > 0), saved);
  }

  function open(product?: Product) {
    setItem(product); setSize("");
    dialog.current?.showModal();
  }

  return <div className="store">
    <ChatNavbar {...nav} count={count} onCart={() => open()} query={query}
      onSearch={value => {
        setFilter("All");
        setQuery(value);
        shop.current?.scrollTo(0,0);
      }} onBrowse={browse} />
    <div className="shop-body">
      <main className="shop" ref={shop}>
        <div className="store-hero">
          <div>Trail Store <span> / </span> {advising ? "Advisor picks" : "Outdoor gear"}</div>
          <h1>{heading}</h1>
          <p>{advising ? "Selected from your latest conversation." : category === "rain_jackets" ? "Waterproof layers for days on the trail." : "Explore the trail collection."}</p>
        </div>
        <div className="catalog-bar">
          <div className="shop-filters">
            {hasReply && <button aria-pressed={filter === "Advisor picks"} onClick={showPicks}>
              Advisor picks ({picks.length})
            </button>}
            {["Rain jackets", "All", "Under $100", "Eco-friendly", "Saved"].map(label =>
              <button key={label} aria-pressed={filter === label} onClick={() => setFilter(label)}>
                {label === "All" ? `All gear (${products.length})` : label}
              </button>)}
          </div>
          <select aria-label="Sort products" value={sort} onChange={e => setSort(e.target.value)}>
            {["Featured", "Top rated", "Price: low to high", "Price: high to low"].map(label => <option key={label}>{label}</option>)}
          </select>
        </div>
        {!visible.length && <div className="empty-shop" role="status">
          {failed ? "The catalog is unavailable. Please refresh." : !catalog ? "Loading products…" :
            <>{filter === "Saved" && !saved.length ? "Use the heart on a product to save it here." : advising ? "No catalog products were identified in this reply." : "No products match these filters."} <button onClick={browse}>Browse rain jackets</button></>}
        </div>}
        <div className={advising && visible.length === 1 ? "shop-grid single-pick" : "shop-grid"}>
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
                {advising && visible.length === 1 && <div className="pick-detail">{j.description}</div>}
                <Price value={j.price}/>
                <button className="add" aria-label={`Choose size for ${j.name}`} onClick={() => open(j)}>Choose size</button>
              </div>
            </article>;
          })}
        </div>
        <p className="shop-note">Demo catalog · Prices in USD · Illustrations represent product categories. Photos may show a different color or season. <a href="/gear/sources.txt">Photo credits</a></p>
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
        {lines.map(({product, size, quantity}) => <div className="cart-row" key={product.name+size}>
          <Photo item={product}/>
          <div><strong>{product.name}</strong><p>Size {size} · ${product.price.toFixed(2)}</p>
            <button aria-label={`Decrease ${product.name} size ${size}`} onClick={() => adjust(product.name,size,-1)}>−</button>
            {quantity}
            <button aria-label={`Increase ${product.name} size ${size}`} onClick={() => adjust(product.name,size,1)}>+</button>
            <button onClick={() => adjust(product.name,size,-quantity)}>Remove</button>
          </div>
        </div>)}
        {count ? <h3>Subtotal ${(lines.reduce((sum,l) => sum + Math.round(l.product.price*100)*l.quantity,0)/100).toFixed(2)}</h3> : <p>Your cart is empty.</p>}
        <p>Demo cart only. No orders or payments.</p>
        <button className="add" onClick={() => dialog.current?.close()}>Continue shopping</button>
      </div>}
    </dialog>
  </div>;
}
