"""Задание для чужого ИИ: чтобы виджет пришёл сразу продуманным, а не с третьего раза.

Написано по-английски: модели точнее держат правила, а человека не тянет править готовое задание.
Пожелание человека вставляем его же словами, подписи внутри виджета остаются на его языке."""
from .shelf import SIZES

START, REMAKE, TWEAK, REAL = "You are a senior product designer", "Rebuild this widget to fit", "Revise this widget", "Rebuild this widget on real data"
LOOKS = ("You built this widget without seeing it. This picture is a real screenshot of your code in all sizes. Judge it as a strict art director:",
         "1) Is the main figure the first thing you see in each size? Is any text cut, pale, too small, touching the edge or lying on something?",
         "2) Is there an empty quarter, a crooked margin, two left edges instead of one? Do the big sizes really show more than the small ones?",
         "3) Does the idea read in one second, or is it just a card with text? Then make the metaphor bolder and larger.",
         "Fix the weakest places, keep what is good, and send the WHOLE file again in one code block, with no other text.")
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

OUTPUT CONTRACT (read first: a program reads your answer, not a person)
Your whole reply is ONE code block holding ONE complete HTML file: it starts with <!DOCTYPE html> and ends with </html>. CSS and JavaScript are inside that same file.
- Never split it into separate HTML, CSS and JS blocks or files. A stylesheet or a script sent on its own is rejected.
- Do not generate, draw or attach any images, mockups, previews or vector files. Do not use an image tool, a canvas or document editor, or a preview mode: write the code as plain text in the chat.
- No greeting, no plan, no explanation, no list of features, before or after the block.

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
Plan the layout for {w}×{h} first: 16 px padding, so {w - 32}×{h - 32} px inside. {"The height holds a caption, one large line and one small line, no more. Let the metaphor use the whole tile instead of adding rows." if small else "The height holds a caption and 4 to 5 lines, or one large figure with a caption."}

FIVE COMPOSITIONS IN ONE FILE (this is what separates a good widget from a bad one)
The user resizes the tile and the wallpaper stays the same. Do not scale one layout: design five. The app sets <html data-size="S|M|L|T|X"> before the first paint and on every resize, so write the layouts as html[data-size="M"] .stage {{ grid-template: … }}:
- S 160×160: the metaphor fills the tile, the main figure sits on it, one caption. The action is a press on the whole tile.
- M 330×160: two zones. The figure with its caption takes 60% on the left, the metaphor bleeds to the right edge. At most one supporting line.
- L 330×330: the metaphor is the upper half or the background, the figure is twice as large as in M, below it 2–4 supporting facts or a small chart.
- T 670×160: three zones in one row: figure, timeline or chart in the middle, facts or actions on the right.
- X 670×330: a hero on the left (45%), a richer second layer on the right: forecast, history, a list. New information, not the same three words with more air.
Every larger size shows MORE USEFUL CONTENT, and no size has an empty quarter. The larger sizes need data that the small ones hide: fetch it all once, show what fits.
- Build with CSS grid and named areas. Children that hold text get min-width: 0. Sizes come from clamp(), vw, vh and vmin.
- Names, cities and statuses are shown in full: place them on their own line with the full width available. Two texts never compete for one line unless both fit with the longest realistic value. Test with «Петропавловск-Камчатский», «переменная облачность», «−38°», «1 250 000 ₽».
- Prefer a short natural wording to a cut one: «облачно» instead of «переменная обла…».
- Mark everything that can disappear with data-drop="1", "2" or "3" (3 goes first). When a text does not fit, the app shrinks it slightly and then hides these elements. The main figure never has data-drop.
- Controls are quieter than content. A refresh or settings control is a 28–32 px icon without a frame in a corner, visible on hover or focus. It must never be the largest or brightest shape in the tile.
- Align to one optical grid: the same left edge for the caption, the figure and the supporting line, and equal margins on all sides.

FLEXIBILITY
- Everything the user may want to change is changed inside the widget by pressing it: city, currency, goal, date, units, title. The value turns into an input in place, Enter confirms, Esc cancels, the choice is kept with lovi.save.
- Accept what people really type: any letter case, a comma or a dot, spaces inside numbers. A wrong city gives a short answer in place and keeps the old one.
- Pressing the main figure switches to the next useful view of the same data where that makes sense (today → week, sum → rate).
- Colours come from CSS variables on :root: --ink, --soft, --accent, --ground. No other place holds a raw colour of the text or the background.

