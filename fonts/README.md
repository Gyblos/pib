# Pib Mono

[Roboto Mono](https://github.com/googlefonts/robotomono) plus icons from [Hugeicons](https://hugeicons.com), for the interface of pib. [How to use it](../docs/usage.md#colors-and-fonts).

The font is under the [SIL Open Font License](OFL.txt), as Roboto Mono is. The drawings in `icons/` are under the [MIT License](icons/LICENSE) of Hugeicons.

To add an icon, put its SVG in `icons/`, with the next number (24 to 27 are the lines of trees, which `build.py` draws), add its name to `src/icons.blood`, and what other fonts show instead, and run `python3 fonts/build.py`.
