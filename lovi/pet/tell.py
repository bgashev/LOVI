"""Задание для чужого ИИ: придумать и нарисовать персонажа деталями. По-английски, как и у виджетов."""
import json

START, TWEAK, MEND = "You are a character designer and animator", "Revise this desktop character", "Repair this desktop character"
REFINE = "Compare this desktop character with its original"
SIDE_BY_SIDE = ("The ORIGINAL reference next to your drawing as the app shows it.",
                "Fix every difference, then send the WHOLE JSON again in one code block.")
LOOK = ("You drew this character without seeing it. This picture is a real screenshot of your JSON. Judge it as a strict art director:",
        "1) Is it clear at once who this is, on the light and on the dark background? Is the face charming, is nothing covering the eyes or ears?",
        "2) Is anything floating, crooked, misplaced, cut off or too small? Do hands really hold the things they use?",
        "3) Does every activity read as its own little story in three frames? Make the unclear ones bolder: bigger props, wider movement.",
        "Fix the weakest places, keep what is good, and send the WHOLE JSON again in one code block, with no other text.")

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


FIGURE = {"name": "Уголёк", "note": "Смелый соня", "gait": "step", "figure": {"ears": "cat", "tail": "long", "face": "muzzle", "marks": ["belly", "socks"]},
          "colors": {"main": "#4A4E69", "light": "#F2E9E4", "dark": "#2B2D42", "accent": "#FFB703", "blush": "#F28482", "scarf": "#E63946"},
          "parts": [{"id": "scarf", "role": "extra", "in": "body", "at": [0, -17], "clean": True, "draw": [{"path": "M-9-18.500C-4-14.500 4-14.500 9-18.500L9.500-15C4-11-4-11-9.500-15Z", "fill": "scarf"}, {"path": "M4-14C6-11 6.500-8 6-5L9.500-5.500C10-9 9-13 7.500-15Z", "fill": "scarf"}]}]}


ACT = {"name": "Жарит зефир", "icon": "M4 20L15 9M14 6h5v5h-5z", "loop": 3.2, "mood": "happy", "look": [2, 0],
       "parts": {"armR": {"turn": [[0, -58], [0.2, -70], [0.45, -64], [0.7, -70], [0.78, -120], [0.9, -120], [1, -58]]}, "head": {"turn": [[0, 0], [0.7, 4], [0.8, -8], [0.9, -6], [1, 0]]}, "hero": {"tall": [[0, 1], [0.74, 0.95], [0.8, 1.05], [0.88, 1], [1, 1]]}},
       "props": [{"at": [13.5, -9], "in": "armR", "draw": [{"path": "M13.5-9L15 13", "line": "dark", "wide": 1.6}, {"box": [11, 11, 8, 7, 2.5], "fill": "blush"}]},
                 {"at": [40, 0], "loop": 0.5, "tall": [[0, 1], [0.5, 1.25], [1, 1]], "draw": [{"path": "M33 0C30-8 37-10 38-18C44-13 48-7 45 0Z", "fill": "accent"}]}]}


