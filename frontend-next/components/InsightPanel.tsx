"use client";

import { AnimatePresence, motion } from "framer-motion";
import type { Strings } from "@/lib/i18n";
import type { ChatMeta } from "@/lib/types";
import type { AreaTheme, RiskMeter } from "@/lib/theme";

function CheckIcon() {
  return (
    <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 13l4 4 10-11" />
    </svg>
  );
}

// Live "agent activity" pulse — signals the panel previews the reasoning flow.
function ActivityIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 12h3.5l2-6 4 13 2.5-7H21" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

// Turn the raw backend trace into ordered, friendly reasoning steps.
function reasoningSteps(trace: string[], t: Strings): { label: string; done: boolean }[] {
  const has = (p: string) => trace.some((s) => s.startsWith(p));
  const steps: { label: string; done: boolean }[] = [];
  if (has("safety")) steps.push({ label: t.steps.safety, done: true });
  if (has("triage")) steps.push({ label: t.steps.triage, done: true });
  if (has("risk")) steps.push({ label: t.steps.risk, done: true });
  if (has("retrieval")) steps.push({ label: t.steps.retrieval, done: true });
  if (has("critic")) steps.push({ label: t.steps.critic, done: true });
  if (has("crisis")) steps.push({ label: t.steps.crisis, done: true });
  // trailing in-progress hint
  steps.push({ label: t.steps.guidance, done: trace.includes("emit") });
  return steps;
}

