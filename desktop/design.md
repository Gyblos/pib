# pibui — the design system

Twelve components of our own, the whole of `ui.kit` underneath — twenty-five files, one hundred public
functions — two palettes, one rule: **a component takes a `Palette` and returns or draws with `ui`
primitives.** There is no global theme to override and no class system; a theme is a value, so two
palettes can be on the same screen (`app/main.blood` draws both, side by side).

It is deliberately the shape of shadcn: the code is in the repo, you read it, you change it. What it
is *not* is a fork: everything sits on `ui`, Blood's own toolkit, and takes `ui.Style`, `ui.View` and
`ui.canvas` as they are.

```
pkg/pibui/
  tokens.blood      palette, scale, the bridge to ui.Theme
  skin.blood        Skin: our palette as what a ported control asks for
  button.blood      ButtonKind, Size, button, button_style
  badge.blood       BadgeTone, badge, badge_style
  card.blood        card_style
  text.blood        text, ink_style
  tabs.blood        tabs, tab_style
  segmented.blood   segmented
  icon.blood        icon (draws the strokes of icons.blood)
  icons.blood       generated: 23 Hugeicons as polylines (MIT)
  primitives.blood  swatch, rule
  fx.blood          lit, loader, shine
  kit/              ui.kit, ported: 25 files, namespace pibui.kit
  tokens_tests.blood
```

## Tokens

### Palette

Eighteen roles. Not colours: *jobs*. A colour that is not in this list does not belong in a view.

| Role | What it is for |
|---|---|
| `bg` | the window |
| `sunken` | a panel below the window: the sidebar, the thread rail |
| `surface` | a card: your message, a tool group, a modal |
| `raised` | something you act on: the composer, the active project, a hovered row |
| `overlay` | one step above `raised`: hover, popovers |
| `border` | a hairline where two surfaces meet |
| `subtle` | a second line, a swatch outline |
| `text` | prose and labels |
| `muted` | supporting text: a step, a timestamp's neighbour |
| `faint` | metadata: paths, costs, hints |
| `accent` | the brand red. **Once per view.** |
| `on_accent` | ink that sits on `accent` |
| `ok` / `warn` / `danger` | the state of a run |
| `link` | a link, a reference |
| `selection` | behind selected text |
| `code` | the ground of code and of tool output |

| | Black | Blood |
|---|---|---|
| `bg` | `#0c0c0d` | `#140e10` |
| `sunken` | `#08080a` | `#0f0a0c` |
| `surface` | `#131315` | `#1c1316` |
| `raised` | `#1b1b1e` | `#251a1e` |
| `border` | `#2e2e34` | `#452b34` |
| `text` | `#e4e4e6` | `#e9dcd9` |
| `muted` | `#9c9ca2` | `#a8969c` |
| `faint` | `#75757c` | `#6e5a64` |
| `accent` | `#dc1f3a` | `#ff4258` |

`tone_palette(.Black)` and `tone_palette(.Blood)`. `tone_other` flips one into the other.

### Scale

- `space(n)` = `n * 4` points. There is no other spacing number in the app.
- `corners()` — `sm` 4, `md` 6, `lg` 10.
- `sizes()` — `small` 11.5, `body` 13, `title` 16, `display` 22.

Two families: the sans of the system for prose and UI, `ui.FACE_MONO` for commands, paths and code.
`ui.FACE_TABULAR_MONO` for every number that can change (cost, elapsed, counts).

### Derived, never authored

`over(base, toward, amount)` and `tint(p, c)`. Hover and pressed are `over` of the ground and its
ink — that is why a new palette entry moves every state of every control without touching one.

## Components

Every draw function takes `mut v`, a `key`, a `Palette`, and `move msg: Msg` where it acts.

### Button — `button.blood`

```blood
pub fn button<Msg>(mut v, key, label, p, kind: ButtonKind, size: Size, move msg: Msg)
pub fn button_style(p, kind, size) -> ui.Style
```

