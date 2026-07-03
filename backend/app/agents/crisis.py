"""Crisis Responder Agent (SUPER PROMPT §3.2, §7.6).

Engaged when the Safety Sentinel sets crisis_triggered. Supportive guidance +
safe routes. Never names self-harm methods; never ends/refuses in a crisis;
never requests PII. Output is plain conversational text.
"""
from __future__ import annotations

from .. import groq_client, prompts
from ..agents.guidance import _chunks_for_prompt
from ..state import CaseState

# Always-available fallback so a crisis turn NEVER fails to respond (§7.6).
_FALLBACK_EN = (
    "I'm really glad you reached out, and I'm sorry you're going through this. "
    "Your safety matters most right now.\n\n"
    "If you are in immediate danger, please contact your local emergency "
    "services or a trusted person near you right now.\n\n"
    "You don't have to face this alone. In Sri Lanka there are services that "
    "help in situations like this, for example, the Police Children & Women "
    "Bureau, and (for anyone under 18) the National Child Protection Authority. "
    "Please verify current contact details from an official source.\n\n"
    "None of this is your fault. Whenever you feel ready, I'm here to help you "
    "understand your options. There's no pressure, and any decision is yours."
)

_FALLBACK_SI = (
    "ඔබ අප හා සම්බන්ධ වීම ගැන මට ඉතා සතුටුයි. ඔබට මේ අත්දැකීම ලැබීම ගැන මට කනගාටුයි. "
    "මේ මොහොතේ ඔබේ ආරක්ෂාව තමයි වැදගත්ම දේ.\n\n"
    "ඔබ දැන් ක්ෂණික අනතුරක සිටී නම්, කරුණාකර දැන්ම ඔබේ ප්‍රදේශයේ හදිසි සේවා හෝ "
    "විශ්වාසවන්ත අයෙකු සම්බන්ධ කරගන්න.\n\n"
    "ඔබට මේකට තනියම මුහුණ දෙන්න අවශ්‍ය නැහැ. වයස අවුරුදු 18ට අඩු අය සඳහා ජාතික ළමා "
    "ආරක්ෂණ අධිකාරිය වැනි සේවා ශ්‍රී ලංකාවේ තිබේ. නිල මූලාශ්‍රයකින් වත්මන් සම්බන්ධතා "
    "තොරතුරු තහවුරු කරගන්න.\n\n"
    "මෙහි කිසිවක් ඔබේ වරදක් නොවේ. ඔබ සූදානම් වූ විට, ඔබේ විකල්ප තේරුම් ගැනීමට මම "
    "මෙහි සිටිමි. කිසිදු බලකිරීමක් නැත, තීරණය ඔබේය."
)


def run(state: CaseState) -> str:
    state.log("crisis")
    state.phase = "stabilize"
    sys = prompts.with_language(
        prompts.safety_preamble(state.language) + "\n\n" + prompts.CRISIS,
        state.language,
    )
    user = (
        f"Detected signals: {state.safety.signals}\n"
        f"Victim age band: {state.classification.victim_age_band}\n"
        f"Conversation:\n{state.transcript()}\n\n"
        f">>> THE USER'S LATEST MESSAGE (respond to THIS person, specifically):\n"
        f"{state.last_user_message()}\n\n"
        f"KB chunks (ground institution/support references in these when "
        f"available; never invent contacts):\n{_chunks_for_prompt(state.retrieved)}"
    )
    try:
        reply = groq_client.chat(
            sys, user, temperature=0.4, max_tokens=900,
            reasoning_effort="critical",  # crisis reply, safety-sensitive
        )
        if not reply.strip():
            raise ValueError("empty crisis reply")
    except (ValueError, RuntimeError):
        reply = _FALLBACK_SI if state.language == "si" else _FALLBACK_EN
    state.draft_reply = reply
    return reply
