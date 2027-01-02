# pib as a desktop app: the design system and UI prototype

A workspace for pib's window: `pkg/pibui` is the design system, `app` holds the targets that draw it
— a live prototype (`demo`), a nine-page gallery (`main`) and a still (`chat`). The demo's threads
are fake: no pib process, model answer or command run is behind them.

Written in [Blood](https://github.com/anomalyco/blood) with its `ui` package. `design.md` records the
tokens, components, motion vocabulary and limits that remain.

## What is in here

shadcn is three things: tokens as data, component source you own, and a gallery of every state.
Blood already has the components — `ui.kit` ships twenty-five files of them, with focus, hover and
screen reader annotations — but it has **no way to re-colour them**: every control takes
`ui.tokens.Theme`, an enum of two palettes whose colours are `const` tables. So the useful work is
in two places, and neither of them is a fork of Blood.

| Layer | Where | State |
|---|---|---|
| Tokens: one palette as a struct, two presets, one scale | `pkg/pibui/tokens.blood` | done |
| `Skin`: our palette as the value a control asks for | `pkg/pibui/skin.blood` | done |
| The app's own vocabulary: button, badge, card, text, tabs, segmented | `pkg/pibui/*.blood` | done |
| The kit's twenty-five files, one type swapped | `pkg/pibui/kit/` | done |
| 23 Hugeicons as polylines (MIT) | `pkg/pibui/icons.blood`, `tools/icons.py` | done |
| Effects: loader and shine, ported from the TUI | `pkg/pibui/fx.blood` | done |
| Gallery of every token and state, in both palettes | `app/main.blood` | done |
| A still of the window: sidebar, conversation, threads, composer | `app/chat.blood` | done |
| The live prototype: clicks, streaming, tabs, motion | `app/demo.blood` | done, scripted data |
| AI-native primitives mapped from beautifului.dev | `pkg/pibui/ai/` | done, render library |
| Rich text for the conversation | — | next |
| Real project data, persistence and a production runtime | — | next |

`design.md` is the system: tokens, every component, the motion vocabulary, the rules, and what is
still out of reach. `UPSTREAM.md` has the three-file patch that would let `ui.kit` take a palette, so
that the port could go back to being a dependency instead of a copy.

## Build and look

Needs Blood 0.0.28 (`~/.blood/toolchains/v0.0.28`), Xcode Command Line Tools on macOS.

```sh
cd desktop
export PATH="$HOME/.blood/toolchains/v0.0.28:$PATH"      # the compiler is not on PATH

blood build gallery.main  -o app/bin/gallery   # nine pages, both palettes
blood build demo.main     -o app/bin/pib       # the scripted live prototype
blood build chat.main     -o app/bin/chat      # the still of the window

./app/bin/pib                                  # clicks, scripted streaming, tabs
./app/bin/gallery                              # the component spec sheet
./app/bin/pib --headless-render out.png --frames 40      # no window, just the PNG
blood test                                     # the workspace tests
```

`blood pkg lock` once after changing a dependency; `package.lock` is in the workspace root.

## The palette is a value

That is the whole design, and it is what the gallery proves: the same `column` function draws
Black and Blood, side by side, with no branch on a theme anywhere but in `tone_palette`.

```blood
let p: pibui.Palette = pibui.tone_palette(.Blood)
pibui.button(mut v, "save", "Guardar", p, pibui.ButtonKind.Primary, pibui.Size.Md, Msg.Save)
```

A variant is a function that returns a `ui.Style` — the style is data, so there is no class
system to invent:

```blood
pub fn button_style(p: Palette, kind: ButtonKind, size: Size) -> ui.Style {
    let pair: (ui.Color, ui.Color) = match kind {
        .Primary => (p.accent, p.on_accent)
        .Ghost => (ui.Color.clear(), p.muted)
        …
    }
    ui.Style { pad: button_pad(size), radius: corners().md, bg: .Some(bg), … }
}
```

Hover and pressed are derived from the ground with `ui.Color.over_srgb`, so a new palette entry
moves every state of every control that uses it.

## What makes the window look composed

Five decisions, all visible in `app/chat.blood`:

1. **Two families, one scale.** Sans for prose and UI, mono only for commands, paths and code.
   Four sizes — 11.5 / 13 / 16 / 22 — and the only tracking in the app is on section labels.
2. **One measure.** Header, conversation and composer share a 560 pt column, so every line starts
   where the others do.
3. **A surface ladder, not a single plane.** `bg` window → `sunken` panels → `surface` cards →
   `raised` composer, each a step apart, with a hairline only where a surface changes.
4. **The accent is spent three times**: the mark, the selection, and the one action that needs you.
   Status is `ok` / `warn` / `muted`, and a dot changes colour *and* weight, never the brand red.
5. **What is old is quiet.** A finished change folds to two lines in `muted`; the turn you are
   reading is `text`. History never competes with now.

## The effects, ported from the terminal

pib's TUI already had the maths (`src/effects.blood`: `surge`, `beat`, `blood_ink`): a front that
travels along a place in the list, a calm wave under it, and a glint where the beat arrives. Here
the same three ideas are strokes instead of cells, so they work at any size and in any ink.
`pkg/pibui/fx.blood` holds them:

| Effect | What it is | Where |
|---|---|---|
| `loader` | nine cells lit by one light crossing on the diagonal, with the elapsed time beside it | a thread that works, and any group still running |
| `shine` | a band of light crossing a row, at that row's own tempo | the row of a working thread |

`lit(pos, at, width)` is the whole vocabulary: a squared falloff around a travelling point. The
heartbeat of the terminal (`surge`) is one pulse; the calm of the terminal (`blood_ink`) is the
same function with a wider, slower light. A background of veins was tried and taken out: under
text, the light has to be *behind* the ink or it reads as a stain.

Two of them are still out of reach on purpose: lighting **the text itself** (rather than the row
behind it) needs text measurement, which the view does not expose, and a **glow on a selection**
needs `v.rich_text`, which is the next thing to write.