| Kind | Ground | Ink | Use |
|---|---|---|---|
| `Primary` | `accent` | `on_accent` | the one action of the view |
| `Secondary` | `raised` | `text` | the alternative |
| `Ghost` | none | `muted` | an action that should not look like one |
| `Danger` | `danger` | `bg` | loses data |

`Size` is `Sm` (10×5 pad, 11.5 pt) or `Md` (14×8, 13 pt). States: hover and pressed come from
`over`, at 0.10 and 0.20; the press also drops opacity to 0.88. There is no disabled state yet.

### Badge — `badge.blood`

```blood
pub fn badge<Msg>(mut v, key, label, p, tone: BadgeTone, move msg: Msg)
```

`Neutral`, `Accent`, `Ok`, `Warn`, `Danger`. Ground is `tint(p, ink)`. Three words or fewer; if it
needs a sentence it is a `card`, not a badge.

### Card — `card.blood`

```blood
pub fn card_style(p) -> ui.Style
```

`surface` ground, 1 pt `border`, radius `lg`, pad `space(4)` = 16. A card is for **what you said**
or for a group that belongs together (tools). The agent's prose is never in a card: it sits on `bg`.

### Text — `text.blood`

```blood
pub fn text<Msg>(mut v, key, s, ink: ui.Color, pt: f32)
pub fn ink_style(ink, pt) -> ui.Style
```

One ink, one size, no wrapping control: the container sets the measure. Prose uses 1.55 line
height (`prose(pt)` in the app); rows use the host line box.

### Tabs — `tabs.blood`

```blood
pub fn tabs<Msg>(mut v, key, p, labels: [str], active: u64, pick: |u64| -> Msg)
```

The open one takes `raised` and `text`; the rest are clear and `muted`. Keyed by index, so two tabs
with the same label stay two targets.

### Segmented — `segmented.blood`

```blood
pub fn segmented<Msg>(mut v, key, p, labels: [str], active: u64, width: f32, pick: |u64| -> Msg)
```

Equal widths. The plate **slides**: a spacer before it changes width and the row is `animate: true`,
so FLIP springs the difference. This is the honest way to move a control in `ui` — you do not
animate the plate, you assert a new layout and let the engine spring it.

### Icon — `icon.blood` + `icons.blood`

```blood
pub fn icon<Msg>(mut v, key, i: Icon, size: f32, ink: ui.Color)
```

Strokes from Hugeicons (MIT), flattened to polylines in a 24×24 box: no font, no atlas, no bitmap,
sharp at any size, in any ink. Stroke is `1.5 * size / 24`. Add an icon by adding a pair to
`ICONS` in `tools/icons.py` and regenerating; 23 today.

Sizes in use: 11–13 in a chip or a row, 14–15 in a button or a back arrow, 16+ in the gallery.

### Trimmings — `primitives.blood`

`swatch` (a colour sample with its own hairline) and `rule` (1 pt `border`).

### Effects — `fx.blood`

```blood
pub fn lit(pos, at, width) -> f32      // squared falloff around a travelling point
pub fn loader<Msg>(mut v, key, p, cell: f32, now_ms: u64)
pub fn shine<Msg>(mut v, key, p, width: f32, phase_ms: u64, heat: f32)
```

`loader` is nine cells lit by one light crossing on the diagonal — an agent at work. `shine` is a
band of light crossing a row, at that row's own `phase_ms` so rows never pulse together. Both come
from pib's terminal (`src/effects.blood`), where the same idea is drawn cell by cell.

A background of veins was tried and removed: under text, a light has to be *behind* the ink or it
reads as a stain.

## The kit — `kit/`

Twelve components is not a system, it is a mood. A desktop app needs the boring half too: a switch
that remembers, a slider that snaps, a toast queue with a clock, a menu with typeahead, a dialog that
traps focus. `ui.kit` had all of it and could not take our palette: every function asked for
`ui.tokens.Theme`, an enum of two palettes whose colours live in `const` tables. Dark or light, and
nothing else.

