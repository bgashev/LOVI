"""Задание для чужого ИИ: чтобы виджет пришёл сразу продуманным, а не с третьего раза.

Написано по-английски: модели точнее держат правила, а человека не тянет править готовое задание.
Пожелание человека вставляем его же словами, подписи внутри виджета остаются на его языке."""
from .shelf import SIZES

START, REMAKE, TWEAK, REAL = "You are a senior product designer", "Rebuild this widget to fit", "Revise this widget", "Rebuild this widget on real data"
CODE = "\n\nCURRENT CODE\n"
LOOK = {"glass": "frosted glass over the user's wallpaper. Keep the page background fully transparent, the app draws the glass itself. Text is {ink}",
        "black": "a solid {ground} tile without borders or shadows. Text is {ink}",
        "card": "a calm card coloured {hex_}. Text is {ink}"}


def words(idea, size, look="glass", dark=True, accent="#8A5CF6", card="#24211F"):
    w, h = SIZES[size]
    ink = "white #FFFFFF, secondary text is white at 68% opacity" if dark else "dark #26211C, secondary text is the same colour at 66% opacity"
    style = LOOK[look].format(ink=ink, ground="black" if dark else "white", hex_=card)
    small = h <= 160
    return f"""{START}, motion designer and front-end engineer. Build one desktop widget that people would want to keep on their desktop.

THE USER'S REQUEST (their own words, any language)
<<<
{idea.strip() or "[describe the widget here: what it shows and what can be pressed]"}
>>>
The request decides the idea, the character and the amount of motion. The rules below decide quality and safety. If the request asks for something animated, playful, unusual or creative, deliver exactly that at full strength: do not tone it down to a plain card with buttons. If it does not mention motion, stay calm but still polished.

CONCEPT FIRST (think silently, do not print it)
1. Name the one thing the user cares about in this widget.
2. Invent three different visual metaphors for it and pick the least obvious one that still reads in one second. Directions, not templates: a decision maker can be two halves that push each other until one wins, a spun coin or a ball settling into a slot; water can be a liquid level with a moving surface; a timer can be a shape that is slowly eaten away; weather can be a small sky that behaves like the real one.
3. The metaphor must work: its shape, position or movement shows the actual data or state. Decoration that carries no meaning is not a concept.
4. Swap test: if another topic could be dropped into the same layout and nothing would look wrong, the concept is too generic. Start again.
A row of grey boxes with a label and a button is a failed answer.

MOTION
- Give every state its own behaviour: entrance, idle, hover, press, working, result, empty, error. Changes of state are animated, never sudden swaps.
- One signature moment per widget: the main action or the main change of data. Build it in three beats: anticipation, action, settle. Total 600–1600 ms for a show moment, 120–260 ms for ordinary feedback.
- Use physical easing: springs, overshoot, inertia, small delays between parts (30–60 ms). No linear movement except for constant rotation or flow.
- If the user asked for a lively or animated widget, add a continuous idle motion that belongs to the metaphor (a wave, breathing, drifting, orbiting). It must be slow and pleasant to have in view all day.
- Something must react to the pointer when the widget is interactive: tilt, attraction, a highlight that follows, a surface that bends.
- Random outcomes use crypto.getRandomValues, and the animation always ends on the real result.
- Performance: animate only transform, opacity, clip-path, SVG path data or a single canvas. One shared requestAnimationFrame loop with delta time, capped at 60 fps, no layout reads inside it. Stop the loop when nothing moves and when document.hidden is true.
- With @media (prefers-reduced-motion: reduce) show the final state right away.

SIZE
The window is exactly {w}×{h} px. It is a small tile, not a web page. Everything fits without scrolling and without clipped letters.
Plan the layout for {w}×{h} first: 18 px padding, so {w - 36}×{h - 36} px inside. {"The height holds a caption, one large line and one small line, no more. Let the metaphor use the whole tile instead of adding rows." if small else "The height holds a caption and 4 to 5 lines, or one large figure with a caption."}

OTHER SIZES (important: the user can resize the tile)
The same file must look designed at 160×160, 330×160, 330×330, 670×160 and 670×330 px. Do not stretch empty space, change the composition:
- 160×160: only the main figure or word and one action, hide the rest.
- 330×160: main figure on the left, actions on the right, one caption line.
- 330×330: main figure twice as large and centred, actions under it, details below.
- 670×160: one row, main figure, details in the middle, actions on the right.
- 670×330: two columns, a very large main figure on the left, details and actions on the right.
Use @media by width and height (breakpoints at 240 and 500 px width, 240 px height) and clamp() with vw and vh for the large figure. The metaphor scales with the tile. Gaps between neighbours never exceed a quarter of the window.

TECHNICAL RULES (all mandatory)
1. One HTML file. CSS in <style>, JavaScript in <script>.
2. No external files: no libraries, CDNs, web fonts or linked images. fetch and XMLHttpRequest are blocked, data comes only through the method in LIVE DATA.
3. Draw pictures and icons with inline SVG, CSS or canvas.
4. CSS starts with: *{{box-sizing:border-box}} html,body{{margin:0;width:100%;height:100vh;overflow:hidden;background:transparent}}
5. Layout uses flex or grid with percentages and fr. No fixed pixel width on body.
6. Do not round the corners of the whole widget, the app does it. Effects may touch the edges, text may not.
7. localStorage, cookies, alert, prompt and new windows are unavailable. To remember a choice or a counter between launches: await lovi.save({{...}}), and at start const kept = await lovi.load() (null when nothing is saved).
8. Text is updated once a second or less often. Clean up timers you no longer need.
9. Every control works, has a visible keyboard focus and an aria-label. Input is edited inside the widget, with Enter to confirm and Esc to cancel. Never leave the user with an instruction and no way to follow it.

LIVE DATA (weather, rates, crypto and anything that changes by itself)
Never invent numbers and never use random placeholders: an honest "no data" is better. The app fetches real data:
const data = await lovi.get("https://…")   // a parsed object for JSON, otherwise a string; throws on failure
- Write full https addresses in the code: the app only allows hosts that are visible in the file. Use only services without keys or sign-up.
- City: https://geocoding-api.open-meteo.com/v1/search?name=Астана&count=1&language=ru → results[0].latitude, longitude, name
- Weather: https://api.open-meteo.com/v1/forecast?latitude=51.17&longitude=71.43&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day&daily=temperature_2m_max,temperature_2m_min&wind_speed_unit=ms&timezone=auto → current.temperature_2m, current.weather_code (WMO codes)
- Currency: https://open.er-api.com/v6/latest/USD → rates.KZT, rates.RUB, rates.EUR
- Crypto: https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd&include_24hr_change=true → bitcoin.usd
- While loading, show a calm placeholder. On failure keep the last real data (store it with lovi.save) and show the time it is valid for. With no data at all, say there is no connection and offer a retry button.
- Refresh every 15 minutes by itself, the refresh button asks for fresh data again. Let the user change the city or currency with a click and remember it.

STYLE
- Surface: {style}.
- Accent colour {accent}: for the one most important element and for the signature moment. Tints of it are allowed inside the metaphor. A lively request may add one or two supporting colours that fit it.
- Font: Inter, "SF Pro Text", "Segoe UI", system-ui, sans-serif. Weights 600 and 700, 800 for the large figure.
- Smallest text 12 px. The main figure or word is {"36–44" if small else "44–72"} px with font-variant-numeric: tabular-nums.
- Buttons are at least 36×36 px, radius is half the height. Inputs have no border, only a soft fill.
- Minimal means one idea, few words and precise spacing. It does not mean flat, static or boring.
- No emoji, no stock gradients, no glow for its own sake, no words like "widget" or "demo" inside.
- All visible text is in the language of the user's request, short and informal (in Russian use «ты»). Cut long lines with an ellipsis instead of wrapping.

BEFORE YOU ANSWER
Write a first version, then review it as a strict art director and fix what you find. Do this twice.
- Does it do what the request says, including the mood and the amount of motion?
- Would a person show it to a friend? If not, strengthen the metaphor, not the decoration.
- Are there invented or random numbers where real ones belong?
- Does the longest text and number fit in {w}×{h}? Are all five sizes well filled?
- Is it readable from arm's length? Does every control work, also when pressed quickly many times?
- What happens with empty data, with no connection, on the first launch?
- Are there external addresses other than those passed to lovi.get?

ANSWER
Return only the finished code in one block, from <!DOCTYPE html> to </html>, with no text before or after it.
When I ask for changes later, send the whole file again, not a fragment."""


