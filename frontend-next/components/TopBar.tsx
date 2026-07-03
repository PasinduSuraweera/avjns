"use client";

import type { Language } from "@/lib/types";
import type { Strings } from "@/lib/i18n";

function LockIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </svg>
  );
}

// Brand mark: a protective shield holding a soft speech bubble. Uses the active
// category accent so it stays part of the theme.
function LogoMark({ accent, accentDeep }: { accent: string; accentDeep: string }) {
  return (
    <div
      className="flex h-9 w-9 flex-none items-center justify-center rounded-[11px]"
      style={{ background: `linear-gradient(140deg, ${accent}, ${accentDeep})` }}
      aria-hidden
    >
      <svg width="20" height="20" viewBox="0 0 64 64" fill="none">
        <path
          d="M32 8 L52 15 V32 C52 44 43 52 32 56 C21 52 12 44 12 32 V15 Z"
          fill="rgba(255,255,255,.22)"
        />
        <path
          d="M24 24 h16 a4 4 0 0 1 4 4 v7 a4 4 0 0 1 -4 4 h-9 l-6 5 v-5 h-1 a4 4 0 0 1 -4 -4 v-7 a4 4 0 0 1 4 -4 Z"
          fill="#fff"
        />
      </svg>
    </div>
  );
}
export function TopBar({
  t,
  accent,
  accentDeep,
  tint,
  lang,
  onLang,
}: {
  t: Strings;
  accent: string;
  accentDeep: string;
  tint: string;
  lang: Language;
  onLang: (l: Language) => void;
}) {
  return (
    <header className="flex h-[66px] flex-none items-center justify-between border-b border-line bg-paper3 px-6">
      {/* brand */}
      <div className="flex items-center gap-3">
        <LogoMark accent={accent} accentDeep={accentDeep} />
        <div className="leading-tight">
          <div className="max-w-[420px] font-serif-bold text-[15px] italic leading-snug text-ink sm:text-[16px]">
            {t.brand}
          </div>
          <div className="mt-0.5 text-[11.5px] tracking-wide text-faint">{t.tagline}</div>
        </div>
      </div>

      {/* controls */}
      <div className="flex items-center gap-3">
        {/* language */}
        <div className="flex overflow-hidden rounded-full border border-line bg-white text-xs">
          {(["en", "si"] as Language[]).map((l) => (
            <button
              key={l}
              onClick={() => onLang(l)}
              className="px-3 py-1.5 font-semibold transition"
              style={
                lang === l
                  ? { background: accent, color: "#fff" }
                  : { color: "#6b6358" }
              }
            >
              {l === "en" ? "EN" : "සිංහල"}
            </button>
          ))}
        </div>

        {/* anonymous pill */}
        <div
          className="hidden items-center gap-2 rounded-full px-3.5 py-2 text-xs font-semibold sm:flex"
          style={{ background: tint, color: accentDeep }}
        >
          <LockIcon />
          {t.anonymousPill}
        </div>
      </div>
    </header>
  );
}
