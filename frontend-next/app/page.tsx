"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TopBar } from "@/components/TopBar";
import { AgentPresence } from "@/components/AgentPresence";
import { MessageBubble, TypingBubble } from "@/components/MessageBubble";
import { Typewriter } from "@/components/Typewriter";
import { ChatInput } from "@/components/ChatInput";
import { InsightPanel } from "@/components/InsightPanel";
import { ComplaintCard } from "@/components/ComplaintCard";
import { streamChat } from "@/lib/api";
import { STRINGS } from "@/lib/i18n";
import { areaTheme, riskMeter } from "@/lib/theme";
import type { ChatMeta, Language, Message } from "@/lib/types";

const QUICK_EXIT_URL = "https://www.google.com/search?q=weather";

interface Turn {
  user: string;
  reply: string;
  meta?: ChatMeta;
  pending: boolean;
  error?: boolean;
  typed: boolean;
  phase?: string; // live agent-progress label while pending
}

export default function Page() {
  const [lang, setLang] = useState<Language>("en");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [showInsight, setShowInsight] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const historyRef = useRef<Message[]>([]);
  const t = STRINGS[lang];

  // Theme follows the most recent classification; risk follows latest risk.
  const lastMeta = useMemo(
    () => [...turns].reverse().find((x) => x.meta)?.meta,
    [turns]
  );
  const area = areaTheme(lastMeta?.classification?.primary_category ?? "unknown");
  const risk = riskMeter(lastMeta?.risk?.level ?? "low");

  const quickExit = useCallback(() => {
    historyRef.current = [];
    setTurns([]);
    window.location.replace(QUICK_EXIT_URL);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") quickExit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [quickExit]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [turns]);

  const markTyped = (idx: number) =>
    setTurns((prev) => {
      const next = [...prev];
      if (next[idx]) next[idx] = { ...next[idx], typed: true };
      return next;
    });

  const send = useCallback(
    async (text: string, action?: string) => {
      if (busy) return;
      setBusy(true);
      // For a plain message we add it to history; for an action button the
      // visible "user" line is the button label, but we keep history intact.
      if (!action) {
        historyRef.current = [...historyRef.current, { role: "user", content: text }];
      }
      const idx = turns.length;
      setTurns((prev) => [...prev, { user: text, reply: "", pending: true, typed: false }]);

      try {
        let replyText = "";
        let meta: ChatMeta | undefined;
        for await (const evt of streamChat(historyRef.current, lang, undefined, action)) {
          if (evt.type === "phase") {
            // Live progress label while the multi-second pipeline runs.
            setTurns((prev) => {
              const next = [...prev];
              next[idx] = { ...next[idx], phase: evt.label };
              return next;
            });
          } else if (evt.type === "token") {
            replyText = evt.text;
            setTurns((prev) => {
              const next = [...prev];
              // Reply text has started; clear the progress label.
              next[idx] = { ...next[idx], reply: replyText, phase: undefined };
              return next;
            });
          } else if (evt.type === "meta") {
            meta = evt.meta;
          }
        }
        historyRef.current = [...historyRef.current, { role: "assistant", content: replyText }];
        setTurns((prev) => {
          const next = [...prev];
          next[idx] = { ...next[idx], reply: replyText, meta, pending: false, typed: false };
          return next;
        });
      } catch {
        setTurns((prev) => {
          const next = [...prev];
          next[idx] = { ...next[idx], reply: t.apiError, pending: false, error: true, typed: true };
          return next;
        });
      } finally {
        setBusy(false);
      }
    },
    [busy, lang, t.apiError, turns.length]
  );

  // User tapped an intake option: treat it as a typed answer (goes to history).
  const sendAnswer = useCallback((answer: string) => send(answer), [send]);
  // User tapped a navigation action button: send its id + label.
  const sendAction = useCallback(
    (id: string, label: string) => send(label, id),
    [send]
  );

  const dangerous = risk.label === "High" || risk.label === "Critical";

  return (
    <div className="flex h-screen flex-col bg-paper">
      <TopBar
        t={t}
        accent={area.accent}
        accentDeep={area.accentDeep}
        tint={area.tint}
        lang={lang}
        onLang={setLang}
      />

      <div className="flex flex-1 overflow-hidden">
        {/* conversation column */}
        <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden" style={{ background: "linear-gradient(180deg,#faf6ee 0%,#f1ebe0 100%)" }}>
          {/* persistent emergency line, emphasized only when risk is high */}
          <div
            className="z-10 flex flex-none items-center justify-center gap-2 border-b border-line px-4 py-2 text-center text-[12.5px] transition"
            style={
              dangerous
                ? { background: "rgba(171,67,52,0.12)", color: "#8a2f24" }
                : { background: "#fbf6ef", color: "#9a9182" }
            }
          >
            {t.banner}
          </div>

          <div
            className="pointer-events-none absolute -top-[150px] left-1/2 h-[380px] w-[620px] -translate-x-1/2 opacity-[0.12] blur-[46px]"
            style={{ background: `radial-gradient(circle, ${area.accent}, transparent 68%)` }}
          />

          <div ref={scrollRef} className="scroll-area relative flex-1 overflow-auto px-6 pb-6 pt-7">
            <div className="mx-auto flex max-w-[720px] flex-col gap-5">
              <AgentPresence t={t} accent={area.accent} accentDeep={area.accentDeep} />

              {/* agent opening line */}
              <MessageBubble role="assistant" accent={area.accent} accentDeep={area.accentDeep}>
                {t.agentOpening}
              </MessageBubble>

              {turns.map((turn, i) => {
                const isLast = i === turns.length - 1;
                const animate = isLast && !turn.typed && !turn.error;
                return (
                  <div key={i} className="flex flex-col gap-5">
                    <MessageBubble role="user" accent={area.accent} accentDeep={area.accentDeep}>
                      {turn.user}
                    </MessageBubble>

                    {turn.pending && !turn.reply ? (
                      <TypingBubble
                        accent={area.accent}
                        accentDeep={area.accentDeep}
                        label={turn.phase}
                      />
                    ) : (
                      <MessageBubble role="assistant" accent={area.accent} accentDeep={area.accentDeep}>
                        <Typewriter
                          text={turn.reply}
                          animate={animate}
                          accent={area.accent}
                          onDone={() => markTyped(i)}
                        />
                      </MessageBubble>
                    )}

                    {/* Autonomously drafted complaint (any turn that has one). */}
                    {turn.meta?.complaint && !turn.pending ? (
                      <ComplaintCard
                        complaint={turn.meta.complaint}
                        accent={area.accent}
                        accentDeep={area.accentDeep}
                        tint={area.tint}
                      />
                    ) : null}

                    {/* Agentic controls: only under the latest, settled turn. */}
                    {isLast && !turn.pending && !busy && (
                      <>
                        {/* Intake: the agent asked back — tap-able options. */}
                        {turn.meta?.intake_question?.options?.length ? (
                          <div className="flex flex-wrap gap-2 pl-1">
                            {turn.meta.intake_question.options.map((opt) => (
                              <button
                                key={opt}
                                onClick={() => sendAnswer(opt)}
                                className="rounded-full border px-3.5 py-1.5 text-[13px] transition hover:opacity-80"
                                style={{ borderColor: area.accent, color: area.accentDeep, background: area.tint }}
                              >
                                {opt}
                              </button>
                            ))}
                          </div>
                        ) : null}

                        {/* Navigation: next-step action menu. */}
                        {turn.meta?.action_menu?.length ? (
                          <div className="flex flex-wrap gap-2 pl-1">
                            {turn.meta.action_menu.map((a) => (
                              <button
                                key={a.id}
                                onClick={() => sendAction(a.id, a.label)}
                                className="rounded-xl border px-3.5 py-2 text-[13px] font-medium transition hover:opacity-90"
                                style={{ borderColor: area.accent, color: "#fff", background: area.accentDeep }}
                              >
                                {a.label}
                              </button>
                            ))}
                          </div>
                        ) : null}
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <ChatInput
            placeholder={t.placeholder}
            reassure={t.inputReassure}
            accent={area.accent}
            accentDeep={area.accentDeep}
            disabled={busy}
            onSend={send}
          />
        </main>

        {/* insight panel */}
        <InsightPanel
          t={t}
          area={area}
          risk={risk}
          meta={lastMeta}
          live={busy || (turns.length > 0 && !turns[turns.length - 1].typed)}
          open={showInsight}
          onToggle={() => setShowInsight((v) => !v)}
        />
      </div>
    </div>
  );
}
