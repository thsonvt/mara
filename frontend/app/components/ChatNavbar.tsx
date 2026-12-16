"use client";

import { Icon } from "@leafygreen-ui/icon";
import { SessionPickerPopover } from "./SessionPickerPopover";
import type { SessionSummary } from "../lib/api";

interface ChatNavbarProps {
  selectedUser: { id: string; name: string; label: string };
  onUserClick: () => void;
  onResume: (session: SessionSummary) => void;
  latestSession: SessionSummary | null;
  onNewChat: () => void;
  loading: boolean;
  onInspect: () => void;
  onCart: () => void;
  count: number;
  query: string;
  onSearch: (query: string) => void;
  onBrowse: () => void;
  onChat: () => void;
  traceCount: number;
}

export function ChatNavbar({
  selectedUser, onUserClick, onResume, latestSession, onNewChat, loading,
  onInspect, onCart, count, query, onSearch, onBrowse, onChat, traceCount,
}: ChatNavbarProps) {
  return (
    <header className="store-header">
      <nav className="shop-nav" aria-label="Store">
        <button className="store-logo" onClick={onBrowse} aria-label="The Trail Store home">
          <svg width="43" height="34" viewBox="0 0 44 34" fill="none" aria-hidden>
            <path d="M2 30 17 5l7 12 5-8 13 21H2Z" stroke="#ffbd55" strokeLinejoin="round" strokeWidth="3.5"/>
            <path d="m10 18 6 2 4-5m-3 15 8-14" stroke="#ffbd55" strokeWidth="3.5"/>
          </svg>
          Trail Store
        </button>
        <form role="search" onSubmit={e => { e.preventDefault(); onSearch(query); }}>
          <input type="search" placeholder="Search rain jackets by name, brand or feature" aria-label="Search rain jackets" value={query} onChange={e => onSearch(e.target.value)} />
          <button aria-label="Search"><Icon glyph="MagnifyingGlass" size={21} /></button>
        </form>
        <button className="shop-account" onClick={onUserClick} aria-label={`Open customer profile for ${selectedUser.name}`}>
          <img src={`/users/${selectedUser.id}.png`} alt="" width="34" height="34" />
          <span>Hello, {selectedUser.name.split(" ")[0]}<strong>My profile <Icon glyph="ChevronDown" size={12}/></strong></span>
        </button>
        <button className="cart-link" onClick={onCart} aria-label={`Shopping cart, ${count} items`}>
          <svg width="36" height="32" viewBox="0 0 36 32" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden>
            <path d="M1 5h5l4 17h19l5-13M9 14h23"/><circle cx="13" cy="28" r="1.5"/><circle cx="27" cy="28" r="1.5"/>
          </svg>
          <b>{count}</b>Cart
        </button>
      </nav>
      <nav className="shop-subnav" aria-label="Shopping assistant">
        <button onClick={onBrowse}><Icon glyph="Menu" size={16}/> Rain jackets</button>
        <button onClick={onChat}><Icon glyph="Sparkle" size={16}/> Ask the advisor</button>
        <div className="history-link">
          <SessionPickerPopover userId={selectedUser.id} onResume={onResume} latestSession={latestSession} disabled={loading}/>
        </div>
        <button onClick={onNewChat} disabled={loading}><Icon glyph="Plus" size={15}/> New chat</button>
        <button className="inspect-link" onClick={onInspect}><Icon glyph="Database" size={16}/> Agent trace{traceCount ? ` (${traceCount})` : ""}</button>
      </nav>
    </header>
  );
}