export function InsightPanel({
  t,
  area,
  risk,
  meta,
  live,
  open,
  onToggle,
}: {
  t: Strings;
  area: AreaTheme;
  risk: RiskMeter;
  meta?: ChatMeta;
  live: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  const off = "rgba(255,255,255,0.13)";
  const seg = (i: number) => (i <= risk.n ? risk.color : off);
  const steps = meta?.trace?.length ? reasoningSteps(meta.trace, t) : [];

  const body = (
    <div className="flex w-[326px] flex-none flex-col gap-4">
      {/* glow field */}
      <div className="pointer-events-none absolute -right-16 -top-20 h-[340px] w-[340px] opacity-30 blur-[40px]" style={{ background: `radial-gradient(circle, ${area.accent}, transparent 66%)` }} />
      <div className="pointer-events-none absolute -bottom-32 -left-20 h-[320px] w-[320px] opacity-30 blur-[48px]" style={{ background: `radial-gradient(circle, ${area.accentDeep}, transparent 70%)` }} />

      {/* header */}
      <div className="relative">
        <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.16em] text-[#cdbfb9]">
          <span className="relative h-2 w-2">
            <span className="absolute inset-0 rounded-full" style={{ background: area.accent }} />
            <span className="absolute inset-0 animate-ringPulse rounded-full" style={{ background: area.accent }} />
          </span>
          {t.panelTitle}
        </div>
        <div className="mt-1.5 text-[12.5px] text-[#8f817c]">{t.panelSub}</div>
      </div>

      {/* area detected */}
      <Card>
        <Label>{t.areaDetected}</Label>
        <div className="flex items-start gap-2.5">
          <span className="mt-1 h-[11px] w-[11px] flex-none rounded" style={{ background: area.accent, boxShadow: `0 0 14px 1px ${area.accent}` }} />
          <span className="text-base font-semibold leading-snug text-[#f3ebe7]">{area.area}</span>
        </div>
        <Note>{t.areaNote}</Note>
      </Card>

      {/* risk meter */}
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <Label className="mb-0">{t.riskLevel}</Label>
          <span className="rounded-full px-3 py-[5px] text-xs font-bold text-white" style={{ background: risk.color, boxShadow: `0 0 18px -2px ${risk.color}` }}>
            {risk.label}
          </span>
        </div>
        <div className="flex gap-1.5">
          {[1, 2, 3, 4].map((i) => (
            <span key={i} className="h-2 flex-1 rounded" style={{ background: seg(i), boxShadow: i <= risk.n ? `0 0 10px -1px ${risk.color}` : "none" }} />
          ))}
        </div>
        <div className="mt-2 flex justify-between text-[10.5px] text-[#6f635f]">
          <span>{t.riskScale.low}</span><span>{t.riskScale.medium}</span><span>{t.riskScale.high}</span><span>{t.riskScale.critical}</span>
        </div>
        <Note>{t.riskNote}</Note>
      </Card>

      {/* reasoning */}
      {steps.length > 0 && (
        <Card>
          <div className="mb-3.5 flex items-center gap-2">
            <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#e7cdd4]">{t.reasoning}</span>
            <span className="inline-flex gap-[3px]">
              {[0, 0.2, 0.4].map((d, i) => (
                <span key={i} className="h-1 w-1 animate-blink rounded-full" style={{ background: area.accent, animationDelay: `${d}s` }} />
              ))}
            </span>
          </div>
          <div className="flex flex-col gap-[13px]">
            {steps.map((s, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: -4 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: live ? i * 0.3 : 0 }}
                className="flex gap-[11px] text-[12.5px] leading-[1.45] text-[#cabbb6]"
              >
                {s.done ? (
                  <span className="mt-px flex h-[17px] w-[17px] flex-none items-center justify-center rounded-full" style={{ background: area.accent, boxShadow: `0 0 12px -1px ${area.accent}` }}>
                    <CheckIcon />
                  </span>
                ) : (
                  <span className="mt-px flex h-[17px] w-[17px] flex-none items-center justify-center rounded-full border-2 border-white/20">
                    <span className="h-1.5 w-1.5 animate-breathe rounded-full" style={{ background: risk.color }} />
                  </span>
                )}
                {s.label}
              </motion.div>
            ))}
          </div>
        </Card>
      )}

      {/* boundary */}
      <div className="relative mt-auto rounded-[18px] border border-white/[0.06] bg-black/20 px-4 py-[15px] text-[12px] leading-[1.55] text-[#9a8d88]">
        <b className="text-[#d9cbc6]">{t.boundary.split(".")[0]}.</b>
        {t.boundary.slice(t.boundary.indexOf(".") + 1)}
      </div>
    </div>
  );

  return (
    <>
      {/* ---- Desktop (lg+): slide-in column that takes layout width ---- */}
      <div className="relative hidden flex-none lg:flex">
        <AnimatePresence initial={false}>
          {open && (
            <motion.aside
              key="panel-desktop"
              initial={{ width: 0, opacity: 0 }}
              animate={{ width: 374, opacity: 1 }}
              exit={{ width: 0, opacity: 0 }}
              transition={{ duration: 0.22, ease: "easeInOut" }}
              className="scroll-dark relative flex flex-col gap-4 overflow-y-auto overflow-x-hidden border-l border-black/30 bg-night p-6"
            >
              {body}
            </motion.aside>
          )}
        </AnimatePresence>
      </div>

      {/* ---- Mobile (< lg): overlay drawer with a dimming backdrop ---- */}
      <AnimatePresence>
        {open && (
          <motion.div
            key="panel-mobile"
            className="fixed inset-0 z-40 lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            {/* backdrop: tap to close */}
            <div
              className="absolute inset-0 bg-black/55 backdrop-blur-sm"
              onClick={onToggle}
              aria-hidden
            />
            {/* drawer slides in from the right */}
            <motion.aside
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "tween", duration: 0.26, ease: "easeInOut" }}
              className="scroll-dark absolute right-0 top-0 flex h-full w-[88vw] max-w-[374px] flex-col gap-4 overflow-y-auto overflow-x-hidden border-l border-black/30 bg-night p-6"
            >
              <button
                onClick={onToggle}
                aria-label={t.panelHide}
                className="absolute right-4 top-4 z-10 flex h-8 w-8 items-center justify-center rounded-full border border-white/15 bg-white/[0.06] text-[#cdbfb9] transition hover:bg-white/[0.12] hover:text-white"
              >
                <CloseIcon />
              </button>
              {body}
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ---- Floating button: shown on every screen size ----
          Previews the live agent reasoning + animations; pulses while the
          agent is working to invite a peek. Sits above the chat input. */}
      <button
        onClick={onToggle}
        aria-label={open ? "Hide agent activity panel" : "Preview agent activity"}
        title={open ? t.panelHide : t.panelPreview}
        className="fixed bottom-[150px] right-5 z-50 flex h-12 w-12 items-center justify-center rounded-full text-white shadow-[0_18px_40px_-12px_rgba(0,0,0,0.55)] transition-transform hover:scale-105 active:scale-95 sm:bottom-[124px] lg:bottom-7 lg:right-7 lg:h-14 lg:w-14"
        style={{ background: `linear-gradient(140deg, ${area.accent}, ${area.accentDeep})` }}
      >
        {/* pulsing ring while live (and panel closed) */}
        {live && !open && (
          <span
            className="absolute inset-0 animate-ringPulse rounded-full"
            style={{ background: area.accent }}
          />
        )}
        <span className="relative">{open ? <CloseIcon /> : <ActivityIcon />}</span>
      </button>
    </>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative rounded-[18px] border border-white/[0.09] bg-white/[0.045] p-4">
      {children}
    </div>
  );
}
function Label({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`mb-3 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-[#8f817c] ${className}`}>{children}</div>;
}
function Note({ children }: { children: React.ReactNode }) {
  return <div className="mt-3.5 text-[12px] leading-[1.5] text-[#8f817c]">{children}</div>;
}