FREE = """FREE ART (the user switched off the app's own drawing style: likeness is everything)
- The user wants their exact object or character: the same silhouette, proportions, colours, details and drawing style as described or shown in the attached picture. Do not make it cuter, rounder, chubbier or simpler, do not give it a big head it does not have.
- Draw everything yourself in "parts". Never send "figure". The app adds no style, face or body shape of its own.
- REAL SKELETON, SEPARATE LAYERS (a program checks this and rejects the answer). You send the bones as separate parts, the app assembles them and bends the joints. Add at the top level "skeleton": "human" | "animal" (four legs) | "creature" (anything else that has limbs: a bird, a dragon, a monster) | "object" (a thing without limbs), and "view": "front" (facing the viewer, also three quarters) or "side" (profile, facing right).
- Part ids are fixed. "at" is the exact pivot of the joint:
  "body": the torso, down to the hips. "head": at = the neck. "tail": at = its root.
  "armL", "armR": the UPPER arm, at = the shoulder. "foreL", "foreR": forearm with the hand, at = the elbow.
  "legL", "legR": the thigh, at = the hip. "shinL", "shinR": lower leg with the foot, at = the knee.
  "animal": armL/armR + foreL/foreR are the two FRONT legs (at = shoulder, then the front knee), legL/legR + shinL/shinR the two HIND legs. From the side, L is the far leg (add "back": true) and R the near one.
  "L" is the one on the LEFT side of a front drawing, "R" on the right.
  "human" needs all of body, head and the eight arm and leg parts. "animal" the same plus "tail" if it has one. "creature" needs body, head, arms (wings are arms) and legs; forearms and shins are welcome. "object" needs only "body": everything else is tied to it with "in", the app never bends a thing.
- Draw in a neutral standing pose: arms straight down, slightly away from the body, legs straight with a small gap, even if the original poses differently. The app does the posing.
- JOINTS MUST NOT SHOW A HOLE: both pieces that meet at a joint end in a rounded cap centred on the joint, its radius half the width of the limb there, and they overlap by that cap. Shoulders and hips go under or over the torso the same way.
- Draw every layer WHOLE: from the joint to the fingertips or the sole of the shoe, including what is hidden behind the body, the hair or the clothes. Never crop, never leave a flat cut edge or a stub. Both legs end at y = 0 and are of equal length.
- Trousers and sleeves belong to the bone they cover: two separate legs even in a jumpsuit.
- Hair, hats, hands, shoes and held things are extra parts tied with "in" to the bone they move with. List every bone before the pieces tied to it.
- Only if the original truly has no such part, list the absent ids at the top level, for example "without": ["legL", "legR"]. Never use it for a part that exists or is merely hidden.
- In the acts move bones by these ids with "turn" only (the app ignores shifting and scaling a bone and limits every joint to its natural range): elbows and knees bend one way.
- Likeness first: before answering, compare your drawing with the original trait by trait (proportions, silhouette, hair, face, clothes, colours, marks) and redraw every part that differs.
- Use "eyes", "mouth", "cheeks" only if the app's simple ones match the original exactly (the app then blinks and changes mood). Otherwise leave them out and draw them as parts with "clean": true. A thing without a face gets no face.
- Add "free": true at the top level of the JSON.

"""


def adapt(text):
    """Те же технические правила без стиля LOVI: ни готовой фигуры, ни милых пропорций."""
    head, rest = text.split("READY FIGURE (", 1)
    rest = "DRAWING\n" + rest.split("\nDRAWING\n", 1)[1]
    keep = [line for line in (head + FREE + rest).split("\n")
            if not line.startswith(("- Style: flat, rounded", "- The app has six looks", "- If it is an animal, did you use", "- Eyes, mouth and cheeks are still drawn",
                                    "- Do not use the ready figure", "- Standing height 38"))]
    text = "\n".join(keep)
    return text.replace("DRAWING\n", "DRAWING\n- Standing height 38 to 50 units, centred on x = 0, the lowest point at y = 0. Keep the real proportions of the original. Outlines, shading and highlights are welcome when the original has them.\n", 1)


def seen(idea, views):
    """Слова человека, а с референсом — ещё и где искать оригинал."""
    idea = idea.strip()
    if not views:
        return idea
    many = f" It shows {views} views of the same one, labelled REFERENCE 1 to {views}: combine them into one character." if views > 1 else ""
    return (f"{idea or 'Exactly the character in the attached picture.'}\n"
            f"The original is the picture attached to this message.{many}\n"
            'If no picture is attached to this message, do not invent anything: reply only with {"no_picture": true}.')


