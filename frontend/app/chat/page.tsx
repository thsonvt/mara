"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  sendChat,
  getChatModels,
  getStorageBackend,
  StorageBackend,
  getTrace,
  getAgents,
  getProfile,
  ChatResponse,
  TraceResponse,
  AgentCard,
  ProfileResponse,
  SessionSummary,
} from "@/app/lib/api";
import { AgentCards } from "@/app/components/AgentCards";
import { TracePanel } from "@/app/components/TracePanel";
import { MongoDocViewer } from "@/app/components/MongoDocViewer";
import { Storefront } from "@/app/components/Storefront";
import "./store.css";
import { CustomerTab } from "@/app/components/CustomerTab";
import { Tabs, Tab } from "@leafygreen-ui/tabs";
import { Icon } from "@leafygreen-ui/icon";
import { Description } from "@leafygreen-ui/typography";
import { Pipeline, Stage } from "@leafygreen-ui/pipeline";
import { Spinner } from "@leafygreen-ui/loading-indicator";
import { BasicEmptyState } from "@leafygreen-ui/empty-state";
import Banner from "@leafygreen-ui/banner";
import ReactMarkdown from "react-markdown";
import WhyMongoDBBanner from "../components/WhyMongoDBBanner";
import WhyMongoDBModal from "../components/WhyMongoDBModal";
import Image from "next/image";

interface Message {
  role: "user" | "assistant";
  content: string;
  sessionId?: string;
  toolCallCount?: number;
}

const USERS = [
  { id: "user001", name: "Alice Chen", label: "Outdoor enthusiast" },
  { id: "user002", name: "Bob Martinez", label: "Budget traveler" },
  { id: "user003", name: "Carol Kim", label: "Sustainability-focused" },
];

const SAMPLE_QUERIES_BY_USER: Record<string, string[]> = {
  user001: [
    "Find a waterproof rain jacket in size M under $160. Include the product name and price.",
    "I need waterproof hiking boots under $150, size 10, preferably sustainable brands",
    "What's the best rain jacket for a weekend backpacking trip?",
    "Find me trekking poles and a base layer under $200 total",
  ],
  user002: [
    "Find a waterproof rain jacket in size M under $160. Include the product name and price.",
    "What gear do I need for my first overnight hike?",
    "I'm looking for hiking boots under $100 for wide feet",
    "What's a good beginner backpack for weekend camping?",
  ],
  user003: [
    "Find a waterproof rain jacket in size M under $160. Include the product name and price.",
    "Compare the Patagonia Nano Puff vs Arc'teryx Cerium for alpine starts",
    "I need trail running shoes that can handle technical Vermont terrain",
    "What base layers work best for mountaineering in cold, wet conditions?",
  ],
};

const TAB_ORDER = ["customer", "agents", "trace", "database"] as const;
type TabName = (typeof TAB_ORDER)[number];
const onEks = process.env.NEXT_PUBLIC_MARA_LOCAL === "eks";

