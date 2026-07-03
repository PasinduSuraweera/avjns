"use client";

import { useState } from "react";
import type { ComplaintDraft } from "@/lib/types";

// Renders an autonomously drafted complaint letter. The user copies or
// downloads it and submits it themselves — the system never files it (§15).
export function ComplaintCard({
  complaint,
  accent,
  accentDeep,
  tint,
}: {
  complaint: ComplaintDraft;
  accent: string;
  accentDeep: string;
  tint: string;
}) {
  const [copied, setCopied] = useState(false);

  const fullText =
    `To: ${complaint.addressed_to}\n` +
    `Subject: ${complaint.subject}\n\n` +
    `${complaint.body}\n`;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(fullText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard blocked — user can still select/download */
    }
  };

  const download = () => {
    const blob = new Blob([fullText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "complaint-draft.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div
      className="rounded-2xl border bg-white/80 p-4 shadow-sm"
      style={{ borderColor: accent }}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <span
          className="rounded-full px-2.5 py-1 text-[11px] font-semibold"
          style={{ background: tint, color: accentDeep }}
        >
          Draft complaint · you submit it
        </span>
        <div className="flex gap-2">
          <button
            onClick={copy}
            className="rounded-lg border px-3 py-1.5 text-[12.5px] font-medium transition hover:opacity-80"
            style={{ borderColor: accent, color: accentDeep }}
          >
            {copied ? "Copied ✓" : "Copy"}
          </button>
          <button
            onClick={download}
            className="rounded-lg px-3 py-1.5 text-[12.5px] font-medium text-white transition hover:opacity-90"
            style={{ background: accentDeep }}
          >
            Download
          </button>
        </div>
      </div>

      <div className="rounded-xl bg-paper3 p-3 font-mono text-[12.5px] leading-relaxed text-ink">
        <div className="text-faint">To: {complaint.addressed_to}</div>
        <div className="mb-2 text-faint">Subject: {complaint.subject}</div>
        <pre className="whitespace-pre-wrap font-mono">{complaint.body}</pre>
      </div>

      <p className="mt-2 text-[11.5px] italic text-faint">{complaint.disclaimer}</p>
    </div>
  );
}
