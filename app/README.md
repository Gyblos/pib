# pib as a desktop app: a prototype

One window with projects, the conversation and its threads, written in Blood with its `ui` package. It is here to see whether `ui` is enough for the app of [issue 51](https://github.com/gilbertsahumada/pib/issues/51).

**No pib is behind it.** Everything it shows is made up in `demo.blood`: no model answers, no command runs and no file is read but the fonts.

## Try it

It needs Blood 0.0.28. It has only been tried on macOS.

```sh
cd app
blood build pibapp.main -o bin/pibapp
bin/pibapp
```

- Write `zerg it` or `swarm it` and press Enter
- Click a thread to step into it
- Drag over the conversation and press ⌘C to copy, code included
- ⌘T changes between the Black and Blood themes; `--blood` starts with the second

`--scene start|thread|ask|select|zerg|longstill` shows one moment that does not move, and `--headless-render out.png --frames 3` draws it to a file without opening a window.

## What is where

| File | Has |
|---|---|
| `main.blood` | The state, and what each key and click does |
| `draw.blood` | What is on the screen |
| `text.blood` | Markdown and code as lines, and what is selected in them |
| `look.blood` | The two themes |
| `demo.blood` | The made-up projects and threads, to be replaced by what pib sends |
| `app_tests.blood` | Tests of the same screen without a window: `blood test` |

## What is missing

- The conversation is painted by hand, because `ui` has no text in several colors that can be selected. It only works with letters that are all as wide, and **a screen reader doesn't see it**.
- The message has a single line. `ui` has an editor with several, `v.editor`, which the prototype doesn't use yet.
- The buttons and rows are drawn here. `ui.kit` already has buttons, dialogs, menus, tabs, notices and more, to be used where they fit.