MECHANICS THAT WORK HERE (copy the way it is done, not the look; the layout and the concept are yours)
```
<body><main class="stage"><canvas id="art" aria-hidden="true"></canvas><p class="cap">…</p><button class="main" aria-label="…">…</button><p class="more" data-drop="2">…</p></main>
<style>.stage{{position:relative;width:100%;height:100%;padding:16px;display:grid;gap:4px 12px;color:var(--ink)}} #art{{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}} .stage>*{{min-width:0}}
html[data-size="S"] .stage{{grid-template:"cap" auto "main" 1fr/1fr}} html[data-size="X"] .stage{{grid-template:"cap more" auto "main more" 1fr/45% 1fr}} /* and M, L, T */</style>
<script>
const spring=(x=0,k=170,c=18)=>({{x,to:x,v:0,step(dt){{this.v+=((this.to-this.x)*k-this.v*c)*dt;this.x+=this.v*dt;return Math.abs(this.v)+Math.abs(this.to-this.x)>.002}}}});
let last=0,on=false;const wake=()=>{{if(!on&&!document.hidden){{on=true;last=0;requestAnimationFrame(loop)}}}};
function loop(t){{const dt=last?Math.min(.033,(t-last)/1000):.016;last=t;if(draw(dt)&&!document.hidden)requestAnimationFrame(loop);else on=false}} // draw returns true while something moves
new ResizeObserver(()=>{{const d=devicePixelRatio||1,b=art.getBoundingClientRect();art.width=b.width*d;art.height=b.height*d;wake()}}).observe(art);
document.addEventListener("visibilitychange",wake);
(async()=>{{state=await lovi.load()||state;render();try{{await refresh()}}catch(e){{offline()}}}})();
</script>
```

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
The cities, countries and currencies below only show the format: take the real ones from the request. When it names none, let the user type the city or currency on the first launch instead of guessing.
- City: https://geocoding-api.open-meteo.com/v1/search?name=Paris&count=1&language=ru → results[0].latitude, longitude, name
- Weather: https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day&daily=temperature_2m_max,temperature_2m_min&wind_speed_unit=ms&timezone=auto → current.temperature_2m, current.weather_code (WMO codes)
- Hours and days ahead for the large sizes: add &hourly=temperature_2m,weather_code,precipitation_probability&forecast_days=7 and read hourly.time, daily.time
- Air: https://air-quality-api.open-meteo.com/v1/air-quality?latitude=48.85&longitude=2.35&current=european_aqi,pm2_5
- Sunrise and sunset: daily=sunrise,sunset in the weather request. Public holidays: https://date.nager.at/api/v3/PublicHolidays/2026/FR
- Time in another city needs no network: new Intl.DateTimeFormat("ru", {{timeZone: "Europe/Paris", timeStyle: "short"}})
- Currency: https://open.er-api.com/v6/latest/USD → rates.EUR, rates.RUB, rates.GBP
- Crypto: https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd&include_24hr_change=true → bitcoin.usd
- While loading, show a calm placeholder. On failure keep the last real data (store it with lovi.save) and show the time it is valid for. With no data at all, say there is no connection and offer a retry button.
- Refresh every 15 minutes by itself, the refresh button asks for fresh data again. Let the user change the city or currency with a click and remember it.

STYLE
- Surface: {style}.
- Accent colour {accent}: for the one most important element and for the signature moment. Tints of it are allowed inside the metaphor. A lively request may add one or two supporting colours that fit it.
- Font: Inter, "SF Pro Text", "Segoe UI", system-ui, sans-serif. Weights 600 and 700, 800 for the large figure.
- Smallest text 12 px. The main figure or word is {"36–44" if small else "44–72"} px with font-variant-numeric: tabular-nums.
- Buttons that carry words are at least 36 px high, radius is half the height. Inputs have no border, only a soft fill.
- Minimal means one idea, few words and precise spacing. It does not mean flat, static or boring.
- No emoji, no stock gradients, no glow for its own sake, no words like "widget" or "demo" inside.
- All visible text is in the language of the user's request, short and informal (in Russian use «ты»). Write captions in sentence case: capitals with letter spacing take a third more room.

BEFORE YOU ANSWER
Silently (do not print drafts or notes) write a first version, then review it as a strict art director and fix what you find. Do this twice.
- Does it do what the request says, including the mood and the amount of motion?
- Would a person show it to a friend? If not, strengthen the metaphor, not the decoration.
- Are there invented or random numbers where real ones belong?
- Walk through S, M, L, T and X one by one: is every tile filled, is any text cut, does anything touch the edge, is the figure the first thing seen?
- Compare L with M and X with T: what new content did the user get for the extra space?
- Is it readable from arm's length? Does every control work, also when pressed quickly many times?
- What happens with empty data, with no connection, on the first launch?
- Are there external addresses other than those passed to lovi.get?

ANSWER (check the shape once more before sending)
Exactly one code block that starts with ```html, then <!DOCTYPE html> … </html> with <style> and <script> inside. Nothing else: no images, no second block, no words around it. If the reply would be too long, make the code shorter, never cut it or split it.
If I later send a picture titled "HOW IT LOOKS IN THE APP", it is a screenshot of your work: look at it carefully, fix what is weak and send the whole file again.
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


def troubles(cut):
    """Что линейка нашла обрезанным: готовое пожелание для правки. cut: {размер: [тексты]}."""
    rows = [f"- {size} ({SIZES[size][0]}×{SIZES[size][1]} px): " + ", ".join(f"«{t}»" for t in found) for size, found in cut.items()]
    return ("I measured the widget in every size, and these texts are cut off:\n" + "\n".join(rows)
            + "\nRecompose these sizes so that every text is shown in full: give it its own line, shorten the wording or hide something secondary. Do not simply reduce the font. Keep the other sizes as they are.")


def ours(text):
    """Это задание, которое мы сами положили в буфер, а не ответ ИИ."""
    return text.lstrip().startswith((START, REMAKE, TWEAK, REAL, "Ты опытный дизайнер интерфейсов", "Переделай этот виджет", "Поправь этот виджет"))