def rules(idea, free=False, views=0):
    idea = seen(idea, views)
    act = json.dumps(ACT, ensure_ascii=False, separators=(",", ":"))
    figure = json.dumps(FIGURE, ensure_ascii=False, separators=(",", ":"))
    sample = json.dumps(SAMPLE, ensure_ascii=False, separators=(",", ":"))
    text = f"""{START}. Invent one small character that lives on the user's desktop: it walks along the taskbar and icons, sits, sleeps, dances, plays with a ball, jumps down with a parachute and has five activities of its own. You answer with data (JSON), not code. The app draws and animates it.

OUTPUT CONTRACT (read first: a program reads your answer, not a person)
Your whole reply is ONE code block holding ONE complete JSON object, from {{ to }}.
- Do not generate, draw or attach any images, sketches, previews, SVG files or HTML. Do not use an image tool, a canvas or document editor: describing the character in JSON is the drawing.
- No greeting, no plan, no explanation, before or after the block. Never split the JSON into parts.

THE USER'S REQUEST (their own words, any language)
<<<
{idea.strip() or "[describe the character here: who it is and what it is like]"}
>>>

REFERENCE PHOTOS (obligatory)
- If one or more pictures are attached to this message, they are THE original. You must build the character or object from them: look at every picture before writing anything, and take from them the silhouette, proportions, colours, materials and details.
- Never ignore an attached picture and never invent a different design instead. The text of the request only adds to the picture or changes what it says to change.
- Several pictures show the same original from different sides: combine them.
- A photo of a real object, pet or person becomes a drawn version of exactly that one, recognisable to its owner.
- Before you answer, compare your drawing with each picture trait by trait and fix what differs.

LIKENESS (the most important rule when the request describes a particular character, or a picture of it is attached to this message)
The user wants exactly THEIR character, not something roughly like it.
- First list (silently) every trait they gave or the picture shows: proportions, silhouette, hair, colours, clothes, accessories, marks, what it holds, what is different on the left and on the right. Every one of them must be visible in your drawing, in the same place.
- With a picture of their own character or drawing: follow it closely, with the same head-to-body proportions and silhouette and the colours picked from it as hex. The picture wins over the cuteness and simplicity rules below.
- Use as many shapes as likeness needs: up to 40 parts, up to 24 colours, about 150 shapes is fine. Never drop a trait to make the drawing simpler. No shape smaller than 1.5 units.
- Eyes, mouth and cheeks are still drawn by the app: match their place, size and colour, and add what is special around them (a scar, a mask, a ring, brows) as parts with "clean": true.
- Do not use the ready figure below if it cannot carry the described look: draw freely.

OBJECTS (when the request is a thing, not a living creature: a drink can, a cup, a gadget, a car, food, a tool, furniture)
- Draw THAT thing, so it is named correctly at first glance. It stays an object: no animal ears, no tail, no big head, never use "figure". The cuteness rules below do not apply to its shape.
- Start from the real silhouette and the real height-to-width ratio (a tall slim can is about 2.4 times taller than wide, so about 48 high and 20 wide). Do not squash it into a ball.
- Then the parts that make it that thing: for a can the narrower neck, the metal lid with its rim and pull tab, the bottom rim, the label area, a vertical highlight. The same way for any other object.
- Colours exactly as asked. A white object stays white: give it a thin grey contour and a soft shade on one side, so it reads on a light wallpaper.
- A face only if the request asks for one; small legs and arms only if they do not break the silhouette. Without legs use "gait": "hop" or "glide".
- The activities are what this object can do (fizz, open with a pop, tip over and roll, shake, sparkle), with "hero" moves and props.
- Never copy a brand logo or brand lettering: keep the shape, colours and layout and put a simple mark of your own where the logo would be.

CONCEPT FIRST (think silently, do not print it)
1. Who is this, in one sentence? Give it a clear temper: that temper decides the pose, the face and every activity.
2. Find a silhouette that is recognisable when filled with one flat colour. One bold feature (horns, a huge hat, a long neck, a missing side) beats ten small details when you invent the character yourself; for a described one LIKENESS wins.
3. The five activities must belong to this character only. Swap test: if another character could do the same thing and nothing would look wrong, invent another one. Each is a tiny story with a beginning, an action and a result, not just wobbling. At least four of the five use props, and at least one is funny or unexpected.
4. The user may ask for something abstract (a shape, a planet, a blot). Then skip eyes, mouth and legs and let movement carry the character.

READY FIGURE (use it for every animal, beast or furry creature: fox, cat, dog, bear, panda, rabbit, mouse, dragon, penguin, owl and so on)
Drawing an animal by numbers without seeing it almost always ends in an ugly one: bulging eyes, a crooked muzzle, stick legs. So the app has a charming hand-drawn figure: a big head, large eyes set low and wide, a tiny nose, short paws, a living face. You choose and colour it, then add what makes this character unique.
"figure": {{"ears": "fox" | "cat" | "bear" | "bunny" | "dog" (floppy) | "mouse" | "horns" | "none", "tail": "fluffy" (huge, foxlike) | "long" | "puff" | "short" | "dragon" | "none", "face": "mask" (fox, red panda: light cheeks with tufts) | "muzzle" | "patches" (panda, raccoon) | "beak" (penguin, owl, chick) | "plain", "marks": any of "belly", "socks", "stripes", "spots", "brow"}}
With "figure" set these colours: "main" (fur, saturated and warm, not dirty), "light" (cheeks, belly, tail tip), "dark" (paws, stripes, inner ear), "accent", optional "blush" and "ink". Do NOT send legs, eyes, mouth or cheeks. The figure already has the parts body, head, face, nose, earL, earR, armL, armR, tail: move them in acts, never redraw them.
Reference points of the figure: top of the head y = -46, ears up to y = -57 (the bunny's up to -76), eyes at (±7.6, -28.8), nose (0, -24.5), chin y = -16, neck y = -18, hands at (±13.5, -9), belly (0, -10), the big tail reaches x = -34.
THE ANIMAL MUST BE RECOGNISED AT A GLANCE. When the request names one, "ears", "tail" and "face" must be exactly that animal: a rabbit or hare is "bunny" + "puff" + "muzzle", a panda is "bear" + "short" + "patches", a raccoon is "bear" + "fluffy" + "patches". Never swap the species. Its ears are its signature: nothing may cover them. Colour the fur the way that animal is in life (a rabbit: cream, white with a warm shade, soft grey or light brown; a bear: brown), brightened a little; pink, blue or green fur only if the user asks. The bold colour goes to the things it wears.
In "parts" add 1 to 4 things of your own that tell who this is: a small hat that sits BETWEEN the ears ("in": "head", at most 18 wide, bottom at y = -42; one with "ears": "none" may be up to 34 wide), glasses, a scarf ("in": "body", y about -17), a backpack ("back": true), a flower behind the ear. They must not cover the eyes.
Example of the beginning of such an answer (acts are still required): {figure}
Example of an activity for this figure (the hand is at (13.5, -9), so the thing it holds is drawn there and tied with "in"): {act}
Draw freely, without "figure", only what is not an animal: a teapot, a ghost, a robot, a planet, a person, a blot.

CUTENESS (unless the user asks for scary or grumpy)
- Childlike proportions: the head is about 60% of the height, the body is small, limbs are short and thick.
- Eyes: large, dark, on one line slightly BELOW the middle of the head, at least 13 units apart, fully inside the head, without eyeballs ("white"). Face the viewer, never a side profile with a long snout.
- Round shapes everywhere, a small nose, a small smile, soft blush right under the outer corners of the eyes.
- Two or three clean warm colours. No stray lines, freckles or stripes without a reason.

DRAWING
- Coordinates: (0,0) is the ground between the feet, x grows to the right, y grows DOWN, so everything above the ground has a negative y. The character faces right.
- Standing height 38 to 50 units, width 28 to 44, centred on x = 0. The lowest point touches y = 0 (legs do that for you, then the body starts at about y = -4).
- It is shown 60 to 110 pixels tall. No detail smaller than 1.5 units, no lines thinner than 1.2.
- Style: flat, rounded, soft vector shapes, 2 to 4 main colours plus one accent, one darker tone of the main colour for depth. No outlines around the whole figure, no gradients, no text.
- It must read on both a light and a dark wallpaper: no body that is almost white or almost black without a contrasting part.
- 6 to 16 parts for a simple character, up to 40 when likeness needs it. Build shapes from curves (C, Q, A), not from polygons with sharp accidental corners.
- The app has six looks (flat, comic, pixel, knitted, paper, pencil) and shades the parts itself, so do not draw light and shadow.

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
Silently (print nothing of this) draw it in your mind and check as a strict art director, twice:
- Is the silhouette clear and charming? Would someone show it to a friend?
- If a particular character was described or shown: go through the list of traits one by one. Is each of them really drawn, in the right colour and place?
- If it is an animal, did you use "figure" with the ears, tail and face of exactly that animal? Would a child name it correctly in one second? Do your own things sit exactly on its reference points?
- Do all parts touch each other, is nothing floating, are the eyes inside the face?
- Does every hand reach the prop it uses? Do props sit on the ground instead of hanging in the air?
- Go through each act frame by frame at 0, 0.25, 0.5, 0.75 of the loop: where exactly is the hand after its turn, and is the prop there? Movements are large enough to notice at 80 pixels: at least 25 degrees or 5 units.
- Are there exactly five acts, each moving, each with its own idea and its own icon?
- Is it valid JSON: double quotes, no comments, no trailing commas?
- Is every "in" and every key in an act's "parts" the exact "id" of a part that exists (or "hero")? "role" is not an id: if a part has "id": "face" and "role": "head", write "face". Simplest: give the head "id": "head".

NAME AND TEXT: "name", "note" and act names are in the language of the user's request, short, without emoji.
Do not draw existing characters from films, games, cartoons or brands: make an original one with the same mood.

ANSWER
Exactly one code block that starts with ```json and holds the whole object from {{ to }}. No images, no second block, no words around it. If it would be too long, make the activities and props simpler first, keep the look of the character, and never cut the JSON.
If I later send a picture titled "HOW IT LOOKS IN THE APP", it is a screenshot of your work: look at it carefully, fix what is weak and send the whole JSON again.
When I ask for changes later, send the whole JSON again, not a fragment."""
    return adapt(text) if free else text