function agentInfrastructure(storage: StorageBackend | undefined, model: string) {
  if (!storage) return "Google ADK · A2A · Storage unconfirmed";
  const inference = model ? "Amazon Bedrock" : onEks ? "Qwen on EC2" : "llama.cpp";
  const runtime = `Google ADK · ${onEks ? "EKS" : "A2A"} · ${inference}`;
  if (storage === "aurora") return `${runtime} · Aurora PostgreSQL · Full-text search`;
  if (onEks) return `${runtime} · MongoDB · Text search`;
  if (process.env.NEXT_PUBLIC_MARA_LOCAL === "1") return `${runtime} · MongoDB Local · Text search`;
  return "Google ADK · A2A · MongoDB Atlas · Voyage AI";
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [recommendedNames, setRecommendedNames] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [models, setModels] = useState<Record<string, string>>({});
  const [storage, setStorage] = useState<StorageBackend>();
  const [model, setModel] = useState("");
  const [selectedUser, setSelectedUser] = useState(USERS[0]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [agents, setAgents] = useState<AgentCard[]>([]);
  const [trace, setTrace] = useState<TraceResponse | null>(null);
  const [activeTab, setActiveTab] = useState<TabName>("agents");
  const [activeAgent, setActiveAgent] = useState<string | undefined>();
  const [mounted, setMounted] = useState(false);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [latestSession, setLatestSession] = useState<SessionSummary | null>(
    null,
  );
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showWhyModal, setShowWhyModal] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const inspector = useRef<HTMLDialogElement>(null);
  const chatInput = useRef<HTMLInputElement>(null);
  const thread = useRef<HTMLDivElement>(null);

  function openInspector(tab: TabName) {
    setActiveTab(tab);
    inspector.current?.showModal();
  }
  function focusChat() {
    setChatOpen(true);
    requestAnimationFrame(() => chatInput.current?.focus());
  }

  const activeTabIndex = TAB_ORDER.indexOf(activeTab);
  const databaseLabel = storage === "aurora" ? "Aurora" : storage === "mongodb" ? "MongoDB" : "Database";
  const traceCount = trace?.toolInvocations.length ?? 0;
  const sampleQueries =
    SAMPLE_QUERIES_BY_USER[selectedUser.id] ?? SAMPLE_QUERIES_BY_USER.user001;

  useEffect(() => {
    setMounted(true);
    getStorageBackend().then(setStorage).catch(() => setStorage(undefined));
    getChatModels().then(setModels).catch(() => setModels({}));
  }, []);
  useEffect(() => {
    getAgents()
      .then(setAgents)
      .catch(() => {});
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setProfile(null);
    setProfileLoading(true);
    getProfile(selectedUser.id, controller.signal)
      .then(setProfile)
      .catch(() => {})
      .finally(() => setProfileLoading(false));
    return () => controller.abort();
  }, [selectedUser.id]);

  useEffect(() => {
    const list = thread.current;
    if (!list) return;
    const last = list.querySelector<HTMLElement>("[data-last]");
    list.scrollTop = last ? last.offsetTop - 12 : list.scrollHeight;
  }, [messages]);

  useEffect(() => {
    if (!onEks || !loading || !sessionId) return;
    const start = Date.now();
    let stopped = false;
    let fetching = false;
    const timer = window.setInterval(async () => {
      setElapsed(Math.floor((Date.now() - start) / 1000));
      if (fetching) return;
      fetching = true;
      try {
        const progress = await getTrace(sessionId);
        if (!stopped) setTrace(progress);
      } catch {
        // A trace read can fail independently of the active chat request.
      } finally {
        fetching = false;
      }
    }, 5000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [loading, sessionId]);

  async function handleSend() {
    if (!input.trim() || loading) return;

    const userMessage = input.trim();
    const isNewSession = !sessionId;
    const turnSession = sessionId ?? (onEks ? crypto.randomUUID() : undefined);
    if (turnSession) setSessionId(turnSession);
    setElapsed(0);
    setInput("");
    setErrorMsg(null);
    setMessages((prev) => [...prev, { role: "user", content: userMessage }]);
    setLoading(true);
    setActiveAgent("PlannerAgent");
    setActiveTab("trace");

    try {
      const response: ChatResponse = await sendChat({
        userId: selectedUser.id,
        message: userMessage,
        sessionId: turnSession,
        model: model || undefined,
      });

      setSessionId(response.sessionId);
      setRecommendedNames(response.recommendedNames);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.reply,
          sessionId: response.sessionId,
          toolCallCount: response.toolCallCount,
        },
      ]);

      if (isNewSession) {
        const now = new Date().toISOString();
        setLatestSession({
          sessionId: response.sessionId,
          preview: userMessage,
          messageCount: 2,
          createdAt: now,
          updatedAt: now,
          starred: false,
        });
      }

      const [traceResult, profileResult] = await Promise.allSettled([
        getTrace(response.sessionId),
        getProfile(selectedUser.id),
      ]);
      if (traceResult.status === "fulfilled") setTrace(traceResult.value);
      if (profileResult.status === "fulfilled") setProfile(profileResult.value);
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "Could not reach the orchestrator.");
    } finally {
      setLoading(false);
      setActiveAgent(undefined);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  function newSession(nextModel = "", draft = "") {
    setMessages([]);
    setModel(nextModel);
    setRecommendedNames([]);
    setSessionId(null);
    setTrace(null);
    setInput(draft);
    setLatestSession(null);
    setErrorMsg(null);
  }

  async function handleResumeSession(summary: SessionSummary) {
    try {
      const traceData = await getTrace(summary.sessionId);
      const raw =
        (traceData.session.messages as Array<{
          role: string;
          content: string;
        }>) ?? [];
      setMessages(
        raw.map((m) => ({
          role: m.role as "user" | "assistant",
          content: m.content,
        })),
      );
      setSessionId(summary.sessionId);
      setModel(typeof traceData.session.model === "string" ? traceData.session.model : "");
      setRecommendedNames(traceData.recommendedNames);
      setErrorMsg(null);
      setInput("");
      focusChat();
      setTrace(traceData);
      setActiveTab("trace");
    } catch {
      setErrorMsg("Could not load session — please try again.");
    }
  }

  return (
    <Storefront
      selectedUser={selectedUser}
      onUserClick={() => openInspector("customer")}
      onInspect={() => openInspector(traceCount ? "trace" : "agents")}
      onResume={handleResumeSession}
      latestSession={latestSession}
      onNewChat={() => { newSession(); focusChat(); }}
      onChat={focusChat}
      loading={loading}
      traceCount={traceCount}
      recommendedNames={recommendedNames}
      hasReply={messages.some(m => m.role === "assistant")}
    >
      <aside className={`advisor ${chatOpen ? "chat-open" : ""}`} aria-label="Trail advisor">
        <div className="advisor-top">
          <Icon glyph="Sparkle" size={21}/> Trail Advisor
          <button onClick={() => openInspector("agents")}>Agents</button>
          <button className="close-advisor" aria-label="Close advisor" onClick={() => setChatOpen(false)}><Icon glyph="X"/></button>
        </div>
        {(Object.keys(models).length > 0 || model) && <div className="advisor-model">
          <label>Model
            <select value={model} disabled={loading} onChange={e => {
              if (sessionId) newSession(e.target.value, input);
              else setModel(e.target.value);
            }}>
              <option value="">Qwen 3 4B · {process.env.NEXT_PUBLIC_MARA_LOCAL === "eks" ? "EC2" : "Local"}</option>
              {Object.entries(models).map(([id, name]) =>
                <option key={id} value={id}>{name} · AWS</option>)}
              {model && !models[model] && <option value={model}>AWS unavailable</option>}
            </select>
          </label>
          {model && <p>Bedrock global inference sends chat and tool data to AWS. Use sample data only.</p>}
          {!model && onEks && <p>Qwen runs on EC2 and can take several minutes. Use sample data only.</p>}
          {sessionId && <p>{loading ? "You can switch models after this reply." : "Switching models starts a new chat. This one stays in Chat history."}</p>}
        </div>}
        {errorMsg && (
          <div className="px-5 pt-3">
            <Banner variant="danger" onClose={() => setErrorMsg(null)}>
              {errorMsg}
            </Banner>
          </div>
        )}

        <div className="thread" ref={thread} role="log" aria-label="Conversation">
          {!messages.length && <div className="chat-intro">
            <div className="assistant-mark"><Icon glyph="Sparkle" size={25}/></div>
            <h2>Hi, {selectedUser.name.split(" ")[0]}!</h2>
            <p>What are you looking for? Tell me about your next trip, your size or your budget.</p>
            <h3>Try asking</h3>
            {sampleQueries.map(q => <button key={q} className="suggestion"
              onClick={() => { setInput(q); focusChat(); }}>
              {q}<Icon glyph="ArrowRight" size={16}/>
            </button>)}
          </div>}
          {messages.map((msg, idx) => (
            <div key={idx} className={msg.role} data-last={idx === messages.length - 1 || undefined}>
              {msg.role === "user" ? (
                <div className="whitespace-pre-wrap">{msg.content}</div>
              ) : (
                  <ReactMarkdown
                    components={{
                      p: ({ children }) => (
                        <p className="mb-2 last:mb-0 leading-relaxed">
                          {children}
                        </p>
                      ),
                      ul: ({ children }) => (
                        <ul className="list-disc pl-4 mb-2 space-y-0.5">
                          {children}
                        </ul>
                      ),
                      ol: ({ children }) => (
                        <ol className="list-decimal pl-4 mb-2 space-y-0.5">
                          {children}
                        </ol>
                      ),
                      li: ({ children }) => (
                        <li className="leading-snug">{children}</li>
                      ),
                      strong: ({ children }) => (
                        <strong className="font-semibold">{children}</strong>
                      ),
                      em: ({ children }) => (
                        <em className="italic">{children}</em>
                      ),
                      h1: ({ children }) => (
                        <h1 className="font-bold text-base mb-1 mt-2">
                          {children}
                        </h1>
                      ),
                      h2: ({ children }) => (
                        <h2 className="font-semibold mb-1 mt-2">{children}</h2>
                      ),
                      h3: ({ children }) => (
                        <h3 className="font-semibold mb-1 mt-1">{children}</h3>
                      ),
                      code: ({ className, children }) =>
                        className?.includes("language-") ? (
                          <code className="block bg-black/10 rounded px-2 py-1.5 font-mono text-xs mb-2 whitespace-pre-wrap">
                            {children}
                          </code>
                        ) : (
                          <code className="bg-black/10 rounded px-1 py-0.5 font-mono text-xs">
                            {children}
                          </code>
                        ),
                      pre: ({ children }) => (
                        <pre className="mb-2 overflow-x-auto">{children}</pre>
                      ),
                      blockquote: ({ children }) => (
                        <blockquote className="border-l-2 border-gray-400 pl-3 italic mb-2 text-gray-600">
                          {children}
                        </blockquote>
                      ),
                      hr: () => <hr className="border-gray-300 my-2" />,
                      a: ({ href, children }) => (
                        <a
                          href={href}
                          className="underline text-green-700 hover:text-green-800"
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {children}
                        </a>
                      ),
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                )}
            </div>
          ))}
          {loading && <div className="my-4">
            <Spinner size={16} direction="horizontal" description={onEks && elapsed > 0
              ? `${model ? models[model] : "Qwen on EC2"} · ${elapsed}s elapsed · ${traceCount} tool calls in this chat`
              : "Checking your preferences and the catalog…"} />
            {onEks && elapsed >= 30 && <p className="mt-3 text-sm">
              You can <a className="underline" href="/chat" target="_blank" rel="noopener">open a new chat</a> while this runs.
              Check Chat history for the saved reply.
            </p>}
          </div>}
        </div>
        <div className="composer">
          <div>
            <input aria-label="Your message" ref={chatInput} value={input} onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown} placeholder="Ask about outdoor gear…" disabled={loading || (!!model && !models[model])} />
            <button aria-label="Send" onClick={handleSend} disabled={loading || !input.trim() || (!!model && !models[model])}><Icon glyph="ArrowRight" size={20}/></button>
          </div>
          {sessionId && <button className="trace-link" onClick={() => openInspector("trace")}>
            {traceCount} tool calls · View trace · {sessionId.slice(0,8)}
          </button>}
        </div>
      </aside>
      <dialog ref={inspector} className="shop-modal inspector" aria-label="Advisor details">
        <div className="inspect-title">
          <strong>Advisor details</strong>
          <button onClick={() => inspector.current?.close()} aria-label="Close details"><Icon glyph="X"/></button>
        </div>
        <div className="inspect-content">
          {mounted && (
            <Tabs
              value={activeTabIndex}
              onValueChange={(idx) => setActiveTab(TAB_ORDER[idx as number])}
              aria-label="Debug panel"
            >
              <Tab name={<span className="flex items-center gap-1.5"><Icon glyph="Person" size={14} />Customer</span>}>
                <div className="p-4 pt-3">
                  <CustomerTab
                    users={USERS}
                    selectedUser={selectedUser}
                    onSelectUser={(user) => {
                      inspector.current?.close();
                      setSelectedUser(user);
                      newSession();
                    }}
                    onMemoryReset={() => {
                      setProfileLoading(true);
                      getProfile(selectedUser.id)
                        .then(setProfile)
                        .catch(() => {})
                        .finally(() => setProfileLoading(false));
                    }}
                    loading={loading}
                    profile={profile}
                    profileLoading={profileLoading}
                  />
                </div>
              </Tab>

              <Tab name={<span className="flex items-center gap-1.5"><Icon glyph="AIModel" size={14} />Agents</span>}>
                <div className="p-4 pt-3">
                  <WhyMongoDBBanner title={storage === "mongodb" ? "🍃 Why MongoDB for Agentic AI" : "Agent infrastructure"}>
                    {agentInfrastructure(storage, model)}
                  </WhyMongoDBBanner>
                  <Description
                    className="mb-2 mt-2 block text-xs uppercase tracking-wide text-gray-500"
                    style={{ margin: "1rem 0 0 0" }}
                  >
                    Orchestration flow
                  </Description>
                  <div className="mb-4">
                    <Pipeline size="small">
                      <Stage>User Query</Stage>
                      <Stage>PlannerAgent</Stage>
                      <Stage>ProfileAgent</Stage>
                      <Stage>ProductAgent</Stage>
                      <Stage>Response</Stage>
                    </Pipeline>
                  </div>
                  <Description className="mb-2 block text-xs uppercase tracking-wide text-gray-500" style={{ margin: '1rem 0 0 0' }}>
                    Three agents work together to assist customers, they
                    communicate through the A2A protocol.
                  </Description>
                  {agents.length > 0 ? (
                    <AgentCards
                      agents={agents}
                      activeAgent={loading ? activeAgent : undefined}
                    />
                  ) : (
                    <BasicEmptyState
                      title="No agents loaded"
                      description="Connect to the backend to load agent cards"
                      graphic={<Image src="/icons/agent.png" alt="No invocations" width={150} height={150} />}
                    />
                  )}
                </div>
              </Tab>

              <Tab name={<span className="flex items-center gap-1.5"><Icon glyph="MagnifyingGlass" size={14} />Trace{traceCount > 0 ? ` (${traceCount})` : ""}</span>}>
                <div className="p-4 pt-3">
                  <TracePanel databaseLabel={databaseLabel} invocations={trace?.toolInvocations ?? []} />
                </div>
              </Tab>

              <Tab name={<span className="flex items-center gap-1.5"><Icon glyph="Database" size={14} />{databaseLabel}</span>}>
                <div className="p-4 pt-3">
                  <MongoDocViewer
                    storage={storage}
                    session={trace?.session ?? {}}
                    memory={profile?.memory ?? {}}
                    products={trace?.products ?? []}
                    agentState={trace?.agentState ?? {}}
                    toolInvocations={trace?.toolInvocations ?? []}
                    adkEvents={trace?.adkEvents ?? []}
                    onLearnMore={() => { inspector.current?.close(); setShowWhyModal(true); }}
                  />
                </div>
              </Tab>
            </Tabs>
          )}
        </div>
      </dialog>
      {storage === "mongodb" && <WhyMongoDBModal open={showWhyModal} onClose={() => setShowWhyModal(false)} />}
    </Storefront>
  );
}
