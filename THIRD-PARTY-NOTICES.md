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

## Roboto Mono and Hugeicons

`fonts/` has Pib Mono, made from [Roboto Mono](https://github.com/googlefonts/robotomono), under the [SIL Open Font License](fonts/OFL.txt), and from icons of [Hugeicons](https://hugeicons.com), under the [MIT License](fonts/icons/LICENSE).

## TinyASR and Silero VAD

pib does not come with these. `voice/build.sh` fetches the source of [TinyASR](https://github.com/dkaraush/tinyasr), by dkaraush, to build `pib-ear` with it, and pib downloads its [models](https://huggingface.co/TelegramMessenger/TinyASR) when you ask for them. Both are under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). The models were trained mainly on [YODAS v3](https://huggingface.co/datasets/espnet/yodas3), by ESPnet, under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). One of them is [Silero VAD](https://github.com/snakers4/silero-vad), under the MIT License.