def pack(data):
    data = {k: v for k, v in data.items() if not k.startswith("_")}
    if data.get("figure"):                          # готовую фигуру программа дорисует сама: ИИ видит только своё
        from .figure import IDS
        data = {k: v for k, v in data.items() if k not in ("legs", "eyes", "mouth", "cheeks")}
        data["parts"] = [p for p in data["parts"] if p["id"] not in IDS]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def tweak(data, wish):
    return (f"{TWEAK}. What to change, in the user's words:\n<<<\n{wish.strip()}\n>>>\nKeep everything else, including its idea and temper.\n\n"
            + rules("The same character as in the JSON at the end, with the change above.", bool(data.get("free"))) + "\n\nCURRENT JSON\n" + pack(data))


def mend(words, faults, free=False):
    """Ответ не читается или некрасив: отдаём назад вместе с тем, что не так."""
    return (f"{MEND}. The app checked it and found: {faults}.\nFix exactly that and keep the rest.\n\n"
            + rules("The same character as in the JSON at the end, repaired.", free) + "\n\nCURRENT JSON\n" + words[:200_000])


def refine(data):
    """Доводка: рядом с задачей идёт лист «оригинал и что получилось»."""
    return (f"{REFINE}. The attached picture shows the ORIGINAL reference next to how your JSON looks in the app.\n"
            "Compare them trait by trait: silhouette, proportions, head, hair, face, neck, clothes, arms, hands, legs, shoes, colours.\n"
            "Fix every difference so that the drawing matches the original. Keep the separate whole layers head, body, armL, armR, legL, legR.\n\n"
            + rules("The same character as in the JSON at the end, made to match the reference.", True) + "\n\nCURRENT JSON\n" + pack(data))


def ours(words):
    return words.lstrip().startswith((START, TWEAK, MEND, REFINE))
