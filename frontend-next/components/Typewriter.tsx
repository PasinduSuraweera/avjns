"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Markdown renderer with a soft, trauma-informed tone. Compact spacing so the
// reply reads as one calm message, not a dense document.
function Markdown({ text }: { text: string }) {
  return (
    <div className="space-y-2.5 text-[15px] leading-[1.6]">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => <p className="m-0">{children}</p>,
          strong: ({ children }) => (
            <strong className="font-semibold text-ink">{children}</strong>
          ),
          ul: ({ children }) => (
            <ul className="m-0 list-disc space-y-1 pl-5">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="m-0 list-decimal space-y-1 pl-5">{children}</ol>
          ),
          li: ({ children }) => <li className="m-0">{children}</li>,
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium underline underline-offset-2"
            >
              {children}
            </a>
          ),
          h1: ({ children }) => (
            <p className="m-0 font-semibold text-ink">{children}</p>
          ),
          h2: ({ children }) => (
            <p className="m-0 font-semibold text-ink">{children}</p>
          ),
          h3: ({ children }) => (
            <p className="m-0 font-semibold text-ink">{children}</p>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

// Types text out character-by-character with a soft caret while typing.
// When `animate` is false (history), renders instantly. Calls onDone when done.
// The reply is rendered as Markdown (bold, lists, links), never raw markup.
export function Typewriter({
  text,
  animate,
  accent,
  onDone,
}: {
  text: string;
  animate: boolean;
  accent: string;
  onDone?: () => void;
}) {
  const [shown, setShown] = useState(animate ? "" : text);
  const [typing, setTyping] = useState(animate);

  useEffect(() => {
    if (!animate) {
      setShown(text);
      setTyping(false);
      return;
    }
    setShown("");
    setTyping(true);
    let i = 0;
    const id = setInterval(() => {
      i = Math.min(i + 3, text.length);
      setShown(text.slice(0, i));
      if (i >= text.length) {
        clearInterval(id);
        setTyping(false);
        onDone?.();
      }
    }, 16);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, animate]);

  return (
    <div className="relative">
      <Markdown text={shown} />
      {typing && (
        <span
          className="ml-0.5 inline-block h-[1.05em] w-[8px] translate-y-[2px] animate-pulse align-middle"
          style={{ background: accent }}
        />
      )}
    </div>
  );
}
