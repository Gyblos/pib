# Third-party notices

## pi

pib is a rewrite of [pi](https://github.com/earendil-works/pi) in another language. It follows pi's design, formats and command line, and parts of it, such as tool descriptions, prompts and messages, are taken or adapted from pi. The catalog of models in `src/catalog_data.blood` is generated from the one in pi's `pi-ai` package. pib is not affiliated with pi or its authors.

pi is distributed under this license:

```text
MIT License

Copyright (c) 2026 Earendil Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Blood

The programs in the [releases](https://github.com/gilbertsahumada/pib/releases) contain the runtime and parts of the standard library of [Blood](https://github.com/anomalyco/blood), Copyright (c) 2026 Anomaly, under the MIT License, which in turn has parts from others. Each archive has Blood's license and its own list of notices in the folder `blood`.

Those programs, and the ones that `pib self build` makes, also carry the documentation of Blood: the text of `blood guide`, unchanged, which `pib docs blood` shows. It has the same copyright, Copyright (c) 2026 Anomaly, and the same MIT License, whose text is the one above.

## Roboto Mono and Hugeicons

`fonts/` has Pib Mono, made from [Roboto Mono](https://github.com/googlefonts/robotomono), under the [SIL Open Font License](fonts/OFL.txt), and from icons of [Hugeicons](https://hugeicons.com), under the [MIT License](fonts/icons/LICENSE).
