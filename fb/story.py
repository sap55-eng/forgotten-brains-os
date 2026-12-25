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
- "reel_script": the voiceover for a 25-35 second Reel about the same story (65-85 words, spoken English):
  sentence 1 = the hook; then stakes, the twist, the uplifting payoff; last sentence exactly
  "History forgot her. We won't." (or him/them). Mark 3-5 key words with *asterisks* (gold captions).
- caption: line 1 = the hook in normal case; then 2-3 short lines that add one NEW surprising fact;
  then a question that is easy and fun to answer in the comments. Max 70 words.
  Do not add the brand signature, the system adds it.
Do not add a YouTube call to action (the system adds it).

Reply with ONLY JSON:
{{"id": "surname-in-lowercase", "figure": "Full Name", "hooks": [5 strings], "slides": [5 strings], "reel_script": "...",
  "kickers": [5 strings], "pictures": [5 strings], "outro": "...", "mood": "wonder|triumph|hope",
  "caption": "...", "hashtags": ["#ForgottenBrains", 5 more],
  "sources": [{{"name": "...", "url": "https://..."}}, {{"name": "...", "url": "https://..."}}]}}"""
    return verify(llm.ask_json(prompt, system=SYSTEM), "carousel")


FORMAT_JSON = """{"id": "surname-in-lowercase", "figure": "Full Name", "hooks": [5 strings], "slides": [5 strings],
  "reel_script": "...", "kickers": [5 strings], "pictures": [5 strings], "outro": "...",
  "mood": "wonder|triumph|hope", "caption": "...", "hashtags": ["#ForgottenBrains", 5 more],
  "sources": [{"name": "...", "url": "https://..."}, {"name": "...", "url": "https://..."}]}"""


def guess_who(avoid: list[str], series: str = "", learned: str = "") -> dict:
    """'Guess who?' quiz carousel: 3 clues, the answer on slide 5. People comment guesses -> reach."""
    theme = f"Today's series: {series}. Pick someone who fits it." if series else ""
    prompt = f"""Choose a real, inspiring, overlooked person with well-known archive photos. {theme}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

{PSYCHOLOGY}
{learned}

Write a "GUESS WHO?" Instagram quiz carousel (5 slides; the system adds a closing slide):
- slides[0]: a 3-7 word teaser hook, e.g. "SHE SAVED MILLIONS. *GUESS WHO?*" (never the name).
- slides[1], [2], [3]: CLUE 1, 2, 3 (max 18 words each), from hard to easy, each a surprising true fact.
  Never the name. Clue 3 should make many people go "oh, I know this!". Don't start with "Clue 1:"
  (the label above already says it).
- slides[4]: the answer: "It was *Full Name*." plus one uplifting line why it matters today (max 20 words).
- "kickers": ["GUESS WHO?", "CLUE 1", "CLUE 2", "CLUE 3", "THE ANSWER"]
- "pictures": 5 Wikimedia search words: slides 1-4 are things from their story (never their face, it would
  give the answer away): instrument, place, document, object; slide 5 = "Full Name portrait".
- "hooks": 5 teaser options; "outro": max 7 words, e.g. "Did you guess right? Tell us."
- caption: line 1 "Can you guess who? Comment your answer BEFORE you swipe to the end 👇", then one line of
  extra intrigue (no name), then a question. Max 50 words.
- "reel_script": 60-80 words: "Can you guess who this is? Clue one..." three clues with short pauses, then the
  reveal, then "History forgot her. We won't." (or him/them). Mark 3-5 key words with *asterisks*.
- "mood": "wonder".

Reply with ONLY JSON: {FORMAT_JSON}"""
    return verify(llm.ask_json(prompt, system=SYSTEM), "quiz carousel")


def two_part(avoid: list[str], series: str = "", learned: str = "") -> dict:
    """A story told in two carousels on two days. Part 1 ends on a cliffhanger -> people follow for part 2."""
    theme = f"Today's series: {series}. Pick a story that fits it." if series else ""
    prompt = f"""Choose a real, overlooked person whose story has a big turning point. {theme}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

{PSYCHOLOGY}
{learned}

Write a TWO-PART Instagram carousel story (5 slides each; the system adds the closing slides).
PART 1 builds the stakes and ends on the biggest open question (a cliffhanger, true, not clickbait).
PART 2 (posted tomorrow) answers it: the twist and the uplifting payoff.
Rules for both parts like a normal carousel: hooks 3-7 words, other slides max 20 words, ONE *gold* word per slide,
"kickers" (max 3 words, ALL CAPS; part 2 starts with "PART 2"), "pictures" (5 Wikimedia search words: part 1
slide 1 = "Full Name portrait"), "mood". Part 1 "outro" = the open question in max 7 words.
Captions: part 1 ends with "Part 2 tomorrow - follow so you don't miss it."; part 2 starts with
"Part 2 of the story of ...". Max 60 words each. Each part has its own "reel_script" (60-80 words,
part 1 ends "Part two tomorrow.", part 2 ends "History forgot her. We won't.").