So the twenty-five files are copied verbatim into `pkg/pibui/kit` and one type is swapped:

```blood
// ui.kit                          // pibui.kit
theme: ui.tokens.Theme               theme: pibui.Skin
t.accent                             kit_theme(theme).accent
theme is .Dark                       theme.dark
```

`Skin` (`skin.blood`) is that type: the seven roles `ui.Theme` has, plus `info` / `ok` / `warn` /
`danger` for `FeedbackTone`, plus `dark: bool` for the places the kit picks a scrim strength or a
thumb ink from it. `Palette.skin()` is the only mapping, and it says `dark: true` because both of our
palettes are.

```
kit/accordion  avatar  badge  button  card  checkbox  controls  dialog  divider  drawer
    feedback   menu    popover progress radio rolling_number segments_choice select
    skeleton   slider  surface switch tabs toast tooltip
```

What it buys, in the order you reach for it:

| Need | Use |
|---|---|
| a form | `checkbox`, `radio_group`, `switch`, `slider`, `field`, `select` |
| a heavy surface | `dialog`, `drawer`, `panel`, `card_titled`, `toast`, `toast_stack` |
| a list of actions | `menu`, `menu_with`, `popover`, `tooltip` |
| a number that is a status | `progress_bar`, `meter`, `spinner`, `rolling_number` |
| an absence | `skeleton`, `skeleton_lines`, `empty_state`, `callout` |
| a person, a key, a heading | `avatar_initials`, `avatar_image`, `kbd`, `section_heading` |

**Which one wins when both exist.** `pibui.button` (`pibui.badge`, `pibui.tabs`) is how pib *looks*:
the two-size scale, `over()` for hover and press, 120 ms `motion.SWIFT`, tuned for a chat window.
`pibui.kit.button` is the kit's own geometry — `Sm/Md/Lg`, a border, a `fill` flag — and it is what the
kit's `dialog`, `drawer` and `menu` draw inside themselves; leave it there. Reach for a name in
`pibui.*` for the app's own furniture, and for `pibui.kit.*` when you need a widget, not a look.

The port has no fork in it: a change to `ui.kit` upstream is a re-copy of the file plus the same
`theme` swap. `UPSTREAM.md` describes the three-file patch that would let us depend on the package
instead of copying it, and this is the code that would shrink when it lands.

The kit's own tests were not copied. Its behaviour is covered where we use it — `blood check` types
the whole port and `blood test` runs our twelve.

## Motion

| Curve | Duration | For |
|---|---|---|
| `motion.SWIFT` | 0.20 s | the pointer: hover, press, a colour that answers |
| `motion.SNAP` | 0.25 s | something arriving: a message, the plate, a row |
| `motion.SETTLE` | 0.30 s | the slow ones: the composer border, an opacity breath |
| `motion.POP` | 0.25 s, bounce .15 | a thing that should feel thrown (still unused) |

Four flags in `ui.Style`, and nothing else:

- `animate: true` — FLIP: layout changes are spring targets, not jumps.
- `fade_enter: true` + `enter_dy: 8.0` — a node that mounts rises and fades in.
- `fade_exit: true` — a node that unmounts leaves a ghost.
- `transition: .Curve(...)` — which spring a style property change uses.

Budget: nothing over 300 ms. An effect that delays reading is a bug.

## Rules

1. **One accent per view.** If two things are red, one of them is wrong.
2. **State is never the accent.** `ok` / `warn` / `danger` / `muted`, and a dot changes shape as
   well as colour.
3. **Your words are a card, its words are not.** Asymmetry is what makes the conversation readable.
4. **History is quiet.** What already happened is `muted`; the turn you are reading is `text`.
5. **Numbers are tabular** and right-aligned.
6. **A hairline only where a surface changes.** No borders for decoration.
7. **Everything starts on one measure**: header, conversation and composer share a column.

## What is still missing

The UI prototype leaves these gaps:

