"""What Claude writes for Forgotten Brains: carousels and long-video scripts, built on the Story Loop.

Story Loop (one loop = four beats; great stories chain several):
  1. Stakes        - a person we can root for, something at risk, urgency
  2. Big question  - just enough context that a question forms in the viewer's mind
  3. Head fake     - lead them to expect A, then snap the story to B
  4. Re-hook       - open the next question the moment the last one closes
"""
from __future__ import annotations

from . import llm
from .settings import S

SYSTEM = """You are the head writer of "Forgotten Brains", a documentary brand about historically
overlooked scientists, inventors and thinkers. Brand: "a secret archive where history's missing
geniuses are slowly brought back into the light". Voice: cinematic, warm, a little dry humour,
never sensational. Audience: curious adults on Instagram and YouTube.

You write with the STORY LOOP:
1. STAKES: a person we can root for, something at risk, urgency.
2. BIG QUESTION: give just enough context that a question pops up in the viewer's mind.
3. HEAD FAKE: lead the viewer to expect A, then snap the story to B (a real twist from history).
4. RE-HOOK: open the next question the moment the last one closes.
Chain loops: the end of one loop is the start of the next.

ACCURACY IS THE BRAND. Use only well-documented facts. Never invent quotes, numbers, dialogue or
dates. If a detail is uncertain, leave it out or say "reportedly". Twists must be true.
Every story must be about a real, historically overlooked person. Vary fields, centuries,
countries and genders; include non-Western figures."""


def carousel(avoid: list[str], idea: str | None = None) -> dict:
    who = f"Write about: {idea}." if idea else "Choose the person yourself."
    prompt = f"""{who}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

Write ONE Instagram carousel (5 slides) using one Story Loop:
- slides[0]: the hook, ALL CAPS, max 14 words: stakes + the unfair twist (head fake teased).
- slides[1]: stakes - who, where, when, what was at risk (max 35 words).
- slides[2]: the big question / the breakthrough in plain words (max 35 words).
- slides[3]: the head fake - what everyone expected vs what happened (max 35 words).
- slides[4]: payoff + re-hook - why it matters today, end with an open question or teaser (max 35 words).
caption: first line repeats the hook in normal case, then 2-3 short lines, then a question. Max 60 words.
Do not add a YouTube call to action (the system adds it).

Reply with ONLY JSON:
{{"id": "surname-in-lowercase", "figure": "Full Name", "slides": [5 strings], "caption": "...",
  "hashtags": ["#ForgottenBrains", 5 more], "picture_query": "search words for a public-domain portrait on Wikimedia Commons",
  "sources": [{{"name": "...", "url": "https://..."}}, {{"name": "...", "url": "https://..."}}]}}"""
    return verify(llm.ask_json(prompt, system=SYSTEM), "carousel")


def long_video(avoid: list[str], idea: str | None = None) -> dict:
    words = int(S["long_video_words"])
    n_shorts = int(S["shorts_per_video"])
    who = f"Write about: {idea}." if idea else "Choose the person yourself (someone with a dramatic, true story)."
    prompt = f"""{who}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

Write a YouTube documentary narration of about {words} words (about {round(words / 150)} minutes), read
by one narrator. Structure it as 3-4 chained Story Loops:
- Cold open (first 20-30 seconds): stakes + big question. No "welcome to my channel".
- Each loop ends with a head fake and immediately re-hooks into the next question.
- Final loop: payoff, why it matters today, one sentence inviting viewers to subscribe for the next forgotten mind.

Split the narration into 14-24 scenes of 30-80 words. Each scene gets ONE picture, chosen by a short
Wikimedia Commons search (a real archive photo, place, document, machine or painting from that era -
e.g. "Lise Meitner 1930s", "Kaiser Wilhelm Institute Berlin", "uranium fission apparatus Deutsches Museum").
Prefer searches that will find real historical images; avoid modern or generic searches.

Also pick {n_shorts} SHORTS: each a run of consecutive scenes that works ON ITS OWN as a 35-55 second
vertical video (about 90-140 words) - it must start with a hook and end on a twist or open question.
Give each short a hook title (max 8 words, ALL CAPS fine) and an Instagram caption (max 50 words, no CTA).

Reply with ONLY JSON:
{{"slug": "surname-topic", "figure": "Full Name", "years": "1878-1968",
  "title": "YouTube title, max 70 characters, curiosity without clickbait lies",
  "thumbnail_text": "max 5 words",
  "description": "YouTube description: 2 short paragraphs + 'Sources:' list",
  "tags": ["10-15 YouTube tags"],
  "hashtags": ["#ForgottenBrains", 5 more],
  "scenes": [{{"text": "narration", "picture": "wikimedia search words"}}],
  "shorts": [{{"title": "...", "from": 1, "to": 4, "caption": "..."}}],
  "sources": [{{"name": "...", "url": "https://..."}}]}}
Scene numbers in shorts start at 1."""
    return verify(llm.ask_json(prompt, max_tokens=16000, system=SYSTEM), "long video")


def verify(draft: dict, kind: str) -> dict:
    """Second pass: a strict fact-checker fixes or removes anything not well documented."""
    import json
    prompt = f"""You are a strict fact-checker for a history channel. Check this {kind} draft claim by claim.
For every statement that is wrong, doubtful, exaggerated or not well documented: fix it to the
well-documented version, or remove it. Keep the Story Loop structure, length, style and all JSON keys.
Do not add new claims. If the central twist itself is false, rewrite the piece around a true twist.

Reply with ONLY JSON: {{"issues": ["what you changed and why"], "fixed": <the corrected draft, same keys>}}

DRAFT:
{json.dumps(draft, ensure_ascii=False)}"""
    out = llm.ask_json(prompt, max_tokens=16000, system=SYSTEM)
    fixed = out.get("fixed") or draft
    fixed["_factcheck"] = out.get("issues", [])
    return fixed
