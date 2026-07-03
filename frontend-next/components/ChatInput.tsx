"use client";

import { useLayoutEffect, useRef, useState } from "react";

// Rounded pill input + circular gradient send (arrow-up). Enter to send.
export function ChatInput({
  placeholder,
  reassure,
  accent,
  accentDeep,
  disabled,
  onSend,
}: {
  placeholder: string;
  reassure: string;
  accent: string;
  accentDeep: string;
  disabled: boolean;
  onSend: (text: string) => void;
}) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 130) + "px";
  }, [value]);

  function submit() {
    const text = value.trim();
    if (!text || disabled) return;
    onSend(text);
    setValue("");
  }

  return (
    <div className="flex-none px-6 pb-5 pt-3.5">
      <div className="mx-auto flex max-w-[720px] items-end gap-3 rounded-[28px] border border-white/90 bg-white/[0.78] p-2 pl-[22px] shadow-[0_18px_44px_-20px_rgba(90,60,40,.5),0_2px_6px_-2px_rgba(90,60,40,.15)] backdrop-blur">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={placeholder}
          className="max-h-[130px] flex-1 resize-none self-center bg-transparent py-2 text-[15px] text-ink outline-none placeholder:text-faint"
        />
        <button
          onClick={submit}
          disabled={disabled || !value.trim()}
          aria-label="Send"
          className="grid h-[46px] w-[46px] flex-none place-items-center rounded-full transition active:scale-95 disabled:opacity-40"
          style={{ background: `linear-gradient(135deg, ${accent}, ${accentDeep})`, boxShadow: `0 12px 26px -8px ${accent}` }}
        >
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </div>
      <div className="mx-auto mt-[11px] max-w-[720px] text-center text-[11.5px] text-faint">
        {reassure}
      </div>
    </div>
  );
}