Reply with ONLY JSON: {{"figure": "Full Name", "id": "surname", "part1": {FORMAT_JSON}, "part2": {FORMAT_JSON}}}"""
    return verify(llm.ask_json(prompt, max_tokens=12000, system=SYSTEM), "two-part carousel")


STYLE = S.get("picture_style") or (
    "cinematic photorealistic historical documentary still, 16:9 landscape, dramatic chiaroscuro lighting, "
    "desaturated sepia and teal grade with warm gold highlights, subtle film grain, rich period detail "
    "(old documents, letters, formulas, instruments, newspapers), no text, no captions, no logos")


def _picture_rules() -> tuple[str, str]:
    if S.get("pictures") == "free_ai":
        return ("""Split the narration into 16-22 scenes of 60-90 words (a new picture every 20-30 seconds keeps
viewers watching). For every scene give ONE picture, like a film director planning shots:
- Usually an AI film still: "picture_prompt" (30-60 words): one cinematic, historically accurate shot -
  place, era, objects, light, camera angle (wide establishing shot, extreme close-up of hands/instrument/
  document, crowd, silhouette against a window, view from behind). NEVER show the main person's face in an
  AI picture (the AI cannot draw their real face): use hands, silhouettes, backs, distant figures.
- 3-5 scenes (the opening, the reveal of who they are, an emotional peak, the ending) use a REAL archive photo
  instead: set "real_photo": true and "archive": Wikimedia search words (e.g. "Lise Meitner portrait").
Vary the shots so no two scenes in a row look alike.""",
                '"scenes": [{"text": "narration", "chapter": "optional label", "picture_prompt": "...", '
                '"real_photo": false, "archive": ""}],')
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
                '"scenes": [{"text": "narration", "chapter": "optional label", "picture_prompt": "..."}],\n  "character_prompt": "...", '
                '"thumbnail_prompt": "...",')
    return ("""Split the narration into 14-24 scenes of 30-80 words. Each scene gets ONE picture, chosen by a short
Wikimedia Commons search (a real archive photo, place, document, machine or painting from that era -
e.g. "Lise Meitner 1930s", "Kaiser Wilhelm Institute Berlin", "uranium fission apparatus Deutsches Museum").
Prefer searches that will find real historical images; avoid modern or generic searches.""",
            '"scenes": [{"text": "narration", "chapter": "optional label", "picture": "wikimedia search words"}],')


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


def long_video(avoid: list[str], idea: str | None = None, series: str = "", learned: str = "") -> dict:
    words = int(S["long_video_words"])
    n_shorts = int(S["shorts_per_video"])
    who = f"Write about: {idea}." if idea else "Choose the person yourself (someone with a dramatic, true story)."
    picture_rules, scene_json = _picture_rules()
    theme = f"This week's series: {series}. Pick a story that fits it." if series and not idea else ""
    prompt = f"""{who}
{theme}
Do NOT use any of these people: {", ".join(avoid) or "none"}.

{PSYCHOLOGY}
{learned}

Write a YouTube documentary narration of about {words} words (about {round(words / 150)} minutes), read
by one narrator, in the SAME voice as our Instagram posts. Structure it as 3-4 chained Story Loops:
- Cold open (first 20-30 seconds): the hook line first, then stakes + the big question. No "welcome to my channel".
- Each loop ends with a head fake and immediately re-hooks into the next question.
- Final loop: the uplifting payoff and why it matters to the viewer today.
- The LAST sentence of the narration is exactly: "History forgot them. We won't." (use "her"/"him" if it reads
  better: "History forgot her. We won't."). Right before it, one line inviting viewers to subscribe.
- Mark ONE key word or short phrase per scene with *asterisks* (shown in gold in the subtitles; never read aloud).
- Give some scenes (where a new chapter starts, about every 2-3 scenes) a "chapter": a tiny label, max 3 words,
  ALL CAPS, like our Instagram kickers: "VIENNA, 1847", "THE IDEA", "THE TWIST", "TODAY".
- "hook": the opening hook as on-screen text, 3-7 words (fully true, no hedge words).
- "mood": music under the voice: "wonder", "triumph" or "hope".

{picture_rules}

Also pick {n_shorts} SHORTS: each a run of consecutive scenes that works ON ITS OWN as a 35-55 second
vertical video (about 90-140 words) - it must start with a hook and end on a twist or open question.
Give each short a hook title (max 8 words, ALL CAPS fine) and an Instagram caption (max 50 words, no CTA).

Reply with ONLY JSON:
{{"slug": "surname-topic", "figure": "Full Name", "years": "1878-1968",
  "title": "YouTube title, max 70 characters, curiosity without clickbait lies",
  "thumbnail_text": "max 5 words", "hook": "3-7 words", "mood": "wonder|triumph|hope",
  "description": "YouTube description: 2 short paragraphs + 'Sources:' list",
  "tags": ["10-15 YouTube tags"],
  "hashtags": ["#ForgottenBrains", 5 more],
  {scene_json}
  "shorts": [{{"title": "...", "from": 1, "to": 4, "caption": "..."}}],
  "sources": [{{"name": "...", "url": "https://..."}}]}}
Scene numbers in shorts start at 1."""
    return verify(llm.ask_json(prompt, max_tokens=20000, system=SYSTEM), "long video")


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
    try:
        out = llm.ask_json(prompt, max_tokens=20000, system=SYSTEM)
    except llm.LLMError as e:
        if "credits" in str(e) or "key" in str(e):
            raise
        draft["_factcheck"] = [f"fact-check pass failed ({e}); the writer's own sources are used"]
        return draft
    fixed = out.get("fixed") or draft
    fixed["_factcheck"] = out.get("issues", [])
    return fixed
