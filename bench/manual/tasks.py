"""The ten programs: what is asked, a reference in Python, and the hidden cases (arguments, stdin, files)."""
import re, json, random, heapq
from collections import OrderedDict, deque, Counter
R = random.Random(7)

def wrap(a, s, f):
    w = int(a[0]); out = []
    for para in s.rstrip("\n").split("\n"):
        line = ""
        for word in para.split(" "):
            if word == "": continue
            if line and len(line) + 1 + len(word) > w: out.append(line); line = word
            else: line = word if not line else line + " " + word
        out.append(line)
    return "\n".join(out)
V = [(1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),(50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]
def to_roman(n):
    o = ""
    for v, r in V:
        while n >= v: o += r; n -= v
    return o
def roman(a, s, f):
    out = []
    for x in s.split():
        if x.isdigit(): out.append(to_roman(int(x)) if 1 <= int(x) <= 3999 else "error")
        else:
            m = {to_roman(i): i for i in range(1, 4000)} if not hasattr(roman, "m") else roman.m; roman.m = m
            out.append(str(m.get(x, "error")))
    return "\n".join(out)
def csv_sum(a, s, f):
    rows, row, cell, q, i = [], [], "", False, 0
    while i < len(s):
        c = s[i]
        if q:
            if c == '"':
                if s[i+1:i+2] == '"': cell += '"'; i += 1
                else: q = False
            else: cell += c
        elif c == '"': q = True
        elif c == ",": row.append(cell); cell = ""
        elif c == "\n": row.append(cell); rows.append(row); row, cell = [], ""
        else: cell += c
        i += 1
    if cell or row: row.append(cell); rows.append(row)
    k, v = rows[0].index(a[0]), rows[0].index(a[1]); t = {}
    for r in rows[1:]: t[r[k]] = t.get(r[k], 0) + int(r[v])
    return "\n".join(f"{x}: {t[x]}" for x in sorted(t))
def freq(a, s, f):
    c = Counter(re.findall(r"[a-z]+", s.lower()))
    return "\n".join(f"{n} {w}" for w, n in sorted(c.items(), key=lambda p: (-p[1], p[0]))[:int(a[0])])
def calc(a, s, f):
    out = []
    for line in s.strip().split("\n"):
        t = re.findall(r"\d+|[-+*/()]", line); p = 0
        def expr():
            nonlocal p
            v = term()
            while p < len(t) and t[p] in "+-":
                o = t[p]; p += 1; r = term(); v = v + r if o == "+" else v - r
            return v
        def term():
            nonlocal p
            v = unary()
            while p < len(t) and t[p] in "*/":
                o = t[p]; p += 1; r = unary()
                if o == "*": v *= r
                else:
                    if r == 0: raise ZeroDivisionError
                    q = abs(v) // abs(r); v = q if (v < 0) == (r < 0) else -q
            return v
        def unary():
            nonlocal p
            if t[p] == "-": p += 1; return -unary()
            if t[p] == "(":
                p += 1; v = expr(); assert t[p] == ")"; p += 1; return v
            v = int(t[p]); p += 1; return v
        try:
            v = expr(); assert p == len(t); out.append(str(v))
        except (ZeroDivisionError, AssertionError, IndexError, ValueError): out.append("error")
    return "\n".join(out)
def lru(a, s, f):
    n = int(a[0]); d = OrderedDict(); out = []
    for l in s.strip().split("\n"):
        w = l.split(" ")
        if w[0] == "get":
            if w[1] in d: d.move_to_end(w[1]); out.append(d[w[1]])
            else: out.append("-")
        else:
            d[w[1]] = w[2]; d.move_to_end(w[1])
            if len(d) > n: out.append("evict " + d.popitem(last=False)[0])
    return "\n".join(out)
def maze(a, s, f):
    g = s.rstrip("\n").split("\n"); P = {c: (y, x) for y, l in enumerate(g) for x, c in enumerate(l) if c in "SE"}
    d = {P["S"]: 0}; q = deque(d)
    while q:
        y, x = q.popleft()
        for b, c in ((y+1,x),(y-1,x),(y,x+1),(y,x-1)):
            if 0 <= b < len(g) and 0 <= c < len(g[b]) and g[b][c] != "#" and (b, c) not in d: d[b, c] = d[y, x] + 1; q.append((b, c))
    return str(d.get(P["E"], "no way"))
def jget(a, s, f):
    v = json.loads(s)
    for k in re.findall(r"[^.\[\]]+|\[\d+\]", a[0]):
        try: v = v[int(k[1:-1])] if k[0] == "[" and isinstance(v, list) else v[k] if k[0] != "[" and isinstance(v, dict) else 1/0
        except (KeyError, IndexError, ZeroDivisionError): return "missing"
    return v if isinstance(v, str) else {True: "true", False: "false"}[v] if isinstance(v, bool) else "null" if v is None else str(v) if isinstance(v, int) else f"array {len(v)}" if isinstance(v, list) else f"object {len(v)}"
def topo(a, s, f):
    dep, names = {}, set()
    for l in s.strip().split("\n"):
        n, _, d = l.partition(":"); dep[n] = set(d.split()); names |= {n} | dep[n]
    left = {n: len(dep.get(n, ())) for n in names}; h = [n for n in names if not left[n]]; heapq.heapify(h); out = []
    while h:
        n = heapq.heappop(h); out.append(n)
        for m in names:
            if n in dep.get(m, ()):
                left[m] -= 1
                if not left[m]: heapq.heappush(h, m)
    return "\n".join(out) if len(out) == len(names) else "cycle"
def tree(a, s, f):
    size = Counter(); count = Counter()
    for p, t in f.items():
        e = p.rsplit("/", 1)[-1]; e = e.rsplit(".", 1)[1] if "." in e[1:] else "none"
        size[e] += len(t.encode()); count[e] += 1
    return "\n".join(f"{e} {count[e]} {size[e]}" for e in sorted(size, key=lambda e: (-size[e], e)))

words = lambda n, k=9: " ".join("".join(R.choice("abcdefgh") for _ in range(R.randint(1, k))) for _ in range(n))
def grid(h, w, p):
    g = [["#" if R.random() < p else "." for _ in range(w)] for _ in range(h)]; g[0][0] = "S"; g[h-1][w-1] = "E"; return "\n".join(map("".join, g)) + "\n"
def cmds(n): return "\n".join(R.choice([f"get k{R.randint(1,6)}", f"put k{R.randint(1,6)} v{R.randint(1,99)}"]) for _ in range(n)) + "\n"
J = '{"a": {"b": [10, {"c": "hi there"}, [1, 2, 3]], "d": null}, "ok": true, "off": false, "n": -42, "s": "tab\\tq\\"x\\u00e9"}'
IO = " Read the input from standard input and print the result to standard output, ending with a newline."
TASKS = {
 "wrap": (wrap, "Text wrapper. `app WIDTH` wraps each line of the input at words, so that no line is longer than WIDTH characters unless one word alone is. Several spaces count as one, and spaces at the start and end of a line go away. An empty line stays as an empty line." + IO,
    [(["20"], words(60) + "\n", {}), (["5"], "one two  three\n\n   abcdefghij k\n", {}), (["40"], words(80, 14) + "\n" + words(30) + "\n", {}), (["1"], "a b c\n", {})]),
 "roman": (roman, "Roman numerals. The input has words separated by spaces or newlines. For each one print a line: if it is a decimal number from 1 to 3999, its Roman numeral; if it is a Roman numeral in the standard form, its number; otherwise `error`. (`IIII`, `VX`, `iv` and `0` are errors.)" + IO,
    [([], "1 4 9 14 40 90 400 1994 3999 2026\n", {}), ([], "MCMXCIV IIII VX iv XLII MMMCMXCIX 0 4000 IC\n", {}), ([], "\n".join(str(R.randint(1, 3999)) for _ in range(40)) + "\n", {}), ([], "MMMM CDXLIV ABC\nXC", {})]),
 "csvsum": (csv_sum, "CSV totals. `app KEY VALUE` reads a CSV with a header line. It adds the integer column named VALUE for each different text of the column named KEY, and prints `text: total` for each, sorted by text (by bytes). Cells can be quoted: a quoted cell may contain commas, newlines, and a double quote written twice. The last line may lack its newline." + IO,
    [(["city", "n"], "city,n\nRome,3\nParis,-4\nRome,10\n", {}), (["who", "n"], 'n,note,who\n5,"a, b","Ann ""A"" Lee"\n7,"two\nlines",Bob\n1,,"Ann ""A"" Lee"', {}), (["k", "v"], "k,x,v\n" + "".join(f"{R.choice('abcde')},z,{R.randint(-50,50)}\n" for _ in range(60)), {})]),
 "freq": (freq, "Word counts. `app N` prints the N most frequent words of the input as `count word`, the most frequent first, and words with the same count in alphabetical order. A word is a run of the letters a-z, in either case, and is printed in lower case; everything else separates words." + IO,
    [(["3"], "The cat and the hat. The END, the end; don't!\n", {}), (["10"], words(300, 2) + "\n", {}), (["50"], "x\n", {}), (["4"], "caf\u00e9 caf na\u00efve ve\n", {})]),
 "calc": (calc, "Calculator. Each line of the input is an expression with integers, + - * /, parentheses, unary minus (also repeated) and spaces. Print its value, one per line. Division drops the fraction, towards zero. * and / go before + and -, and equal ones go from left to right. If a line is not a valid expression or divides by zero, print `error` for it." + IO,
    [([], "1 + 2 * 3\n(1+2)*3\n10 - 4 - 3\n100 / 7 / 2\n", {}), ([], "-7 / 2\n7 / -2\n--5\n-(3 - 10) * 2\n2 * -3\n", {}), ([], "1 / 0\n(1 + 2\n1 +\n5 5\n)\n4 / (2 - 2)\n3\n", {}), ([], "((((9))))*2-3*(4-(5+6))\n1-2-3-4*5/6\n", {})]),
 "lru": (lru, "Cache simulator. `app SIZE` simulates a cache that keeps at most SIZE keys and drops the least recently used. Each line of the input is `get KEY` or `put KEY VALUE`. A `get` prints the value, or `-` if the key is not there. A `put` that makes the cache drop a key prints `evict KEY`, and otherwise prints nothing. Both `get` of a key that is there and `put` count as a use." + IO,
    [(["2"], "put a 1\nput b 2\nget a\nput c 3\nget b\nget c\nput a 9\nget a\n", {}), (["3"], cmds(80), {}), (["1"], cmds(30), {}), (["5"], cmds(120), {})]),
 "maze": (maze, "Maze. The input is a map: `#` is a wall, `.` is free, `S` is the start and `E` the end. Moves go up, down, left and right. Print the fewest moves from S to E, or `no way`. Lines can have different lengths; outside of a line there is wall." + IO,
    [([], "S..\n##.\nE..\n", {}), ([], "S#E\n", {}), ([], grid(30, 40, .25), {}), ([], grid(12, 50, .2), {}), ([], "S....\n.##\n....E\n", {}), ([], grid(150, 150, .15), {})]),
 "jget": (jget, "JSON reader. `app PATH` reads a JSON document and prints the value at PATH, such as `a.b[1].c`: names separated by dots, and `[n]` for a position in an array from 0. A string is printed as its text, without quotes; numbers here are integers; `true`, `false` and `null` as they are; an array as `array N` and an object as `object N`, with how many elements it has. If there is nothing at that path, print `missing`." + IO,
    [([p], J, {}) for p in ("a.b[1].c", "a.b", "a", "a.b[2][1]", "a.b[9]", "a.x.y", "n", "ok", "a.d", "s", "n[0]")]),
 "topo": (topo, "Build order. Each line of the input is `name: dependency dependency ...`, and can have no dependencies. Print every name, also those that only appear as dependencies, one per line, in an order where each comes after its dependencies; when several could come next, the first in alphabetical order goes. If there is a cycle, print only `cycle`." + IO,
    [([], "app: lib net\nlib: core\nnet: core\n", {}), ([], "a: b\nb: a\n", {}), ([], "".join(f"m{i:02}: " + " ".join(f"m{j:02}" for j in R.sample(range(i), min(i, R.randint(0, 3)))) + "\n" for i in R.sample(range(30), 30)), {}), ([], "z:\ny:\nx: z\n", {})]),
 "tree": (tree, "Folder totals. `app FOLDER` walks FOLDER and everything inside it, and adds up its files by extension. Print a line `extension count bytes` for each, the most bytes first and, with the same bytes, in alphabetical order. The extension is what follows the last dot of the file's name; a name without a dot, or whose only dot is the first character, counts as `none`. Folders themselves don't count. Print the result to standard output, ending with a newline.",
    [(["data"], "", {"data/a.txt": "hello", "data/b.md": "x" * 40, "data/sub/c.txt": "world!!", "data/sub/deep/.env": "K", "data/sub/deep/Makefile": "all:\n", "data/x.tar.gz": "zz"}),
     (["data"], "", {f"data/{'/'.join(R.choice('pq') for _ in range(R.randint(0,4)))}/f{i}.{R.choice(['c','h','py'])}".replace("//", "/"): "y" * R.randint(0, 900) for i in range(60)})]),
}

# Only to try the scripts: it doesn't count.
WARM = (lambda a, s, f: "\n".join(sorted(set(s.split()))), "Print the different words of the input, sorted by bytes, one per line." + IO, [([], "b a b\nc a\n", {})])
