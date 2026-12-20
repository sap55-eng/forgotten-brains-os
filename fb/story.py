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


PSYCHOLOGY = """WHY PEOPLE STOP, SWIPE, SAVE AND SHARE (use all of it):
- CURIOSITY GAP: the hook tells enough to make a question itch, never the answer. The answer comes late.
- POSITIVE HIGH-AROUSAL EMOTION gets shared most: AWE (how big the idea was), ADMIRATION / ELEVATION
  (courage, stubbornness, kindness), TRIUMPH and VINDICATION (she was right all along). Injustice is only
  the setup; the feeling people leave with must be uplifting: "she was brilliant", "he was right", "wow".
- SPECIFIC beats vague: ages, years, numbers, places, objects ("at 23", "in a cold Paris shed").
- MAKE IT ABOUT THE VIEWER: connect to their life today ("the phone in your hand", "every vaccine you got").
- OPEN LOOPS: every slide ends with a reason to swipe; the next slide pays it off and opens a new one.
- SHORT: one idea per slide. Simple words a 12-year-old knows."""


def carousel(avoid: list[str], idea: str | None = None, series: str = "", learned: str = "") -> dict:
    who = f"Write about: {idea}." if idea else "Choose the person yourself (someone with a real, inspiring story and well-known archive photos)."
    theme = f"Today's series: {series}. Pick a story that fits it." if series and not idea else ""
    prompt = f"""{who}
{theme}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

{PSYCHOLOGY}
{learned}

Write ONE Instagram carousel (5 slides, then the system adds a closing slide):
- "hooks": 5 different hook options (3-7 words each; vary the type: question, contrast, number,
  "the woman who...", bold claim). Then choose the strongest as slides[0].
  The hook must be fully true WITHOUT hedge words (never "reportedly", "allegedly", "maybe").
- slides[0]: the chosen hook (3-7 words, e.g. "THE WOMAN THE NOBEL MISSED", "SHE PROVED THEM WRONG").
- slides[1]: stakes - who, when, where, what was at risk (max 20 words).
- slides[2]: the breakthrough in plain words, with awe (max 20 words).
- slides[3]: the twist - what everyone expected vs what happened (max 20 words).
- slides[4]: the payoff - why it matters to the viewer today, uplifting (max 20 words).
- In every slide put ONE key word or short phrase between *asterisks*; it is printed in gold.
- "kickers": 5 tiny labels shown above each slide (max 3 words, ALL CAPS), e.g. "VIENNA, 1847", "THE IDEA", "THE TWIST".
- "pictures": 5 Wikimedia Commons search words, one per slide: slide 1 is the person's portrait
  ("Full Name portrait"); others are REAL archive things: places, instruments, documents, the discovery itself.
- "outro": one short emotional line for the last slide (max 7 words), e.g. "Now you know her name."
  (the brand signature "History forgot them. We won't." is added by the system).
- "mood": the music: "wonder" (awe, discovery), "triumph" (vindication, victory) or "hope" (bittersweet, warm).
- caption: line 1 = the hook in normal case; then 2-3 short lines that add one NEW surprising fact;
  then a question that is easy and fun to answer in the comments. Max 70 words.
  Do not add the brand signature, the system adds it.
Do not add a YouTube call to action (the system adds it).

Reply with ONLY JSON:
{{"id": "surname-in-lowercase", "figure": "Full Name", "hooks": [5 strings], "slides": [5 strings],
  "kickers": [5 strings], "pictures": [5 strings], "outro": "...", "mood": "wonder|triumph|hope",
  "caption": "...", "hashtags": ["#ForgottenBrains", 5 more],
  "sources": [{{"name": "...", "url": "https://..."}}, {{"name": "...", "url": "https://..."}}]}}"""
    return verify(llm.ask_json(prompt, system=SYSTEM), "carousel")


STYLE = S.get("picture_style") or (
    "cinematic photorealistic historical documentary still, 16:9 landscape, dramatic chiaroscuro lighting, "
    "desaturated sepia and teal grade with warm gold highlights, subtle film grain, rich period detail "
    "(old documents, letters, formulas, instruments, newspapers), no text, no captions, no logos")


