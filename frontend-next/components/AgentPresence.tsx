"use client";

import type { Strings } from "@/lib/i18n";

// Calm "you're in a private space" presence shown above the thread / empty state.
export function AgentPresence({
  t,
  accent,
  accentDeep,
}: {
  t: Strings;
  accent: string;
  accentDeep: string;
}) {
  return (
    <div className="mb-1.5 flex flex-col items-center gap-[13px] text-center">
      <div className="relative h-16 w-16 animate-floaty" aria-hidden>
        <span
          className="absolute -inset-3 animate-breathe rounded-full opacity-40 blur-[9px]"
          style={{ background: `radial-gradient(circle, ${accent}, transparent 70%)` }}
        />
        <span
          className="absolute inset-0 rounded-full"
          style={{
            background: `linear-gradient(140deg, ${accent}, ${accentDeep})`,
            boxShadow: `0 14px 30px -10px ${accent}`,
          }}
        />
        <span className="absolute inset-0 flex items-center justify-center">
          <span className="h-3.5 w-3.5 animate-breathe rounded-full bg-white/85" />
        </span>
      </div>
      <div>
        <div className="font-serif text-[19px] italic text-ink">{t.presenceTitle}</div>
        <div className="mt-[5px] inline-flex items-center gap-1.5 text-xs text-faint">
          <span className="h-1.5 w-1.5 rounded-full bg-riskLow" />
          {t.presenceSub}
        </div>
      </div>
    </div>
  );
}