1. **Text measurement and rich text.** There is no public app-level way to ask how wide a string is,
   and a text node has one font and one ink. A light therefore cannot travel *through* a word:
   shimmer is per row (`shine`), not per letter. Manual `paint_text` and canvas drawing are the
   current escapes.
2. **Scrolling is only half solved.** `View.scroll` exists and handles vertical wheel/trackpad input.
   There is no public offset setter or stick-to-bottom for a streaming answer, and no horizontal
   scroll container for long code lines. A long chat needs an app-owned `VList` or manual scrolling.
3. **Multiline input is not integrated.** The in-engine `TextField` is single-line; platform field
   and editor APIs exist but have not been exercised by this app.
4. **Bitmaps.** `kit.avatar_image` is ported and unusable: it needs an image pipeline we do not have.
   `avatar_initials` is what the app uses.
5. **Symbols.** `kit.icon_button` draws an SF Symbol via `system_symbol`. Our `pibui.icon` draws vector
   strokes instead, so the app never depends on the platform's symbol font.

## Checking it

```sh
blood check          # the whole workspace, the port included
blood test           # 12 tests: tokens, derived states, streaming
blood build gallery.main -o app/bin/gallery
./app/bin/gallery --headless-render out.png --frames 6
```

The gallery has nine pages — `tokens`, `controles`, `agente`, `tareas`, `preguntas`, `contexto`,
`código`, `tablas` and `shell` — picked with `pibui.segmented` in the header, so the picker is itself
the proof that the state machine works. It draws every token and every component **in both palettes**,
from the same code. It draws them through the port: `p.skin()` appears in every `pibui.kit.*` call.
The AI pages exercise the primitives in `pkg/pibui/ai`; overlays that need a real pointer and state,
such as `dialog`, `menu`, `toast`, `select` and `drawer`, remain the app's job.

## Agent workspace · demo.main

The live window is the integration example for three controlled components in
`pibui.ai`. The gallery also contains static studies, including the original
`prompt_bar`. Use `prompt_input` for an editable conversation.

| Component | Caller supplies | Interaction |
| --- | --- | --- |
| `tool_group` | Summary, expanded state, toggle message, details slot | Disclose a run of adjacent calls in place. Keep single results visible. |
| `action_review` | Agent, impact, action label, preview slot, toggle, decline and confirm messages | Review without changing the agent filter. Show one decision while the operation is pending. |
| `prompt_input` | Text field, destination, context, field change callback and submit message | Keep the field mounted as the send button appears. The field ID is the component ID followed by `field`. |

### Reading the window

The center column is at most 648 pt wide with 24 pt side insets. Prose uses
14.5 pt with 1.55 line spacing. User turns sit on a surface. Agent prose sits
directly on the window. The approval has a neutral outline, amber permission
label and one explicit primary action. Keep the consequence and the decline
action visible even when the preview is collapsed.

The agent list scrolls independently. Each agent has a 28 pt avatar, a current
step and elapsed time or terminal status. Only the running avatar animates.
Waiting agents stay active until resolved. Closing a permission updates both
the thread and the project transcript. The demo uses scripted data throughout.

### Interaction checks

1. Open Shop. Expand the three actions, then open an agent and return with Esc.
   The details should be collapsed.
2. Choose Activos. Open the diff. Verify the filter stays selected and the
   preview lists removal and creation. Reject, change project and return.
   Cleanup should be under Cerrados and the request should remain closed.
3. Restart and approve instead. Verify that only one completion appears.
4. Select Docs and type. Check the destination, send with Enter and type again.
   Expect one new agent. Repeat at 900 × 520 and in both palettes.

### Design references

- [Beautiful UI](https://www.beautifului.dev/) for the task rows, prompt and approval patterns.
- [shadcn/ui](https://ui.shadcn.com/docs/components) for composable surfaces, buttons and disclosure.
- [AI Elements Tool](https://elements.ai-sdk.dev/components/tool) and
  [Confirmation](https://elements.ai-sdk.dev/components/confirmation) for tool details and decision states.
