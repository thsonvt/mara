"use client";

import { useState, type ReactNode } from "react";
import Button from "@leafygreen-ui/button";
import { Code } from "@leafygreen-ui/code";
import { Description, InlineCode } from "@leafygreen-ui/typography";
import { BasicEmptyState } from "@leafygreen-ui/empty-state";
import { OrderedList, OrderedListItem } from "@leafygreen-ui/ordered-list";
import WhyMongoDBBanner from "./WhyMongoDBBanner";
import type { StorageBackend } from "@/app/lib/api";
import Image from "next/image";
import { palette } from "@leafygreen-ui/palette";

type DocKey = "session" | "memory" | "products" | "state" | "tools";

interface Props {
  storage?: StorageBackend;
  session: Record<string, unknown>;
  agentState: Record<string, unknown>;
  memory?: Record<string, unknown>;
  products?: unknown[];
  toolInvocations?: unknown[];
  adkEvents?: unknown[];
  onLearnMore?: () => void;
}

// Tabs follow the "5 data needs" order.
const LABELS: Record<DocKey, string> = {
  session: "sessions",
  memory: "user_memory",
  products: "products",
  state: "agent_state",
  tools: "tool_invocations",
};

const whyMongoBanner = (onLearnMore?: () => void) => (
  <WhyMongoDBBanner title="🍃 One Platform - 5 data needs" onLearnMore={onLearnMore} learnMoreLabel="Learn More">
    <OrderedList>
      <OrderedListItem
        title={<span><strong>Short Term Memory: </strong><InlineCode>sessions</InlineCode> + <InlineCode>adk_events</InlineCode> — chat history + the persisted model context.</span>}
      />
      <OrderedListItem
        title={<span><strong>Long Term Memory: </strong><InlineCode>user_memory</InlineCode> — distilled facts that outlast a session.</span>}
      />
      <OrderedListItem
        title={<span><strong>Knowledge: </strong><InlineCode>products</InlineCode> — catalog with 2048-dim vector embeddings (Voyage AI).</span>}
      />
      <OrderedListItem
        title={<span><strong>Agent State: </strong><InlineCode>agent_state</InlineCode> — orchestration checkpoints & decisions.</span>}
      />
      <OrderedListItem
        title={<span><strong>Observability: </strong><InlineCode>tool_invocations</InlineCode> — full audit log with latency.</span>}
      />
    </OrderedList>
  </WhyMongoDBBanner>
);

function SectionLabel({ children }: { children: ReactNode }) {
  return (
    <Description
      className="block text-xs uppercase tracking-wide"
      style={{ color: palette.gray.dark1, margin: "1rem 0 0.5rem 0" }}
    >
      {children}
    </Description>
  );
}
export function MongoDocViewer({
  storage,
  session,
  agentState,
  memory = {},
  products = [],
  toolInvocations = [],
  adkEvents = [],
  onLearnMore,
}: Props) {
  const [activeDoc, setActiveDoc] = useState<DocKey>("session");
  const banner = storage === "mongodb" ? whyMongoBanner(onLearnMore) : (
    <WhyMongoDBBanner title={storage === "aurora" ? "Aurora PostgreSQL Serverless v2" : "Advisor data"}>
      {storage === "aurora" && "PostgreSQL full-text search finds catalog matches. "}
      Inspect the session, saved facts, catalog sample, agent state and tool calls as JSON.
    </WhyMongoDBBanner>
  );

  const docs: Record<DocKey, unknown> = {
    // The model's persisted conversation context is shown as part of the session.
    session: { ...session, adk_events: adkEvents },
    memory,
    products,
    state: agentState,
    tools: toolInvocations,
  };

  const allEmpty = [
    session,
    agentState,
    memory,
    products,
    toolInvocations,
    adkEvents,
  ].every((d) => !d || Object.keys(d).length === 0);

  if (allEmpty) {
    return (
      <>
        {banner}
        <BasicEmptyState
          title={storage === "mongodb" ? "No documents yet" : "No records yet"}
          description="Tool invocations will appear here after you get a response"
          graphic={<Image src="/icons/data.png" alt="No invocations" width={150} height={150} style={{ width: 150, height: "auto" }} />}
        />
      </>
    );
  }

  return (
    <div>
      {banner}
      <SectionLabel>{storage === "mongodb" ? "Select a MongoDB collection" : "Select data to inspect"}</SectionLabel>
      <div className="flex gap-1 mb-2 mt-2 flex-wrap">
        {(Object.keys(LABELS) as DocKey[]).map((key) => {
          const isEmpty = !docs[key] || Object.keys(docs[key]).length === 0;
          return (
            <Button
              key={key}
              size="small"
              variant={activeDoc === key ? "primary" : "default"}
              onClick={() => setActiveDoc(key)}
              disabled={isEmpty}
            >
              {LABELS[key]}
            </Button>
          );
        })}
      </div>
      <div className="relative">
        <div className="absolute top-2 right-2 z-10">
          <InlineCode>{storage === "aurora" ? "Aurora PostgreSQL" : storage === "mongodb" ? "MongoDB Atlas" : "JSON"}</InlineCode>
        </div>
        <div className="overflow-auto">
          <Code language="json" darkMode>
            {JSON.stringify(docs[activeDoc], null, 2)}
          </Code>
        </div>
      </div>
    </div>
  );
}
