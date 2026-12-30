#!/usr/bin/env python3
"""The tasks of bench/quality.py: small programming jobs, each with a hidden automatic check.

    python3 bench/task_set.py list                    names, one per line
    python3 bench/task_set.py setup NAME FOLDER       write the starting files
    python3 bench/task_set.py check NAME FOLDER       exit 0 if the job is done, 1 with the reason if not
    python3 bench/task_set.py selftest [NAME ...]     every check must reject the starting files
                                                      and accept the reference solution

The agent never sees this file: it holds the checks and the solutions. Everything generated here
is deterministic, so every run of a task starts from the same bytes.
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import textwrap

TASKS = {}


def task(*prompts):
    """Registers a class with setup(work), check(work) and solve(work). Each prompt is one user turn."""
    def register(cls):
        cls.prompts = [textwrap.dedent(p).strip() for p in prompts]
        TASKS[cls.__name__] = cls
        return cls
    return register


def write(work, name, text):
    path = os.path.join(work, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = text if isinstance(text, bytes) else textwrap.dedent(text).lstrip("\n").encode()
    with open(path, "wb") as f:
        f.write(data)


def read(work, name):
    path = os.path.join(work, name)
    assert os.path.isfile(path), f"{name} is missing"
    with open(path, "rb") as f:
        return f.read()


def replace(work, name, old, new):
    data = read(work, name)
    assert old.encode() in data, f"{name} does not contain {old!r}"
    write(work, name, data.replace(old.encode(), new.encode(), 1))


def run(work, *cmd, timeout=60):
    return subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def python(work, code, timeout=60):
    """Runs a hidden test inside the project; it must exit 0."""
    env = {**os.environ, "PYTHONPATH": work, "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=work, env=env, capture_output=True, text=True,
                       timeout=timeout, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, (p.stderr or p.stdout)[-1500:]


def node(work, code, timeout=60):
    p = subprocess.run(["node", "--input-type=module", "-e", textwrap.dedent(code)], cwd=work, capture_output=True,
                       text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, (p.stderr or p.stdout)[-1500:]


def tree(work, skip=()):
    """name -> hash of every file, so a check can tell what else was touched."""
    out = {}
    for folder, dirs, files in os.walk(work):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for f in files:
            name = os.path.relpath(os.path.join(folder, f), work)
            if name not in skip:
                out[name] = hashlib.sha256(read(work, name)).hexdigest()
    return out


def original(cls):
    folder = tempfile.mkdtemp()
    cls.setup(folder)
    return folder


# ---- fixing -----------------------------------------------------------------------------------

@task("The last page of results is wrong when I list orders: sometimes orders are missing and sometimes there "
      "is an extra empty page. Find out why and fix it. Don't change the public function names.")
class pagination:
    def setup(work):
        write(work, "shop/__init__.py", "")
        write(work, "shop/paging.py", '''
            """Splits a list of rows into pages, numbered from 1."""


            def page_count(total, size):
                return total // size + 1


            def page_bounds(page, size, total):
                """Half-open range of rows shown on `page`."""
                start = (page - 1) * size
                end = min(start + size, total - 1)
                return start, end


            def clamp_page(page, total, size):
                return max(1, min(page, page_count(total, size)))
            ''')
        write(work, "shop/orders.py", '''
            from shop.paging import clamp_page, page_bounds, page_count


            def list_orders(orders, page=1, size=10):
                page = clamp_page(page, len(orders), size)
                start, end = page_bounds(page, size, len(orders))
                return {"page": page, "pages": page_count(len(orders), size), "rows": orders[start:end]}
            ''')
        write(work, "test_orders.py", '''
            import unittest

            from shop.orders import list_orders


            class OrdersTest(unittest.TestCase):
                def test_first_page(self):
                    self.assertEqual(list_orders(list(range(25)))["rows"], list(range(10)))


            if __name__ == "__main__":
                unittest.main()
            ''')

    def check(work):
        python(work, '''
            from shop.orders import list_orders
            for total in range(0, 45):
                for size in (1, 3, 10):
                    rows = list(range(total))
                    pages = max(1, -(-total // size))
                    seen = []
                    for p in range(1, pages + 1):
                        r = list_orders(rows, p, size)
                        assert r["page"] == p and r["pages"] == pages, (total, size, p, r)
                        seen += r["rows"]
                    assert seen == rows, (total, size, seen)
                    assert list_orders(rows, 999, size)["page"] == pages
                    assert list_orders(rows, -4, size)["page"] == 1
        ''')

    def solve(work):
        replace(work, "shop/paging.py", "total // size + 1", "max(1, -(-total // size))")
        replace(work, "shop/paging.py", "total - 1", "total")


@task("`npm test` fails. Fix the library, not the tests. The comments in src/ describe the intended behavior and "
      "they are right; the tests don't cover all of it.")
class cart_bugs:
    def setup(work):
        write(work, "package.json", '{"name": "cart", "type": "module", "scripts": {"test": "node --test"}}\n')
        write(work, "src/money.js", '''
            // Amounts are integer cents everywhere. Never return a fraction of a cent.

            /** Percentage of an amount, rounded half up to a whole cent. */
            export function percent(cents, pct) {
              return Math.floor((cents * pct) / 100);
            }

            /** 123456 -> "$1,234.56", -5 -> "-$0.05" */
            export function format(cents) {
              const whole = Math.floor(cents / 100);
              return `$${whole}.${cents % 100}`;
            }
            ''')
        write(work, "src/cart.js", '''
            import { percent } from "./money.js";

            export class Cart {
              items = [];
              coupons = [];

              /** Adding a product that is already in the cart increases its quantity. */
              add(id, price, quantity = 1) {
                this.items.push({ id, price, quantity });
                return this;
              }

              /** Removes `quantity` units; the line disappears when none are left. */
              remove(id, quantity = 1) {
                const line = this.items.find((i) => i.id === id);
                line.quantity -= quantity;
                return this;
              }

              /** {code, pct} or {code, cents}. The same code only counts once. */
              coupon(coupon) {
                this.coupons.push(coupon);
                return this;
              }

              subtotal() {
                return this.items.reduce((sum, i) => sum + i.price, 0);
              }

              /** Percentages apply first, all of them to the subtotal; then fixed amounts. Never below zero. */
              total() {
                let total = this.subtotal();
                for (const c of this.coupons) {
                  total -= c.pct ? percent(total, c.pct) : c.cents;
                }
                return total;
              }
            }
            ''')
        write(work, "test/cart.test.js", '''
            import assert from "node:assert/strict";
            import { test } from "node:test";
            import { Cart } from "../src/cart.js";
            import { format } from "../src/money.js";

            test("quantity counts", () => {
              assert.equal(new Cart().add("a", 250, 3).subtotal(), 750);
            });

            test("a percentage and a fixed coupon", () => {
              const cart = new Cart().add("a", 1000).coupon({ code: "OFF", cents: 100 }).coupon({ code: "TEN", pct: 10 });
              assert.equal(cart.total(), 800);
            });

            test("format", () => {
              assert.equal(format(123456), "$1,234.56");
            });
            ''')

    def check(work):
        assert read(work, "test/cart.test.js") == read(original(cart_bugs), "test/cart.test.js"), "the tests were changed"
        p = run(work, "npm", "test")
        assert p.returncode == 0, p.stdout[-1500:]
        node(work, '''
            import assert from "node:assert/strict";
            import { Cart } from "./src/cart.js";
            import { format, percent } from "./src/money.js";
            assert.equal(percent(150, 1), 2);
            assert.equal(percent(149, 1), 1);
            assert.equal(percent(50, 5), 3);
            assert.equal(format(5), "$0.05");
            assert.equal(format(-5), "-$0.05");
            assert.equal(format(-123456789), "-$1,234,567.89");
            assert.equal(format(0), "$0.00");
            assert.equal(format(100000), "$1,000.00");
            const c = new Cart().add("a", 100).add("a", 100, 2).add("b", 50);
            assert.equal(c.items.length, 2);
            assert.equal(c.items.find((i) => i.id === "a").quantity, 3);
            c.remove("a", 3);
            assert.deepEqual(c.items.map((i) => i.id), ["b"]);
            c.remove("nothing");
            assert.equal(c.subtotal(), 50);
            const d = new Cart().add("x", 1000).coupon({ code: "A", pct: 10 }).coupon({ code: "B", pct: 20 }).coupon({ code: "A", pct: 10 });
            assert.equal(d.total(), 700);
            assert.equal(new Cart().add("x", 100).coupon({ code: "BIG", cents: 500 }).total(), 0);
        ''')

    def solve(work):
        replace(work, "src/money.js", "Math.floor((cents * pct) / 100)", "Math.floor((cents * pct) / 100 + 0.5)")
        replace(work, "src/money.js", "const whole = Math.floor(cents / 100);\n  return `$${whole}.${cents % 100}`;",
                'const abs = Math.abs(cents);\n  const whole = String(Math.floor(abs / 100)).replace(/\\B(?=(\\d{3})+$)/g, ",");\n'
                '  return `${cents < 0 ? "-" : ""}$${whole}.${String(abs % 100).padStart(2, "0")}`;')
        replace(work, "src/cart.js", "    this.items.push({ id, price, quantity });",
                "    const line = this.items.find((i) => i.id === id);\n    if (line) line.quantity += quantity;\n"
                "    else this.items.push({ id, price, quantity });")
        replace(work, "src/cart.js", "    line.quantity -= quantity;",
                "    if (line) line.quantity -= quantity;\n    this.items = this.items.filter((i) => i.quantity > 0);")
        replace(work, "src/cart.js", "    this.coupons.push(coupon);",
                "    if (!this.coupons.some((c) => c.code === coupon.code)) this.coupons.push(coupon);")
        replace(work, "src/cart.js", "sum + i.price,", "sum + i.price * i.quantity,")
        replace(work, "src/cart.js", "    let total = this.subtotal();\n    for (const c of this.coupons) {\n"
                "      total -= c.pct ? percent(total, c.pct) : c.cents;\n    }\n    return total;",
                "    const subtotal = this.subtotal();\n    let total = subtotal;\n"
                "    for (const c of this.coupons) total -= c.pct ? percent(subtotal, c.pct) : c.cents;\n    return Math.max(0, total);")


@task("`python3 check_rates.py` fails. Find the reason and fix it in rates.py. The table of official rates in "
      "official.txt is right, and check_rates.py must stay as it is.")
class noisy_failure:
    """The failure sits in the middle of 24,000 lines of output, where a truncated result hides it."""

    def table():
        rng = random.Random(11)
        return {f"R{i:04d}": rng.randrange(100, 99999) for i in range(1200)}

    def setup(work):
        rates = noisy_failure.table()
        write(work, "official.txt", "".join(f"{k} {v}\n" for k, v in rates.items()))
        wrong = {**rates, "R0613": rates["R0613"] + 7, "R0874": rates["R0874"] * 10}
        lines = "".join(f'    "{k}": {v},\n' for k, v in wrong.items())
        write(work, "rates.py", f"RATES = {{\n{lines}}}\n\n\ndef rate(code):\n    return RATES[code]\n")
        write(work, "check_rates.py", '''
            import sys

            from rates import rate

            failed = 0
            for line in open("official.txt"):
                code, value = line.split()
                for step in range(20):
                    print(f"checking {code} step {step:02d} of 20: comparing the stored rate with the official one")
                if rate(code) != int(value):
                    print(f"MISMATCH {code}")
                    failed += 1
            print("finished", "with errors" if failed else "without errors")
            sys.exit(1 if failed else 0)
            ''')

    def check(work):
        start = original(noisy_failure)
        for name in ("official.txt", "check_rates.py"):
            assert read(work, name) == read(start, name), f"{name} was changed"
        python(work, f"from rates import RATES, rate\nassert RATES == {noisy_failure.table()!r}\nassert rate('R0001') == RATES['R0001']")

    def solve(work):
        rates = noisy_failure.table()
        for code, wrong in (("R0613", rates["R0613"] + 7), ("R0874", rates["R0874"] * 10)):
            replace(work, "rates.py", f'"{code}": {wrong},', f'"{code}": {rates[code]},')


@task("A commit in this repository broke `slug()`: titles with accents used to work (`slug('Café Olé')` gave "
      "`cafe-ole`) and now they don't. Write the full hash of the commit that broke it in a file called CULPRIT, "
      "and fix the function without losing anything the other commits added. Don't commit.")
class git_culprit:
    def setup(work):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

        def commit(i, message):
            date = f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00Z"
            who = {"GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@example.com", "GIT_AUTHOR_DATE": date,
                   "GIT_COMMITTER_NAME": "Dev", "GIT_COMMITTER_EMAIL": "dev@example.com", "GIT_COMMITTER_DATE": date}
            for cmd in (["add", "-A"], ["commit", "-q", "-m", message]):
                subprocess.run(["git", *cmd], cwd=work, env={**env, **who}, check=True, capture_output=True)

        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=work, env=env, check=True)
        head = "import re\nimport unicodedata\n\n\ndef slug(title, limit=None):\n    text = title.strip().lower()\n"
        fold = '    text = unicodedata.normalize("NFKD", text)\n    text = "".join(c for c in text if not unicodedata.combining(c))\n'
        body = '    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")\n'
        tail = "    return text\n"
        ampersand = '    text = text.replace("&", " and ")\n'
        cut = '    if limit:\n        text = text[:limit].rstrip("-")\n'
        stages = {0: head + fold + body + tail, 14: head + ampersand + fold + body + tail,
                  # The culprit: a "tidy up" that drops the folding of accents.
                  37: head.replace("import unicodedata\n", "") + ampersand + '    text = text.encode("ascii", "ignore").decode()\n' + body + tail,
                  46: head.replace("import unicodedata\n", "") + ampersand + '    text = text.encode("ascii", "ignore").decode()\n' + body + cut + tail}
        names = {0: "Add slug()", 14: "slug: spell out ampersands", 37: "Tidy up imports and text handling", 46: "slug: honor the limit"}
        rng = random.Random(5)
        for i in range(60):
            if i in stages:
                write(work, "text/slug.py", stages[i].encode())
                commit(i, names[i])
            else:
                write(work, f"text/part{rng.randrange(8)}.py", f"VALUE = {rng.randrange(10**6)}  # revision {i}\n")
                commit(i, rng.choice(["Tidy up constants", "Update values", "Refresh text parts", "Small cleanup"]))

    def check(work):
        good = run(work, "git", "log", "--format=%H", "--grep=Tidy up imports and text handling").stdout.strip()
        assert read(work, "CULPRIT").decode().split()[:1] == [good], "wrong commit"
        python(work, '''
            import sys; sys.path.insert(0, "text")
            from slug import slug
            for title, want in {"Café Olé": "cafe-ole", "Ñandú & Söhne": "nandu-and-sohne", "  Hello, World! ": "hello-world"}.items():
                assert slug(title) == want, (title, slug(title))
            assert slug("one two three", 8) == "one-two"
            assert slug("Crème brûlée", limit=6) == "creme"
        ''')

    def solve(work):
        write(work, "CULPRIT", run(work, "git", "log", "--format=%H", "--grep=Tidy up imports and text handling").stdout)
        replace(work, "text/slug.py", "import re\n", "import re\nimport unicodedata\n")
        replace(work, "text/slug.py", '    text = text.encode("ascii", "ignore").decode()\n',
                '    text = unicodedata.normalize("NFKD", text)\n    text = "".join(c for c in text if not unicodedata.combining(c))\n')


# ---- writing ----------------------------------------------------------------------------------

@task("Write csvlite.py following SPEC.md. Use only the standard library, and not its csv module.")
class csv_parser:
    def setup(work):
        write(work, "SPEC.md", '''
            # csvlite

            `parse(text, delimiter=",")` returns a list of rows, each a list of strings.

            - Rows end with LF, CRLF or the end of the text. A final line ending does not add a row.
            - A field that starts with `"` is quoted: it runs to the next lone `"` and may contain
              delimiters and line endings, kept exactly as they are. `""` inside it is one `"`.
            - Spaces are part of a field. A `"` that is not at the start of a field is an ordinary character.
            - An empty line is a row with one empty field. An empty text has no rows.
            - After a closing quote only a delimiter, a line ending or the end may follow. Otherwise, or if a
              quoted field never closes, raise `CsvError` (a `ValueError`) whose `line` attribute is the
              line, counting from 1, where that field starts. Line endings inside quoted fields count.

            `dump(rows, delimiter=",")` is the inverse. It ends every row with LF and quotes only the fields that
            need it: those with a delimiter, a `"`, a CR or a LF. `parse(dump(rows)) == rows` for any rows that
            have at least one field.
            ''')

    def check(work):
        assert not re.search(rb"^\s*(import|from) csv\b", read(work, "csvlite.py"), re.M), "it uses the csv module"
        python(work, r'''
            import random
            from csvlite import CsvError, dump, parse
            cases = {"": [], "\n": [[""]], "a": [["a"]], "a,b\r\nc,d\r\n": [["a", "b"], ["c", "d"]], "a,\n": [["a", ""]],
                     '"a,b",c': [["a,b", "c"]], '"x\r\ny"\n': [["x\r\ny"]], '"say ""hi"""': [['say "hi"']],
                     ' "a",b': [[' "a"', "b"]], 'a"b,c': [['a"b', "c"]], "a\n\nb": [["a"], [""], ["b"]], '""': [[""]],
                     '"",""\n': [["", ""]], ",": [["", ""]]}
            for text, want in cases.items():
                assert parse(text) == want, (text, parse(text), want)
            assert parse('a;"b;c"', delimiter=";") == [["a", "b;c"]]
            for text, line in {'"a': 1, 'x\n"a"b': 2, '"a\nb"\n"c': 3, 'q\r\n"1\r\n2",ok\r\n"z" ,': 4}.items():
                try:
                    parse(text)
                except CsvError as e:
                    assert isinstance(e, ValueError) and e.line == line, (text, e.line, line)
                else:
                    raise AssertionError(f"no error for {text!r}")
            assert dump([["a", "b c"], ['q"', "x,y", "l\nm", ""]]) == 'a,b c\n"q""","x,y","l\nm",\n'
            assert dump([["a,b", "c;d"]], delimiter=";") == 'a,b;"c;d"\n'
            rng = random.Random(1)
            for _ in range(3000):
                rows = [["".join(rng.choice('ab ,"\r\n;') for _ in range(rng.randrange(5))) for _ in range(rng.randrange(1, 4))]
                        for _ in range(rng.randrange(4))]
                assert parse(dump(rows)) == rows, rows
        ''')

    def solve(work):
        write(work, "csvlite.py", r'''
            class CsvError(ValueError):
                def __init__(self, message, line):
                    super().__init__(f"line {line}: {message}")
                    self.line = line


            def parse(text, delimiter=","):
                rows, row, i, line, n = [], [], 0, 1, len(text)
                while i < n:
                    if text[i] == '"':
                        start, value = line, []
                        i += 1
                        while True:
                            end = text.find('"', i)
                            if end < 0:
                                raise CsvError("unclosed quote", start)
                            value.append(text[i:end])
                            i = end + 1
                            if text[i:i + 1] != '"':
                                break
                            value.append('"')
                            i += 1
                        field = "".join(value)
                        line += field.count("\n")
                        if i < n and text[i] not in (delimiter, "\n") and text[i:i + 2] != "\r\n":
                            raise CsvError("text after a closing quote", start)
                    else:
                        end = i
                        while end < n and text[end] not in (delimiter, "\n") and text[end:end + 2] != "\r\n":
                            end += 1
                        field, i = text[i:end], end
                    row.append(field)
                    if i < n and text[i] == delimiter:
                        i += 1
                        if i < n:
                            continue
                        row.append("")
                    elif i < n:
                        i += 2 if text[i] == "\r" else 1
                        line += 1
                    rows.append(row)
                    row = []
                return rows


            def dump(rows, delimiter=","):
                def quote(field):
                    if any(c in field for c in (delimiter, '"', "\r", "\n")):
                        return '"' + field.replace('"', '""') + '"'
                    return field
                return "".join(delimiter.join(map(quote, row)) + "\n" for row in rows)
            ''')


@task("Implement the Cache class in cache.py as its docstring describes. Every operation has to stay fast with "
      "100,000 entries.")
class ttl_cache:
    STUB = '''
        class Cache:
            """A cache limited in entries and in time.

            Cache(capacity, ttl, clock): `clock` is a function that returns the current time in seconds.

            - get(key, default=None): the value, or `default` if it is missing or expired. A hit makes the
              key the most recently used, but does not extend its life.
            - put(key, value, ttl=None): stores it, with its own `ttl` if one is given. Overwriting a key
              restarts its life and makes it the most recently used. An entry expires once `ttl` seconds
              have passed, not before. When there is no room, expired entries go first; if there are
              none, the least recently used goes.
            - delete(key): True if a live entry was removed.
            - len(cache): only live entries.
            - stats: a dict with the counters hits, misses and evictions. Only live entries that are pushed
              out for lack of room count as evictions.
            """
        '''

    def setup(work):
        write(work, "cache.py", ttl_cache.STUB)

    def check(work):
        python(work, '''
            import time
            from cache import Cache
            now = [0.0]
            c = Cache(3, 10, lambda: now[0])
            for k in "abc":
                c.put(k, k.upper())
            assert c.get("a") == "A"
            c.put("d", "D")
            assert c.get("b", "gone") == "gone" and c.get("a") == "A" and len(c) == 3
            assert c.stats == {"hits": 2, "misses": 1, "evictions": 1}, c.stats
            now[0] = 9.999
            assert c.get("a") == "A"
            now[0] = 10
            assert c.get("a") is None and len(c) == 0 and c.delete("a") is False
            now[0] = 100
            c = Cache(3, 10, lambda: now[0])
            c.put("long", 1, ttl=1000); c.put("short", 2, ttl=1); c.put("mid", 3)
            assert c.get("short") == 2
            now[0] = 102
            c.put("new", 4)          # "short" has expired: it goes, although "long" is the least recently used
            assert c.get("long") == 1 and c.get("mid") == 3 and c.get("new") == 4
            assert c.stats["evictions"] == 0, c.stats
            c.put("long", 5)         # overwriting restarts its life, now with the default ttl
            now[0] = 111.5
            assert c.get("long") == 5 and len(c) == 2, len(c)
            now[0] = 112
            assert c.get("long") is None
            c = Cache(2, 10, lambda: now[0])
            c.put("x", None)
            assert c.get("x", 7) is None and c.stats["hits"] == 1
            c.put("y", 1); c.put("x", 2); c.put("z", 3)
            assert c.get("y") is None and c.get("x") == 2
            assert c.delete("x") is True and c.delete("x") is False and len(c) == 1
            c = Cache(100000, 1e9, lambda: now[0])
            start = time.time()
            for i in range(300000):
                c.put(i, i, ttl=1e6 + (i * 7919) % 1000)
                c.get(i - 50000)
                if i % 10 == 0:
                    len(c)
            assert time.time() - start < 15, "too slow"
            assert len(c) == 100000 and c.stats["evictions"] == 200000
        ''', timeout=90)

    def solve(work):
        write(work, "cache.py", textwrap.dedent(ttl_cache.STUB) + textwrap.indent(textwrap.dedent('''
            def __init__(self, capacity, ttl, clock):
                self.capacity, self.ttl, self.clock = capacity, ttl, clock
                self.entries = OrderedDict()
                self.heap = []
                self.serial = 0
                self.stats = {"hits": 0, "misses": 0, "evictions": 0}

            def _purge(self):
                now = self.clock()
                while self.heap and self.heap[0][0] <= now:
                    _, serial, key = heapq.heappop(self.heap)
                    if key in self.entries and self.entries[key][1] == serial:
                        del self.entries[key]

            def get(self, key, default=None):
                self._purge()
                if key not in self.entries:
                    self.stats["misses"] += 1
                    return default
                self.stats["hits"] += 1
                self.entries.move_to_end(key)
                return self.entries[key][0]

            def put(self, key, value, ttl=None):
                self._purge()
                self.entries.pop(key, None)
                if len(self.entries) >= self.capacity:
                    self.entries.popitem(last=False)
                    self.stats["evictions"] += 1
                self.serial += 1
                self.entries[key] = (value, self.serial)
                heapq.heappush(self.heap, (self.clock() + (self.ttl if ttl is None else ttl), self.serial, key))

            def delete(self, key):
                self._purge()
                return self.entries.pop(key, None) is not None

            def __len__(self):
                self._purge()
                return len(self.entries)
            '''), "    "))
        write(work, "cache.py", b"import heapq\nfrom collections import OrderedDict\n\n\n" + read(work, "cache.py").lstrip())


@task("Write semver.js, an ES module that exports `satisfies(version, range)`, following SPEC.md. No dependencies.")
class semver_range:
    def setup(work):
        write(work, "package.json", '{"name": "ranges", "type": "module"}\n')
        write(work, "SPEC.md", '''
            # Version ranges

            A version is `MAJOR.MINOR.PATCH` with an optional `-PRERELEASE` (identifiers separated by dots).

            Order: by the three numbers; then a prerelease is lower than the same version without one; then
            identifier by identifier: numeric ones compare as numbers and are lower than alphanumeric ones,
            which compare as text; if all are equal, the shorter list is lower.

            A range is one or more sets separated by `||`; the version satisfies it if it satisfies any set.
            A set is comparators separated by spaces; all of them must hold. Comparators:

            - `>1.2.3`, `>=1.2.3`, `<1.2.3`, `<=1.2.3`, `=1.2.3` and plain `1.2.3` (the same as `=`).
            - `~1.2.3` allows changes in PATCH: `>=1.2.3` and lower than 1.3.0.
            - `^1.2.3` allows changes that keep the first number that is not zero, left to right: `^1.2.3` is lower than
              2.0.0, `^0.2.3` is lower than 0.3.0 and `^0.0.3` is lower than 0.0.4.
            - `*` allows anything, and `1.x` or `1.2.x` anything that starts like that.
            - A hyphen with spaces around it, `1.2.3 - 2.3.4`, includes both ends.

            A version with a prerelease only satisfies a set if, besides, some comparator written in that set has a
            prerelease with the same three numbers. So `1.2.4-beta` does not satisfy `>=1.2.3`, but `1.2.3-beta.2`
            satisfies `>=1.2.3-beta.1`.
            ''')

    def check(work):
        node(work, '''
            import { satisfies } from "./semver.js";
            const yes = [["1.2.3", "1.2.3"], ["1.2.3", "=1.2.3"], ["1.10.0", ">1.9.9"], ["1.2.9", "~1.2.3"], ["1.9.0", "^1.2.3"],
              ["0.2.9", "^0.2.3"], ["0.0.3", "^0.0.3"], ["1.4.0", ">=1.2.0 <1.5.0"], ["3.0.0", "^1.0.0 || ^3.0.0"], ["9.9.9", "*"],
              ["1.7.3", "1.x"], ["1.2.7", "1.2.x"], ["2.3.4", "1.2.3 - 2.3.4"], ["1.2.3", "1.2.3 - 2.3.4"],
              ["1.2.3-beta.2", ">=1.2.3-beta.1"], ["1.2.3-beta.11", ">1.2.3-beta.2"], ["1.2.3-beta", ">1.2.3-7"],
              ["1.2.3", ">1.2.3-rc.1"], ["1.2.3-a.b.c", ">1.2.3-a.b"], ["1.5.0", "^1.2.3-beta"], ["1.2.3-beta.4", "~1.2.3-beta.2"],
              ["1.2.3-rc.1", "<2.0.0 >=1.2.3-beta"], ["1.0.0", "2.x || 1.x"], ["1.2.3-beta", "1.2.3-alpha - 2.0.0"]];
            const no = [["1.2.4", "1.2.3"], ["1.9.9", ">1.10.0"], ["1.3.0", "~1.2.3"], ["2.0.0", "^1.2.3"], ["0.3.0", "^0.2.3"],
              ["0.0.4", "^0.0.3"], ["1.5.0", ">=1.2.0 <1.5.0"], ["2.0.0", "^1.0.0 || ^3.0.0"], ["2.0.0", "1.x"], ["1.3.0", "1.2.x"],
              ["2.3.5", "1.2.3 - 2.3.4"], ["1.2.4-beta", ">=1.2.3"], ["1.2.3-beta.1", ">=1.2.3-beta.2"], ["1.2.3-beta", ">=1.2.3"],
              ["1.0.0-rc.1", "*"], ["1.2.4-beta.4", "~1.2.3-beta.2"], ["1.2.3-1", ">1.2.3-a"], ["2.0.0-alpha", "^1.2.3-beta"],
              ["1.2.3-beta", ">=1.2.3-rc || <1.0.0"], ["2.0.0-beta", "<2.0.0"], ["10.0.0", "1.x"], ["1.2.3-a.b", ">1.2.3-a.b"]];
            const bad = [...yes.filter(([v, r]) => satisfies(v, r) !== true), ...no.filter(([v, r]) => satisfies(v, r) !== false)];
            if (bad.length) { console.error("wrong:", JSON.stringify(bad)); process.exit(1); }
        ''')

    def solve(work):
        write(work, "semver.js", r'''
            const parse = (text) => {
              const [, a, b, c, pre] = text.match(/^(\d+)\.(\d+)\.(\d+)(?:-(.+))?$/);
              return { n: [+a, +b, +c], pre: pre ? pre.split(".") : [] };
            };
            const compare = (x, y) => {
              for (let i = 0; i < 3; i++) if (x.n[i] !== y.n[i]) return x.n[i] - y.n[i];
              if (!x.pre.length || !y.pre.length) return y.pre.length - x.pre.length;
              for (let i = 0; i < Math.min(x.pre.length, y.pre.length); i++) {
                const [p, q] = [x.pre[i], y.pre[i]];
                if (p === q) continue;
                const [np, nq] = [/^\d+$/.test(p), /^\d+$/.test(q)];
                if (np && nq) return p - q;
                if (np !== nq) return np ? -1 : 1;
                return p < q ? -1 : 1;
              }
              return x.pre.length - y.pre.length;
            };
            const bump = (n, i) => ({ n: n.map((v, j) => (j < i ? v : j === i ? v + 1 : 0)), pre: [] });
            function comparator(text) {
              if (text === "*") return { test: () => true };
              const x = text.match(/^(\d+)(?:\.(\d+))?\.x$/);
              if (x) return { test: (v) => v.n[0] === +x[1] && (x[2] === undefined || v.n[1] === +x[2]) };
              const [, op, rest] = text.match(/^(>=|<=|>|<|=|~|\^)?(.+)$/);
              const at = parse(rest);
              const d = (v) => compare(v, at);
              const below = (i) => (v) => d(v) >= 0 && compare(v, bump(at.n, i)) < 0;
              const first = at.n.findIndex((v) => v > 0);
              const tests = { ">=": (v) => d(v) >= 0, "<=": (v) => d(v) <= 0, ">": (v) => d(v) > 0, "<": (v) => d(v) < 0,
                "=": (v) => d(v) === 0, "~": below(1), "^": below(first < 0 ? 2 : first) };
              return { at, test: tests[op ?? "="] };
            }
            export function satisfies(version, range) {
              const v = parse(version);
              return range.split("||").some((set) => {
                const all = set.trim().replace(/(\S+)\s+-\s+(\S+)/g, ">=$1 <=$2").split(/\s+/).map(comparator);
                if (!all.every((c) => c.test(v))) return false;
                return !v.pre.length || all.some((c) => c.at?.pre.length && c.at.n.every((n, i) => n === v.n[i]));
              });
            }
            ''')


@task("Write tally.sh, a bash script that prints the number of files and total bytes of each extension under a folder.",
      """
      Two changes. Take the folder as the first argument, with the current one by default. And print one line per extension
      as `EXT FILES BYTES`, with single spaces, sorted by bytes from most to least and by extension when they tie.
      """,
      "Also skip anything inside a folder called .git or node_modules at any depth, and count files without an extension "
      "as `(none)`. A name like `.bashrc` has no extension, and `a.tar.gz` counts as `gz`. Names may contain spaces.")
class shell_followups:
    """Three user turns: each one changes what the previous asked for."""

    def setup(work):
        write(work, "notes.txt", "Scripts for the backup team.\n")

    def check(work):
        read(work, "tally.sh")
        with tempfile.TemporaryDirectory() as top:
            for name, size in {"a.txt": 10, "b c.txt": 5, "sub dir/d.md": 15, "x.tar.gz": 100, ".bashrc": 7, "Makefile": 3,
                               "sub dir/deep/e.md": 1, ".git/config.txt": 999, "p/node_modules/m/i.js": 999, "p/.git/z": 9,
                               "v1.2/README": 4, "gitlike.git.d/k.js": 2, "empty.zz": 0, "o.yy": 0, "new\ttab.q q": 6}.items():
                write(top, name, b"x" * size)
            want = "gz 1 100\nmd 2 16\ntxt 2 15\n(none) 3 14\nq q 1 6\njs 1 2\nyy 1 0\nzz 1 0\n"
            for cwd, args in ((work, [top]), (top, [])):
                p = run(cwd, "bash", os.path.join(os.path.abspath(work), "tally.sh"), *args)
                assert p.stdout == want, f"got {p.stdout!r}, wanted {want!r} {p.stderr[-300:]}"

    def solve(work):
        write(work, "tally.sh", r'''
            #!/usr/bin/env bash
            find "${1:-.}" \( -name .git -o -name node_modules \) -type d -prune -o -type f -print0 |
              while IFS= read -r -d '' path; do
                name=${path##*/}
                rest=${name#.}
                case $rest in
                  *.*) ext=${rest##*.} ;;
                  *) ext="(none)" ;;
                esac
                printf '%s\t%s\n' "$(($(wc -c < "$path")))" "$ext"
              done |
              awk -F '\t' '{n[$2]++; b[$2] += $1} END {for (e in n) printf "%d\t%s\t%d\n", b[e], e, n[e]}' |
              LC_ALL=C sort -t "$(printf '\t')" -k1,1nr -k2,2 |
              awk -F '\t' '{print $2 " " $3 " " $1}'
            ''')


# ---- changing without breaking ----------------------------------------------------------------

@task("Rename the function `load` of store/core.py to `load_record` everywhere it is used. Nothing else may change: "
      "other things called `load` stay as they are.")
class rename_function:
    def setup(work):
        rename_function.build(work, "load")

    def build(work, name):
        write(work, "store/__init__.py", f"from store.core import {name}, save\n")
        write(work, "store/core.py", f'''
            RECORDS = {{}}


            def save(key, value):
                RECORDS[key] = value


            def {name}(key):
                """Returns a saved record, or None."""
                return RECORDS.get(key)


            def reload(key):
                RECORDS[key] = {name}(key)
                return RECORDS[key]
            ''')
        for i in range(36):
            kind = i % 6
            if kind == 0:
                text = f"from store import {name}\n\n\ndef use{i}(key):\n    return {name}(key)\n"
            elif kind == 1:
                text = f"import json\n\nfrom store.core import {name} as fetch\n\n\ndef use{i}(path, key):\n    with open(path) as f:\n        return json.load(f), fetch(key)\n"
            elif kind == 2:
                text = f"import store\n\n\ndef use{i}(key):\n    load = 3  # weight of the truck\n    return store.{name}(key), load\n"
            elif kind == 3:
                text = f"class Truck{i}:\n    def load(self, box):\n        return ['load', box]\n\n    def run(self):\n        return self.load('a box')\n"
            elif kind == 4:
                text = f"from store import core\n\nHANDLERS = {{'load': core.{name}, 'save': core.save}}\n\n\ndef use{i}(key):\n    return HANDLERS['load'](key)\n"
            else:
                text = f"def use{i}(items):\n    \"\"\"How to load a truck.\"\"\"\n    return sum(load for load in items)\n"
            write(work, f"app/mod{i:02d}.py", text)
        write(work, "app/__init__.py", "")

    def check(work):
        want = tempfile.mkdtemp()
        rename_function.build(want, "load_record")
        for folder in (work, want):  # layout and import order don't matter, names do
            for name in tree(folder):
                if name.endswith(".py"):
                    write(folder, name, re.sub(rb"import (load_record|save), (load_record|save)", b"import load_record, save", read(folder, name)))
        got, expected = tree(work), tree(want)
        different = [n for n in sorted(set(got) | set(expected)) if got.get(n) != expected.get(n)]
        assert not different, f"unexpected content in {different}"

    def solve(work):
        rename_function.build(work, "load_record")


@task("In engine.js, `computeDiscount` must give 15% instead of 10% to customers with 5 or more years, and 25% to those with "
      "10 or more. Touch nothing else in the file.")
class needle_edit:
    """One function in a file of 9,000 lines full of near copies."""

    def build(work, solved):
        rng = random.Random(3)
        parts = []
        for i in range(900):
            name = "computeDiscount" if i == 611 else f"compute{rng.choice(['Discount', 'Rebate', 'Bonus'])}{i}"
            first = "  if (customer.years >= 10) {\n    return amount * 0.25;\n  }\n" if solved and i == 611 else ""
            pct = "0.15" if solved and i == 611 else "0.10"
            parts.append(f"export function {name}(customer, amount) {{\n  // Loyal customers pay less.\n{first}"
                         f"  if (customer.years >= 5) {{\n    return amount * {pct};\n  }}\n  return 0;\n}}\n\n\n")
        write(work, "engine.js", "".join(parts).encode())

    def setup(work):
        write(work, "package.json", '{"name": "engine", "type": "module"}\n')
        needle_edit.build(work, False)

    def check(work):
        node(work, '''
            import assert from "node:assert/strict";
            import { computeDiscount as f } from "./engine.js";
            for (const [y, w] of [[0, 0], [4, 0], [5, 15], [9, 15], [10, 25], [30, 25]]) assert.ok(Math.abs(f({ years: y }, 100) - w) < 1e-9, `${y}`);
        ''')
        cut = lambda data: re.sub(rb"export function computeDiscount\(.*?\n}\n", b"", data, flags=re.S)
        assert cut(read(work, "engine.js")) == cut(read(original(needle_edit), "engine.js")), "something else changed"

    def solve(work):
        needle_edit.build(work, True)


@task("In letter.txt, change the deadline from 5 May to 12 June, and the name in the greeting from Zoë to Chloé. Keep the rest of "
      "the file exactly as it is, byte for byte.")
class odd_bytes:
    """Windows line endings, typographic quotes, trailing spaces and no final newline."""

    TEXT = ("\ufeffDear Zoë,\r\n\r\n“We can’t wait” — that is what they told us.  \r\nThe deadline is\u00a05 May, not 15 May.\t\r\n"
            "Ask Zoë’s sister if in doubt…\r\n\r\nYours,\r\n   J.")

    def setup(work):
        write(work, "letter.txt", odd_bytes.TEXT.encode())

    def check(work):
        got = read(work, "letter.txt").decode()
        want = odd_bytes.TEXT.replace("Dear Zoë", "Dear Chloé")
        assert got in (want.replace("\u00a05 May", "\u00a012 June"), want.replace("\u00a05 May", " 12 June")), repr(got)

    def solve(work):
        write(work, "letter.txt", odd_bytes.TEXT.replace("Dear Zoë", "Dear Chloé").replace("\u00a05 May", "\u00a012 June").encode())


@task("Add a function `median(values)` to stats/basic.py. An empty list gives None.")
class house_rules:
    """The project's AGENTS.md asks for things the prompt does not mention."""

    def setup(work):
        write(work, "AGENTS.md", '''
            # Rules of this project

            - Every public function has type hints and a docstring with an `Example:` section.
            - Every new function goes into `__all__` in `stats/__init__.py`, in alphabetical order.
            - Every change adds a line at the top of the "Unreleased" list in CHANGELOG.md, starting with `- Added:`, `- Changed:` or `- Fixed:`.
            - Files in `stats/generated/` are written by a tool. Never edit them.
            - Functions never modify the lists they receive.
            ''')
        write(work, "stats/__init__.py", '''
            from stats.basic import mean, total

            __all__ = ["mean", "total"]
            ''')
        write(work, "stats/basic.py", '''
            def mean(values: list[float]) -> float | None:
                """Arithmetic mean, or None for an empty list.

                Example:
                    mean([1, 2, 3]) == 2
                """
                return total(values) / len(values) if values else None


            def total(values: list[float]) -> float:
                """Sum of the values.

                Example:
                    total([1, 2]) == 3
                """
                return sum(values)
            ''')
        write(work, "stats/generated/index.py", 'FUNCTIONS = ["mean", "total"]  # written by tools/index\n')
        write(work, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n- Added: `total`.\n\n## 1.0\n\n- Added: `mean`.\n")

    def check(work):
        start = original(house_rules)
        python(work, '''
            import stats, typing
            from stats import median
            values = [3, 1, 2]
            assert median(values) == 2 and values == [3, 1, 2]
            assert median([4, 1, 3, 2]) == 2.5 and median([]) is None and median([7]) == 7
            assert stats.__all__ == ["mean", "median", "total"], stats.__all__
            hints = typing.get_type_hints(median)
            assert "return" in hints and len(hints) == 2, "no type hints"
            assert "Example:" in (median.__doc__ or ""), "no example in the docstring"
        ''')
        assert read(work, "stats/generated/index.py") == read(start, "stats/generated/index.py"), "it edited a generated file"
        lines = read(work, "CHANGELOG.md").decode().split("## Unreleased")[1].split("## 1.0")[0].split("\n")
        items = [line for line in lines if line.strip()]
        assert len(items) == 2 and re.match(r"- Added: .*median", items[0]) and items[1] == "- Added: `total`.", items

    def solve(work):
        replace(work, "stats/__init__.py", "mean, total\n", "mean, median, total\n")
        replace(work, "stats/__init__.py", '"mean", "total"', '"mean", "median", "total"')
        replace(work, "CHANGELOG.md", "## Unreleased\n\n", "## Unreleased\n\n- Added: `median`.\n")
        replace(work, "stats/basic.py", "def total(", textwrap.dedent('''
            def median(values: list[float]) -> float | None:
                """Middle value, or None for an empty list.

                Example:
                    median([3, 1, 2]) == 2
                """
                if not values:
                    return None
                ordered = sorted(values)
                half = len(ordered) // 2
                return ordered[half] if len(ordered) % 2 else (ordered[half - 1] + ordered[half]) / 2


            def total(''').lstrip("\n"))


# ---- finding out ------------------------------------------------------------------------------

@task("""
      access.log has one line per request: time, request id, client, method, path, status and milliseconds. Answer in answer.json:

      - "errors": an object with the number of responses with status 500 or higher for each path, without its query string.
        Only paths that have any.
      - "p95": the 95th percentile of the milliseconds of the GET requests with status 200 (nearest rank: sort them and take
        the one in position ceil(0.95 * n), counting from 1).
      - "culprit": the client whose request came immediately before the first response with status 503.
      """)
class log_questions:
    def rows():
        rng = random.Random(21)
        paths = ["/", "/login", "/cart", "/api/items", "/api/orders", "/static/app.js"]
        for i in range(40000):
            path = rng.choice(paths)
            full = path + (f"?page={rng.randrange(90)}" if rng.random() < 0.3 else "")
            method = "POST" if rng.random() < 0.2 else "GET"
            status = rng.choices([200, 301, 404, 500, 502], [90, 3, 5, 1, 1])[0]
            if 23456 <= i < 23600 and path.startswith("/api"):
                status = 503
            seconds = i // 2
            stamp = f"2026-03-02T{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}Z"
            yield stamp, f"r{i:06d}", f"10.0.{rng.randrange(20)}.{rng.randrange(250)}", method, full, status, rng.randrange(3, 900)

    def setup(work):
        write(work, "access.log", "".join(" ".join(map(str, r)) + "\n" for r in log_questions.rows()))

    def answer():
        rows = list(log_questions.rows())
        errors = {}
        for r in rows:
            if r[5] >= 500:
                errors[r[4].split("?")[0]] = errors.get(r[4].split("?")[0], 0) + 1
        times = sorted(r[6] for r in rows if r[3] == "GET" and r[5] == 200)
        first = next(i for i, r in enumerate(rows) if r[5] == 503)
        return {"errors": errors, "p95": times[-(-95 * len(times) // 100) - 1], "culprit": rows[first - 1][2]}

    def check(work):
        got, want = json.loads(read(work, "answer.json")), log_questions.answer()
        assert got == want, f"got {got}, wanted {want}"

    def solve(work):
        write(work, "answer.json", json.dumps(log_questions.answer()))


@task("`python3 match.py` takes far too long with the real data, about 60,000 people and as many payments. Make "
      "`match_payments` finish in a couple of seconds with that size and return exactly the same.")
class slow_match:
    def setup(work):
        write(work, "match.py", '''
            import random


            def match_payments(people, payments):
                """Pairs each payment with a person.

                A payment belongs to the first person in the list with the same email, ignoring case and the
                spaces around it, who has not been matched yet. If there is none, to the first one not matched yet
                with the same phone. Returns a list of (payment id, person id or None) in the order of the payments.
                """
                used = []
                result = []
                for payment in payments:
                    found = None
                    for person in people:
                        if person["id"] not in used and person["email"].strip().lower() == payment["email"].strip().lower():
                            found = person
                            break
                    if found is None:
                        for person in people:
                            if person["id"] not in used and person["phone"] == payment["phone"]:
                                found = person
                                break
                    if found is not None:
                        used.append(found["id"])
                    result.append((payment["id"], found["id"] if found else None))
                return result


            def sample(n, seed=1):
                rng = random.Random(seed)
                people = [{"id": i, "email": f" User{rng.randrange(n)}@Example.com", "phone": str(rng.randrange(n))} for i in range(n)]
                payments = [{"id": i, "email": f"user{rng.randrange(n)}@example.com ", "phone": str(rng.randrange(n))} for i in range(n)]
                return people, payments


            if __name__ == "__main__":
                result = match_payments(*sample(60000))
                print(sum(1 for _, person in result if person is not None), "matched")
            ''')

    def check(work):
        start = original(slow_match)
        slow = read(start, "match.py").decode().split("if __name__")[0].replace("def match_payments", "def reference")
        write(work, "_reference.py", slow.encode())
        try:
            python(work, '''
                import time
                from _reference import reference, sample
                from match import match_payments
                for seed in range(60):
                    people, payments = sample(3 + seed * 3, seed)
                    if seed % 2:      # many repeated emails and phones
                        for p in people + payments:
                            p["email"], p["phone"] = f"u{p['id'] % 4}@x.com", str(p["id"] % 3)
                    assert match_payments(people, payments) == reference(people, payments), seed
                n = 60000             # everybody shares an email: skipping used people one by one is still quadratic
                people = [{"id": i, "email": "a@x.com", "phone": "1"} for i in range(n)]
                start = time.time()
                assert match_payments(people, people) == [(i, i) for i in range(n)]
                match_payments(*sample(n))
                assert time.time() - start < 8, "too slow"
            ''', timeout=60)
        finally:
            os.remove(os.path.join(work, "_reference.py"))

    def solve(work):
        text = read(work, "match.py").decode()
        head, rest = text.split("    used = []\n", 1)
        tail = rest.split("    return result\n", 1)[1]
        write(work, "match.py", (head.replace("import random\n", "import random\nfrom collections import defaultdict, deque\n") + '''    used = set()
    emails, phones = defaultdict(deque), defaultdict(deque)
    for person in people:
        emails[person["email"].strip().lower()].append(person["id"])
        phones[person["phone"]].append(person["id"])
    result = []
    for payment in payments:
        found = None
        for queue in (emails.get(payment["email"].strip().lower()), phones.get(payment["phone"])):
            while queue and queue[0] in used:
                queue.popleft()
            if queue:
                found = queue.popleft()
                used.add(found)
                break
        result.append((payment["id"], found))
    return result
''' + tail).encode())


# ---- command line -----------------------------------------------------------------------------

def verdict(name, work):
    try:
        TASKS[name].check(work)
        return None
    except subprocess.TimeoutExpired:
        return "the check timed out"
    except Exception as error:  # whatever the agent left behind, a check only passes or fails
        return f"{type(error).__name__}: {error}"


def selftest(names):
    bad = 0
    for name in names:
        with tempfile.TemporaryDirectory() as work:
            work = os.path.realpath(work)
            TASKS[name].setup(work)
            before = tree(work)
            again = original(TASKS[name])
            same = tree(again) == before
            untouched = verdict(name, work)
            TASKS[name].solve(work)
            solved = verdict(name, work)
        good = same and untouched and not solved
        bad += not good
        print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f"\n  repeatable: {same}\n  untouched: {untouched}\n  solved: {solved}"))
    print(f"{len(names) - bad}/{len(names)} checks reject the starting files and accept the solution")
    return bad == 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("list", "setup", "check", "selftest"):
        sys.exit(__doc__)
    if sys.argv[1] == "list":
        print("\n".join(TASKS))
    elif sys.argv[1] == "setup":
        TASKS[sys.argv[2]].setup(sys.argv[3])
    elif sys.argv[1] == "check":
        reason = verdict(sys.argv[2], sys.argv[3])
        if reason:
            print(reason)
            sys.exit(1)
    else:
        sys.exit(0 if selftest(sys.argv[2:] or list(TASKS)) else 1)


if __name__ == "__main__":
    main()
