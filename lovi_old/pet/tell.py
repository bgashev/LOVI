"""Задание для чужого ИИ: придумать и нарисовать персонажа деталями. По-английски, как и у виджетов."""
import json

START, TWEAK, MEND = "You are a character designer and animator", "Revise this desktop character", "Repair this desktop character"

SAMPLE = {
    "name": "Гриша", "note": "Копит на отпуск", "gait": "waddle",
    "colors": {"skin": "#F6A5B8", "dark": "#D9748F", "gold": "#FFC94D", "ink": "#3A1622"},
    "legs": {"x": 8, "h": 6, "wide": 6.5, "ink": "dark", "foot": "dark", "size": 3.6},
    "eyes": {"x": [-7, 7], "y": -26, "r": [2.4, 3.2], "ink": "ink", "in": "body"}, "mouth": {"x": 0, "y": -13.5, "w": 5, "ink": "ink"}, "cheeks": {"x": 12, "y": -19, "ink": "dark"},
    "parts": [
        {"id": "tail", "role": "tail", "at": [-17, -16], "back": True, "draw": [{"path": "M-16-16C-22-13-24-18-20-20C-17-21-17-16-22-15", "line": "dark", "wide": 2.4}]},
        {"id": "body", "role": "body", "at": [0, -5], "draw": [{"oval": [0, -20, 18, 16.5], "fill": "skin"}]},
        {"id": "ear", "role": "head", "in": "body", "at": [11, -33], "draw": [{"path": "M6-34L15-42L17-29Z", "fill": "dark"}]},
        {"id": "snout", "role": "head", "in": "body", "at": [0, -20], "clean": True, "draw": [{"oval": [0, -20, 5.5, 4], "fill": "dark"}, {"oval": [-2, -20, 1, 1.4], "fill": "ink"}, {"oval": [2, -20, 1, 1.4], "fill": "ink"}]},
        {"id": "armR", "role": "arm", "side": "r", "at": [15, -17], "clean": True, "draw": [{"path": "M15-17L19-10", "line": "dark", "wide": 5.5}]}],
    "parachute": {"colors": ["skin", "gold", "dark"]},
    "acts": [{"name": "Ловит монету", "icon": "M12 3v10M8 9l4 4l4-4M5 20h14", "loop": 1.6, "mood": "happy", "look": [0, -2],
              "parts": {"hero": {"tall": [[0, 1], [0.5, 1], [0.56, 0.88], [0.7, 1.05], [0.8, 1]]}, "armR": {"turn": [[0, 0], [0.4, -120], [0.7, -120], [1, 0]]}},
              "props": [{"at": [0, -36], "y": [[0, -26], [0.5, 2], [1, 2]], "wide": [[0, 1], [0.12, 0.2], [0.25, 1], [0.37, 0.2], [0.5, 1]], "show": [[0, 0], [0.08, 1], [0.5, 1], [0.58, 0]],
                         "draw": [{"oval": [0, -36, 5, 5], "fill": "gold"}]}]}],
}


