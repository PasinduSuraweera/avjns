// API layer: streams POST /api/chat and splits the reply text from the
// `\n\n__AVJNS_META__\n<json>` trailer, mirroring the backend wire format
// (backend/app/main.py: chat()).

import type { ChatMeta, Language, Message } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_AVJNS_API?.replace(/\/$/, "") ||
  "http://127.0.0.1:8000";

const META_MARKER = "\n\n__AVJNS_META__\n";
const PHASE_MARKER = "__AVJNS_PHASE__";

export type StreamEvent =
  | { type: "phase"; label: string } // live agent-progress label (pre-reply)
  | { type: "token"; text: string } // incremental reply text (full reply so far)
  | { type: "meta"; meta: ChatMeta };

/**
 * Stream one turn from the supervisor. Yields the reply text as it grows
 * (each `token` event carries the FULL reply-so-far, simplest for rendering),
 * then a final `meta` event with classification/risk/guidance/trace.
 */
export async function* streamChat(
  messages: Message[],
  language: Language,
  signal?: AbortSignal,
  action?: string | null
): AsyncGenerator<StreamEvent> {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages, language, action: action ?? null }),
    signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`API responded ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  let lastReply = "";
  let metaEmitted = false;
  let phaseDone = false; // becomes true once reply text starts

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });

    // Live progress phases stream FIRST, one per line as agents run:
    //   __AVJNS_PHASE__<label>\n
    // Consume any complete phase lines from the front of the buffer before
    // treating what remains as reply text.
    if (!phaseDone) {
      while (buf.startsWith(PHASE_MARKER)) {
        const nl = buf.indexOf("\n");
        if (nl < 0) break; // incomplete phase line; wait for more bytes
        const label = buf.slice(PHASE_MARKER.length, nl);
        buf = buf.slice(nl + 1);
        if (label) yield { type: "phase", label };
      }
      // If the buffer still begins with a partial phase marker, keep waiting.
      if (PHASE_MARKER.startsWith(buf) && buf.length < PHASE_MARKER.length) {
        continue;
      }
      // Anything else means reply text has begun.
      phaseDone = true;
    }

    const marker = buf.indexOf(META_MARKER);
    if (marker >= 0) {
      // Reply portion is fixed once the marker appears.
      const replyText = buf.slice(0, marker);
      if (replyText !== lastReply) {
        lastReply = replyText;
        yield { type: "token", text: replyText };
      }
      // Meta may still be arriving; we parse it at stream end (below).
    } else {
      if (buf !== lastReply) {
        lastReply = buf;
        yield { type: "token", text: buf };
      }
    }
  }

  // Stream finished. Parse the trailer if present.
  const marker = buf.indexOf(META_MARKER);
  if (marker >= 0 && !metaEmitted) {
    const replyText = buf.slice(0, marker);
    if (replyText !== lastReply) yield { type: "token", text: replyText };
    const metaJson = buf.slice(marker + META_MARKER.length).trim();
    if (metaJson) {
      try {
        const meta = JSON.parse(metaJson) as ChatMeta;
        metaEmitted = true;
        yield { type: "meta", meta };
      } catch {
        // Malformed meta: ignore; the reply text still rendered.
      }
    }
  }
}

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/health`, { method: "GET" });
    return res.ok;
  } catch {
    return false;
  }
}
