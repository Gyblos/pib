# `pibui.ai` — the AI-native primitives

`pibui` had the furniture of a desktop app (tokens, buttons, badges, tabs, the ported `ui.kit`). It did
not have the furniture of an *agent*: a loader that says something is happening, a reasoning trace, a
tool call, a plan you approve, a question only you can answer, a diff the agent proposes.

This package is that furniture. The map is [beautifului.dev](https://www.beautifului.dev/) — 27
primitives for AI-native interfaces — and the code is ours, in Blood, on our tokens. Nothing here is a
wrapper around a web component; every primitive is `ui.View` + `ui.Style` + `ui.canvas`, the same three
things the rest of `pibui` is made of.

## Rules

1. **One file per primitive**, `namespace pibui.ai;`, doc comment on top saying what it is for and what
   it refuses to do.
2. **Every component takes `p: pibui.Palette`** and is generic over `<Msg>`. No global theme, no
   colours outside the palette roles, no new greys.
3. **State comes from `pibui.ai.AiState`** (`status.blood`): ink, word and badge tone are read from
   there, never re-derived in a component.
4. **Motion is the vocabulary of `design.md`**: `motion.SWIFT` for the pointer, `motion.SNAP` for
   arrivals, `motion.SETTLE` for slow things. `animate`, `transition`, `fade_enter`, `fade_exit`,
   `hover_bg` and `pressed_opacity` live on `ui.Style`, never on `ui.Box`.
5. **Animation is a function of `now_ms`**, which the caller passes. No timers, no state inside the
   package.
6. **Keys are unique among siblings.** Prefix them with the component's own key (`"t${i}"` inside a
   row keyed `key`) and never reuse a key across two different nodes.
7. **Icons come from `pibui.Icon`** — the 23 Hugeicons strokes in `icons.blood`. If a primitive needs
   one that does not exist, add it to `tools/icons.py` and regenerate `icons.blood`.
8. **Text goes through `pibui.text`** (or a local style with the same shape). Numbers that change use
   `pibui.ai.stamp`, which is tabular and `faint`.

## The API you can rely on

```blood
pibui.text(mut v, key, s, ink, pt)                       // one ink, one size
pibui.icon(mut v, key, pibui.Icon.Tick, size, ink)       // strokes, any size
pibui.badge(mut v, key, label, p, pibui.BadgeTone.Ok, msg)
pibui.button(mut v, key, label, p, pibui.ButtonKind.Primary, pibui.Size.Md, msg)
pibui.card_style(p) -> ui.Style                          // surface + border + radius + pad
pibui.rule(mut v, key, p)                                // 1 pt hairline
pibui.over(base, toward, amount) -> ui.Color             // hover and pressed are derived with this
pibui.tint(p, c) -> ui.Color                             // a badge ground
pibui.space(n) = n * 4.0                                 // the only spacing number
pibui.corners()  // .sm 4, .md 6, .lg 10
pibui.sizes()    // .small 11.5, .body 13, .title 16, .display 22
pibui.lit(pos, at, width) -> f32                         // squared falloff around a travelling light

pibui.ai.AiState.ink(state, p) -> ui.Color               // Queued Running Done Failed Asking Expired
pibui.ai.AiState.words(state) -> str
pibui.ai.AiState.tone(state) -> pibui.BadgeTone
pibui.ai.state_dot(mut v, key, state, p, d, now_ms)      // ring while running, filled when done
pibui.ai.state_badge(mut v, key, state, p, msg)
pibui.ai.loading(mut v, key, p, kind, size, now_ms)      // .Churn .Dots .Orbit .Drive
pibui.ai.loading_row(mut v, key, p, kind, label, since_ms, now_ms, size)
pibui.ai.elapsed(since_ms, now_ms) -> str                // "0:07"
pibui.ai.stamp(mut v, key, s, p)                         // tabular, faint
pibui.ai.caret(mut v, key, p, now_ms, h)                 // the breathing block of a stream
```

`pibui.Icon`: `Search Folder Chat Sent ArrowUp ArrowLeft ChevronDown ChevronRight Tick Close Plus
Alert Info Moon Sun Command Branch Terminal Sparkles Copy Clip Stop Settings`.

Views and styles:

```blood
v.row(key, ui.Box { w: .Fill, h: .Hug, gap: 8.0, align: .Center, style: st }, |mut v| { ... })
v.col(key, ui.Box { ... }, |mut v| { ... })              // .col_ix(ix, box) when the key is an index
v.stack(key, ui.Box { ... }, |mut v| { ... })            // children painted on top of each other
v.rect(key, ui.Box { w: .Fixed { pt: 6.0 }, h: .Fixed { pt: 6.0 }, style: st })
v.spacer(key, .Fill, .Fixed { pt: 1.0 })                 // the push that right-aligns a row
v.on_click(msg)                                          // inside a row/col: the whole row is a target
v.button_styled(key, label, style_id, msg)               // a text button with your own style
let st: ui.StyleId = v.style(ui.Style { ... })
v.text(key, s, st)
v.canvas(key, ui.Size { w: w, h: h }, |mut c, _| { ... })
```

`ui.Box` defaults to `w: .Fill`: ask for `.Hug` on chips, badges and anything that must not stretch.
`ui.Sizing` is `.Fill`, `.Hug` or `.Fixed { pt: x }`.

`ui.Style` fields in use: `bg`, `hover_bg`, `pressed_bg`, `border`, `border_w`, `radius`, `pad`,
`color`, `font`, `opacity`, `animate`, `transition`, `fade_enter`, `fade_exit`, `enter_dy`,
`pressed_opacity`, `clip_children`, `gradient`.

`ui.Font { size_pt, face, explicit_face, line_height, letter_spacing }`; faces are `ui.FACE_REGULAR`,
`ui.FACE_MEDIUM`, `ui.FACE_SEMIBOLD`, `ui.FACE_BOLD`, `ui.FACE_MONO`, `ui.FACE_TABULAR_MONO`.
`ui.Insets.all(x)` and `ui.Insets.xy(h, v)`.

Canvas: `c.line(a, b, st)`, `c.arc(center, radius, a0_rad, a1_rad, st)`,
`c.ring(center, radius, a0, a1, level, st)`, `c.quad_bezier(p0, ctrl, p1, st)`,
`c.tri_solid(a, b, c, ink, flags)`. Points are `ui.canvas.Pt { x, y }`; a stroke is
`ui.canvas.StrokeStyle { ink, width, caps }` with `caps: ui.CAP_ROUND` for round ends. A dot is a very
short line with round caps and `width` equal to its diameter.

## The compiler is strict, and these are the shapes that pass

Verified against Blood 0.0.28 — read this before writing, it saves an hour:

- **Structs with `str` fields in arrays are fine for rendering.** This compiles:

  ```blood
  pub struct Step { pub label: str, pub state: AiState }
  pub fn rows<Msg>(mut v: ui.View<Msg>, items: [Step], p: pibui.Palette) {
      for i in 0..items.len() {
          pibui.text(mut v, "t${i}", items[i].label, p.text, 12.0)   // field straight into a call: ok
          pibui.ai.state_dot(mut v, "d${i}", items[i].state, p, 6.0, 0u64)
      }
  }
  ```

- **Array literals coerce to a borrowed slice parameter, not to a `move` one.** Take
  `items: [Step]`, never `move items: [Step]`, or your caller cannot pass `[...]` inline.
- **Returning a `str` you borrowed is refused** (`view_escapes`). `.clone()` it first, or do not
  return it. The same applies to returning a struct that holds borrowed strings.
- **`let mut` does not exist.** Locals are mutable: `let n: u64 = 0u64` then `n = n + 1u64`.
- **`@derive(Copy)` only on enums and on structs of numbers and enums**, not on structs holding
  `str`, slices or `ui.FieldChange`.
- **`is .Some(x)` does not bind.** Use `match`.
- **A `str` parameter that a callee keeps needs `move`** at the parameter, or `.clone()` at the call.
- **String interpolation works**: `"${n}"`, `"d${i}"`. Slicing works: `s[0..1]`. To zero-pad a number,
  offset it and slice: `let pad: u64 = 60u64 + s % 60u64` then `"${pad}"[1..3]`.
- **Accessors return owned values**, never slices of a `const`.
- `if` works as a statement and as an expression; `for i in 0..n { }` with `n: u64`.

## Building

```sh
cd desktop  # from the repository root
export PATH="$HOME/.blood/toolchains/v0.0.28:$PATH"     # the compiler is not on PATH
blood check                                             # the whole workspace
blood test                                              # 12 tests
```

The primitives are render-only: the app owns the state, events and runtime integration.