def rules(idea):
    sample = json.dumps(SAMPLE, ensure_ascii=False, separators=(",", ":"))
    return f"""{START}. Invent one small character that lives on the user's desktop: it walks along the taskbar and icons, sits, sleeps, dances, plays with a ball, jumps down with a parachute and has five activities of its own. You answer with data (JSON), not code. The app draws and animates it.

THE USER'S REQUEST (their own words, any language)
<<<
{idea.strip() or "[describe the character here: who it is and what it is like]"}
>>>

CONCEPT FIRST (think silently, do not print it)
1. Who is this, in one sentence? Give it a clear temper: that temper decides the pose, the face and every activity.
2. Find a silhouette that is recognisable when filled with one flat colour. One bold feature (horns, a huge hat, a long neck, a missing side) beats ten small details.
3. The five activities must belong to this character only. Swap test: if another character could do the same thing and nothing would look wrong, invent another one. Each is a tiny story with a beginning, an action and a result, not just wobbling. At least four of the five use props, and at least one is funny or unexpected.
4. The user may ask for something abstract (a shape, a planet, a blot). Then skip eyes, mouth and legs and let movement carry the character.

DRAWING
- Coordinates: (0,0) is the ground between the feet, x grows to the right, y grows DOWN, so everything above the ground has a negative y. The character faces right.
- Standing height 38 to 50 units, width 28 to 44, centred on x = 0. The lowest point touches y = 0 (legs do that for you, then the body starts at about y = -4).
- It is shown 60 to 110 pixels tall. No detail smaller than 1.5 units, no lines thinner than 1.2.
- Style: flat, rounded, soft vector shapes, 2 to 4 main colours plus one accent, one darker tone of the main colour for depth. No outlines around the whole figure, no gradients, no text.
- It must read on both a light and a dark wallpaper: no body that is almost white or almost black without a contrasting part.
- 6 to 16 parts. Build shapes from curves (C, Q, A), not from polygons with sharp accidental corners.
- The app has four looks (flat, clay, comic, pixel) and shades the parts itself, so do not draw light and shadow.

JSON FORMAT
{{
 "name": up to 14 letters, "note": its temper in 2 to 4 words, "gait": "step" | "waddle" | "hop" | "glide" (glide floats above the ground, use it without legs),
 "colors": {{"anyName": "#RRGGBB", ...}},              every fill and line below is one of these names (or #RRGGBB, #RRGGBBAA)
 "legs": {{"x": half distance between legs, "h": height of the hips, "wide": thickness, "ink": colour, "foot": colour, "size": foot size}},      optional, the app animates them
 "eyes": {{"x": [left, right], "y", "r": [half width, half height], "ink": colour, "white": colour (optional eyeball), "box": true for square eyes, "in": id of the part they sit on}},      optional; one or three eyes are fine
 "mouth": {{"x", "y", "w", "ink", "flat": true for a straight mouth}}, "cheeks": {{"x", "y", "ink"}},      optional; the app changes the face by mood, blinks and looks around, so never draw eyes or a mouth as parts
 "parts": [{{"id", "role": "body" | "head" | "arm" | "tail" | "extra", "side": "l" | "r" for arms, "at": [x, y] of the joint it turns around, "in": id of an EARLIER part it is attached to (optional), "back": true if behind the body, "clean": true if it lies above the shading (nose, arms in front), "draw": [shapes], "always": {{moves}} (optional idle motion)}}],
 "parachute": {{"colors": [2 to 5 colours], "draw": [shapes]}},      a canopy that suits the character: its edge lies on y = 0, 68 wide (x from -34 to 34), up to 30 tall (y down to -30). Without "draw" the app sews one from the colours
 "acts": [exactly 5 of {{"name": 1 to 3 words, "icon": SVG path for a 24×24 line icon, "loop": seconds 0.8 to 5, "mood": "calm" | "happy" | "wow" | "angry" | "sleepy" | "shut", "look": [dx, dy] from -2 to 2, "parts": {{"partId or hero": {{moves}}}}, "props": [{{"at": [x, y] pivot, "in": id of the part that holds it (optional), "back": true if behind, "draw": [shapes], moves...}}]}}]
}}
A shape is {{"path": "SVG path data", ...}} or {{"oval": [cx, cy, rx, ry], ...}} or {{"box": [x, y, width, height, radius], ...}} with "fill" and/or "line" + "wide". Path commands: M L H V C S Q A Z in both cases. Shapes later in a list are drawn on top. All shapes are in the same coordinates of the standing character, also inside parts that are attached to other parts and inside props.

MOVES
Channels: "turn" (degrees, positive is clockwise), "x", "y" (shift), "grow", "wide", "tall" (scale), "show" (0 to 1), "front" (0 behind the body, 1 in front). Each is a list of [time from 0 to 1 of the loop, value]. Movement between the frames is eased; add "even": true for constant speed (rotation, flow). "loop" and "late" (0 to 1) give a prop its own cycle and delay.
- The last value equals the first one, otherwise the loop jumps. A prop that leaves fades out with "show" first.
- An arm hangs down from its joint. To raise the right arm use a negative turn (-90 is forward, -150 is up), the left arm a positive one.
- "hero" moves the whole character: jumps with "y", squash and stretch with "tall" and "wide", leaning with "turn".
- Every action has three beats: wind-up in the opposite direction, fast action, settle with a small overshoot. Contact moments (a hit, a catch, a landing) squash the hero or the prop.
- Props stay within x from -60 to 60 and y from -70 to 4. Things that lie on the ground end at y = 0. A held thing uses "in" with the arm and is drawn around the end of the hand.
- Do not describe walking, sleeping, dancing, the ball or falling: the app does them.

EXAMPLE of the format only (one act instead of five; do not copy the character or its idea)
{sample}

BEFORE YOU ANSWER
Draw it in your mind and check as a strict art director, twice:
- Is the silhouette clear and charming? Would someone show it to a friend?
- Do all parts touch each other, is nothing floating, are the eyes inside the face?
- Does every hand reach the prop it uses? Do props sit on the ground instead of hanging in the air?
- Are there exactly five acts, each moving, each with its own idea and its own icon?
- Is it valid JSON: double quotes, no comments, no trailing commas, every "in" and every act part refers to an existing id?

NAME AND TEXT: "name", "note" and act names are in the language of the user's request, short, without emoji.
Do not draw existing characters from films, games, cartoons or brands: make an original one with the same mood.

ANSWER
Return only the finished JSON in one code block, from {{ to }}, with no text before or after it.
When I ask for changes later, send the whole JSON again, not a fragment."""


def pack(data):
    return json.dumps({k: v for k, v in data.items() if not k.startswith("_")}, ensure_ascii=False, separators=(",", ":"))


def tweak(data, wish):
    return (f"{TWEAK}. What to change, in the user's words:\n<<<\n{wish.strip()}\n>>>\nKeep everything else, including its idea and temper.\n\n"
            + rules("The same character as in the JSON at the end, with the change above.") + "\n\nCURRENT JSON\n" + pack(data))


def mend(words, faults):
    """Ответ не читается или некрасив: отдаём назад вместе с тем, что не так."""
    return (f"{MEND}. The app checked it and found: {faults}.\nFix exactly that and keep the rest.\n\n"
            + rules("The same character as in the JSON at the end, repaired.") + "\n\nCURRENT JSON\n" + words[:200_000])


def ours(words):
    return words.lstrip().startswith((START, TWEAK, MEND))
