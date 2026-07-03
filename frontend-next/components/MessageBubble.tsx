"use client";

import { motion } from "framer-motion";

function AgentAvatar({ accent, accentDeep }: { accent: string; accentDeep: string }) {
  return (
    <div
      className="h-[30px] w-[30px] flex-none rounded-full"
      style={{ background: `linear-gradient(140deg, ${accent}, ${accentDeep})` }}
    />
  );
}

export function MessageBubble({
  role,
  accent,
  accentDeep,
  children,
}: {
  role: "user" | "assistant";
  accent: string;
  accentDeep: string;
  children: React.ReactNode;
}) {
  const isUser = role === "user";

  if (isUser) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: "easeOut" }}
        className="max-w-[68%] self-end rounded-[22px_5px_22px_22px] px-[18px] py-[15px] text-[15px] leading-[1.55] text-white"
        style={{
          background: `linear-gradient(135deg, ${accent}, ${accentDeep})`,
          boxShadow: `0 16px 32px -16px ${accent}`,
        }}
      >
        {children}
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: "easeOut" }}
      className="flex max-w-[82%] items-end gap-[11px] self-start"
    >
      <AgentAvatar accent={accent} accentDeep={accentDeep} />
      <div className="rounded-[5px_22px_22px_22px] bg-white px-[18px] py-[15px] text-[15px] leading-[1.6] text-ink2 shadow-[0_14px_34px_-18px_rgba(90,60,40,.5)]">
        {children}
      </div>
    </motion.div>
  );
}

// Three dots typing indicator (agent is thinking). When `label` is set it shows
// the live agent-progress phase (e.g. "Looking up the relevant law") so a
// multi-second turn never looks frozen.
export function TypingBubble({
  accent,
  accentDeep,
  label,
}: {
  accent: string;
  accentDeep: string;
  label?: string;
}) {
  return (
    <div className="flex items-end gap-[11px] self-start">
      <AgentAvatar accent={accent} accentDeep={accentDeep} />
      <div className="flex items-center gap-[9px] rounded-[5px_22px_22px_22px] bg-white px-[18px] py-[15px] shadow-[0_14px_34px_-18px_rgba(90,60,40,.5)]">
        <div className="flex items-center gap-[5px]">
          {[0, 0.18, 0.36].map((d, i) => (
            <span
              key={i}
              className="h-[7px] w-[7px] animate-typing rounded-full"
              style={{ background: accent, animationDelay: `${d}s` }}
            />
          ))}
        </div>
        {label ? (
          <span key={label} className="animate-fadein text-[13px] text-faint">
            {label}
          </span>
        ) : null}
      </div>
    </div>
  );
}