def _picture_rules() -> tuple[str, str]:
    if S.get("pictures") in ("chatgpt", "openai"):
        return (f"""Split the narration into 14-18 scenes of 70-110 words. The creator makes one picture per scene
in ChatGPT with the "Consistent Character" GPT, so for every scene write "picture_prompt": a ready-to-paste
image prompt (40-70 words) describing ONE striking, historically accurate moment for that scene: setting,
era, what the person is doing, expression, camera angle, light. Refer to the main person as
"[CHARACTER]" (their face is kept from the reference). Vary shots: close-ups, wide establishing shots, documents and
objects, crowds, places. Every prompt ends with this style: "{STYLE}".
Also write "character_prompt": a description of the person for the picture maker: who the
person is, their age range in the story, typical clothing of the period, and the style above.
And "thumbnail_prompt": a YouTube thumbnail in the channel's style - the person's face large on one
side, a collage of period documents/objects behind, and the thumbnail text in huge distressed white
capital letters with one word on a red band, gold accents, 16:9.""",
                '"scenes": [{"text": "narration", "picture_prompt": "..."}],\n  "character_prompt": "...", '
                '"thumbnail_prompt": "...",')
    return ("""Split the narration into 14-24 scenes of 30-80 words. Each scene gets ONE picture, chosen by a short
Wikimedia Commons search (a real archive photo, place, document, machine or painting from that era -
e.g. "Lise Meitner 1930s", "Kaiser Wilhelm Institute Berlin", "uranium fission apparatus Deutsches Museum").
Prefer searches that will find real historical images; avoid modern or generic searches.""",
            '"scenes": [{"text": "narration", "picture": "wikimedia search words"}],')


def picture_prompts(meta: dict, texts: list[str]) -> dict:
    """ChatGPT prompts for an existing script (used when a video is remade)."""
    import json
    prompt = f"""This is the narration of a Forgotten Brains documentary about {meta.get('figure')} ({meta.get('years', '')}),
title "{meta.get('title', '')}", thumbnail text "{meta.get('thumbnail_text', '')}". Scenes:
{json.dumps(texts, ensure_ascii=False)}

{_picture_rules()[0]}
Write exactly {len(texts)} picture prompts, one per scene, in order.
Reply with ONLY JSON: {{"picture_prompts": ["..."], "character_prompt": "...", "thumbnail_prompt": "..."}}"""
    return llm.ask_json(prompt, max_tokens=12000, system=SYSTEM)


def long_video(avoid: list[str], idea: str | None = None) -> dict:
    words = int(S["long_video_words"])
    n_shorts = int(S["shorts_per_video"])
    who = f"Write about: {idea}." if idea else "Choose the person yourself (someone with a dramatic, true story)."
    picture_rules, scene_json = _picture_rules()
    prompt = f"""{who}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

Write a YouTube documentary narration of about {words} words (about {round(words / 150)} minutes), read
by one narrator. Structure it as 3-4 chained Story Loops:
- Cold open (first 20-30 seconds): stakes + big question. No "welcome to my channel".
- Each loop ends with a head fake and immediately re-hooks into the next question.
- Final loop: payoff, why it matters today, one sentence inviting viewers to subscribe for the next forgotten mind.

{picture_rules}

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
  {scene_json}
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
Never fix a hook (slides[0] / thumbnail text) by adding a hedge word like "reportedly": if it is not fully
true, replace it with a different, fully true hook of the same punch (for a carousel, pick from "hooks").
Keep word limits and the *asterisk* highlights.

Reply with ONLY JSON: {{"issues": ["what you changed and why"], "fixed": <the corrected draft, same keys>}}

DRAFT:
{json.dumps(draft, ensure_ascii=False)}"""
    out = llm.ask_json(prompt, max_tokens=16000, system=SYSTEM)
    fixed = out.get("fixed") or draft
    fixed["_factcheck"] = out.get("issues", [])
    return fixed
