# For agents that work on pib

Read [CONTRIBUTING.md](CONTRIBUTING.md) first, and [which way things may point](docs/architecture.md#which-way-things-may-point) before you change `src/`. The design in short:

1. **A file uses its own layer and those below, never one above.** From the lowest: `base`, `models`, `session`, `hub`, `front`, `program`. A new file needs its layer in `tests/layers.json`.
2. **A rule has one owner.** Look for the function that decides before you write the condition again. The state of a thread changes only in `src/thread_life.blood`.
3. **Deciding and drawing are apart.** The hub and what is below return data, without colors or text for the screen. Only `front` draws, and drawing changes nothing.
4. **Sessions are never called, only written to.**

Run this before each commit that touches `src/`. CI runs it too:

```sh
python3 tests/layers.py
```

When it fails, move the code to where it belongs. Don't add to `upward` in `tests/layers.json`, and don't change the check to let something through: that list only gets shorter. If you think that a rule is wrong, say so in the pull request and let the owner decide.

Everything in the repository is in English. Merging is for the owner to decide.