def remake(code, size, now, look="glass", dark=True, accent="#8A5CF6", card="#24211F"):
    w, h = SIZES[size]
    head = f"{REMAKE} a {w}×{h} px window. It currently takes {now[0]}×{now[1]} px and does not fit the tile. Keep the main thing, the meaning, the data and the character of the motion, and drop the rest."
    return head + "\n\n" + words("The same as in the code below.", size, look, dark, accent, card) + CODE + code


def tweak(code, wish, size, look="glass", dark=True, accent="#8A5CF6", card="#24211F"):
    """Поправить готовый виджет словами."""
    return (f"{TWEAK}. What to change, in the user's words:\n<<<\n{wish.strip()}\n>>>\nKeep everything else as it is. If the change asks for more life, motion or creativity, you may rethink the concept, but keep the data and functions.\n\n"
            + words("The same as in the code below, with the change above.", size, look, dark, accent, card) + CODE + code)


def real(code, idea, size, look="glass", dark=True, accent="#8A5CF6", card="#24211F"):
    """Виджет показывает выдуманные числа: просим взять настоящие."""
    return (f"{REAL}: it invents its numbers now{' (request: ' + idea.strip() + ')' if idea.strip() else ''}. Take real ones through lovi.get as described below. Keep the appearance and the motion.\n\n"
            + words("The same as in the code below, but with real data.", size, look, dark, accent, card) + CODE + code)


def ours(text):
    """Это задание, которое мы сами положили в буфер, а не ответ ИИ."""
    return text.lstrip().startswith((START, REMAKE, TWEAK, REAL, "Ты опытный дизайнер интерфейсов", "Переделай этот виджет", "Поправь этот виджет"))
