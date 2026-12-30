# Performance

Measured with a local mock model, so this is **the cost of the program alone**, with no network and no model. M1 Max, medians of 7 runs (3 for the rows with 8 processes or threads and for the UI), alternating pi and pib because the machine was heavily loaded (load average 120–220). pi 1.12.0 on Node 24; pi 1.5.0 performs almost the same as pi 1.12.0. Memory is resident size, shared system libraries included.

## Over `https`, as with a real provider

| Scenario | pi | pib |
|---|---|---|
| One turn (`-p`) | 435 ms · 145 MB | 37 ms · 10 MB |
| Reply of 20,000 chunks | 828 ms · 239 MB | 107 ms · 14 MB |
| 30 `read` calls | 1206 ms (23 ms/call) · 295 MB | 521 ms (16 ms/call) · 36 MB |
| 30 `bash` calls | 939 ms (16 ms/call) · 183 MB | 282 ms (8 ms/call) · 11 MB |
| Resume 803 messages | 388 ms · 152 MB | 48 ms · 21 MB |
| 8 processes at once | 1971 ms · 1303 MB | 1196 ms · 80 MB |
| Main + 8 threads | — | 1268 ms · 99 MB |

TLS comes from libcurl, because Blood's own is unaudited; pib speaks HTTP/1.1 over it and keeps the connection open between requests, so only the first one pays for the handshake. Against real servers (rejected requests with an invalid key, so no model time) the first request took 280–460 ms and the next ones about 90–120 ms.

libcurl adds about 4 MB to each process's resident size, most of it shared between processes: an idle session's private memory is 1.7 MB.

## Over `http`

| Scenario | pi | pib |
|---|---|---|
| `--version` | 207 ms · 128 MB | 9 ms · 6 MB |
| One turn (`-p`) | 302 ms · 142 MB | 10 ms · 8 MB |
| Reply of 20,000 chunks | 557 ms · 234 MB | 55 ms · 9 MB |
| 30 `read` calls | 805 ms (15 ms/call) · 283 MB | 227 ms (7 ms/call) · 34 MB |
| 30 `bash` calls | 573 ms (9 ms/call) · 178 MB | 172 ms (5 ms/call) · 8 MB |
| Resume 803 messages | 344 ms · 150 MB | 32 ms · 19 MB |
| RPC ready · idle memory | 307 ms · 133 MB | 8 ms · 7 MB |
| Idle UI | 144 MB | 14 MB |
| 8 processes at once | 2058 ms · 1288 MB | 1177 ms · 60 MB |
| Main + 8 threads | — | 1215 ms · 76 MB |

The binary is 1.5 MB; pi is 165 MB of `node_modules` plus 122 MB of Node.

With `--engine pi`, 8 threads take 4.4 s and 1.5 GB (a single, earlier measurement): the hub weighs almost nothing, each pi is the expensive part.

## Repeating the measurements

```sh
python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib          # add --tls for https
```

Saved results are in `bench/results/`.
