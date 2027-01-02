# Making `ui.kit` re-colorable: three files, ~40 lines

The one thing that stops a Blood app from having its own look is that a theme is an enum:

```blood
// pkg/ui/tokens/theme.blood
@derive(Copy)
pub enum Theme { Dark, Light }
```

Every control in `ui.kit` takes one, so a control can be dark or light and nothing else. An app
that wants its own palette today has two options: look like Blood, or copy twenty-five files.

It is worth fixing in `blood` itself, because it is small and it unlocks the whole library.

> **Status: not applied, and no longer blocking.** `pkg/pibui/kit/` is the same twenty-five files
> with one type swapped (`theme: pibui.Skin` instead of `theme: ui.tokens.Theme`), so the app has the
> whole library today. The patch below is what would turn that copy back into a dependency, and it is
> still the right change to send upstream: the swap is mechanical and the seam is two functions.

## What was measured

- All twenty-five source files of `ui.kit` resolve their colours through **two** private functions in
  `pkg/ui/kit/surface.blood`: `kit_theme` (73 lines in that file in total) and
  `kit_status_color`. No component calls `ui.Theme.dark()` or matches on the theme itself; they
  take `theme`, call `kit_theme(theme)` and read roles (`t.text`, `t.surface`, …).
- `ui.app.WindowSpec` carries a `ui.tokens.Theme`, and `pkg/ui/app/spec.blood` has
  `theme_eq(a, b)` precisely because `Theme` does not derive `Eq`.

So the enum is the only door, and it is guarded in three places.

## The patch

### 1. `pkg/ui/tokens/theme.blood` — a palette you can hand over

```blood
/// A palette someone built: the seven roles `ui.Theme` has, plus the four a `FeedbackTone` paints.
/// Stored as sRGB bytes so a palette survives a lock file, a settings file or a wire.
@derive(std.Eq, std.Hash, Copy)
pub struct Colors {
    pub bg: u32
    pub surface: u32
    pub border: u32
    pub text: u32
    pub muted: u32
    pub subtle: u32
    pub accent: u32
    pub info: u32
    pub ok: u32
    pub warn: u32
    pub danger: u32
}

impl Colors {
    pub fn theme(c: Colors) -> ui.Theme {
        ui.Theme {
            bg: ui.Color.from_rgb(c.bg, 1.0)
            surface: ui.Color.from_rgb(c.surface, 1.0)
            border: ui.Color.from_rgb(c.border, 1.0)
            text: ui.Color.from_rgb(c.text, 1.0)
            muted: ui.Color.from_rgb(c.muted, 1.0)
            subtle: ui.Color.from_rgb(c.subtle, 1.0)
            accent: ui.Color.from_rgb(c.accent, 1.0)
        }
    }
}

/// The palette of a window. `Custom` is what makes `ui.kit` reusable outside Blood's own look.
@derive(std.Eq, std.Hash, Copy)
pub enum Theme { Dark, Light, Custom(Colors) }
```

### 2. `pkg/ui/kit/surface.blood` — two arms

```blood
fn kit_theme(theme: ui.tokens.Theme) -> ui.Theme {
    match theme {
        ui.tokens.Theme.Dark => ui.Theme.dark()
        ui.tokens.Theme.Light => ui.Theme.light()
        ui.tokens.Theme.Custom(c) => ui.tokens.Colors.theme(c)
    }
}

fn kit_status_color(theme: ui.tokens.Theme, kind: FeedbackTone) -> ui.Color {
    let rgb: u32 = match theme {
        ui.tokens.Theme.Custom(c) => match kind {
            FeedbackTone.Info => c.info
            FeedbackTone.Ok => c.ok
            FeedbackTone.Warn => c.warn
            FeedbackTone.Danger => c.danger
        }
        ui.tokens.Theme.Dark => match kind { … }
        ui.tokens.Theme.Light => match kind { … }
    }
    ui.Color.from_rgb(rgb, 1.0)
}
```

### 3. `pkg/ui/app/spec.blood` — one arm, which the compiler will ask for

```blood
pub fn theme_eq(a: ui.tokens.Theme, b: ui.tokens.Theme) -> bool {
    match a {
        .Dark => b is .Dark
        .Light => b is .Light
        .Custom(ca) => b is .Custom(cb) && ca == cb
    }
}
```

## What it buys

Nothing else changes. The 30 components keep their signatures, their a11y annotations, their
hover and pressed states and their tests: they all already take a `ui.tokens.Theme`, so they take
a custom one too.

```blood
let paper = ui.tokens.Colors { bg: 0x120c0e, surface: 0x1d1317, … }
ui.kit.button(mut v, "save", "Save", ui.kit.ButtonStyle { kind: .Primary }, .Custom(paper), .Save)
```

A gallery of palettes then becomes a data file instead of a fork — which is the whole point of
shadcn: the component is one, and the look belongs to the app.

## In the meantime

`pibui` does not wait. It keeps its palette as a struct (`pibui.Palette`, 18 roles) and the four
controls it needs (`button`, `badge`, `card`, `tabs`) are ~120 lines of style functions. The
other ~26 stay in `ui.kit` until the patch lands, and `pibui.to_ui_theme` is already the bridge
that hands our palette to anything in `ui` that asks for `ui.Theme`.

The day `.Custom` exists, `pibui` deletes its four controls and passes `.Custom(…)` to `ui.kit`
instead. Nothing else moves.
