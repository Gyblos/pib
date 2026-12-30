#!/usr/bin/env python3
"""Runs the same scenarios against pi and against pib (the Blood rewrite).

Every LLM call goes to mock-llm.mjs, so the numbers are the harness alone: no
network, no model, no cost. Each agent gets a throwaway config directory, so the
user's ~/.pi is never read or written. Every round runs all the agents once, in random
order, so a machine that gets busier or quieter affects all of them alike. The comparison
with the first agent comes with a 95% interval, and the result file keeps every sample.

    python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib [--only a,b] [--runs N] [--tls]

With --tls the mock serves https with a throwaway certificate, as a real provider would.
"""

import argparse
import json
import os
import platform
import pty
import random
import select
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from stats import bootstrap, ratio_text

HERE = os.path.dirname(os.path.abspath(__file__))
RSS_UNIT = 1 if platform.system() == "Darwin" else 1024


def scn(*steps, delay=0):
    return "<<SCN " + json.dumps({"steps": list(steps), "delay": delay}) + " SCN>>"


def make_certificate(folder):
    cert, key = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
                    "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                   check=True, capture_output=True)
    return cert, key


class Mock:
    def __init__(self, workdir, certificate=None):
        self.log = os.path.join(workdir, "requests.jsonl")
        self.flags = ["--log", self.log]
        if certificate:
            self.flags += ["--cert", certificate[0], "--key", certificate[1]]
        self.start("--port", "0")

    def start(self, *extra):
        self.proc = subprocess.Popen(["node", os.path.join(HERE, "mock-llm.mjs"), *self.flags, *extra],
                                     stdout=subprocess.PIPE, text=True)
        self.port = int(self.proc.stdout.readline().split()[1])

    def restart(self, *extra):
        """Starts again on the same port, with more flags."""
        self.close()
        self.start("--port", str(self.port), *extra)

    def requests(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def reset(self):
        if os.path.exists(self.log):
            os.remove(self.log)

    def close(self):
        self.proc.kill()
        self.proc.wait()


def make_config(root, url):
    agent_dir = os.path.join(root, "agent")
    os.makedirs(agent_dir, exist_ok=True)
    models = {"providers": {"mock": {
        "baseUrl": f"{url}/v1", "api": "openai-completions", "apiKey": "mock-key",
        "models": [{"id": "mock-model", "contextWindow": 10_000_000, "maxTokens": 100_000}],
    }}}
    with open(os.path.join(agent_dir, "models.json"), "w") as f:
        json.dump(models, f)
    # No auto-compaction and no retries: every scenario must do exactly the scripted work.
    with open(os.path.join(agent_dir, "settings.json"), "w") as f:
        json.dump({"compaction": {"enabled": False}, "defaultProvider": "mock", "defaultModel": "mock-model"}, f)
    return agent_dir


def environment(agent_dir):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PI_", "PIB_")) and "API_KEY" not in k}
    env.update(PI_CODING_AGENT_DIR=agent_dir, PIB_AGENT_DIR=agent_dir, PI_OFFLINE="1", TERM="xterm-256color")
    return env


def run(cmd, env, cwd, timeout=300, tree=False):
    """One run: wall and CPU time, peak RSS of the main process and, with `tree`, of all of them."""
    peak = [0]
    done = threading.Event()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started_epoch = time.time() * 1000
        started = time.perf_counter()
        proc = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                start_new_session=True)
        sampler = None
        if tree:
            sampler = threading.Thread(target=sample, args=([proc.pid], done, peak), daemon=True)
            sampler.start()
        killer = threading.Timer(timeout, lambda: os.killpg(proc.pid, signal.SIGKILL))
        killer.start()
        _, status, usage = os.wait4(proc.pid, 0)
        wall = (time.perf_counter() - started) * 1000
        killer.cancel()
        done.set()
        if sampler:
            sampler.join()
        proc.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        return {
            "wall_ms": wall,
            "cpu_ms": (usage.ru_utime + usage.ru_stime) * 1000,
            "rss_mb": usage.ru_maxrss * RSS_UNIT / 1e6,
            "tree_rss_mb": peak[0] / 1000,
            "code": proc.returncode,
            "stdout": out.read().decode("utf8", "replace"),
            "stderr": err.read().decode("utf8", "replace"),
            "started_epoch": started_epoch,
        }


def process_table():
    """pid -> (parent, RSS in KB, CPU seconds)"""
    text = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,rss=,time="], capture_output=True, text=True).stdout
    table = {}
    for line in text.splitlines():
        pid, ppid, rss, clock = line.split()
        seconds = 0.0
        for part in clock.replace("-", ":").split(":"):
            seconds = seconds * 60 + float(part)
        table[int(pid)] = (int(ppid), int(rss), seconds)
    return table


def tree_usage(roots):
    """(RSS in KB, CPU seconds, processes) of the trees under `roots`."""
    table = process_table()
    children = {}
    for pid, (ppid, _, _) in table.items():
        children.setdefault(ppid, []).append(pid)
    rss, cpu, count, stack = 0, 0.0, 0, list(roots)
    while stack:
        pid = stack.pop()
        if pid in table:
            rss += table[pid][1]
            cpu += table[pid][2]
            count += 1
        stack.extend(children.get(pid, []))
    return rss, cpu, count


def sample(roots, done, peak):
    while not done.is_set():
        peak[0] = max(peak[0], tree_usage(roots)[0])
        done.wait(0.02)


def medians(rows, *keys):
    out = {k: round(statistics.median(r[k] for r in rows), 2) for k in keys}
    out["runs"] = len(rows)
    return out


def timing(rows, **extra):
    out = medians(rows, "wall_ms", "cpu_ms", "rss_mb")
    if rows[0]["tree_rss_mb"]:  # sampled, so short-lived children can be missed
        extra["tree_rss_mb"] = round(statistics.median(r["tree_rss_mb"] for r in rows), 2)
    out["min_wall_ms"] = round(min(r["wall_ms"] for r in rows), 2)
    out.update(extra)
    return out


class Bench:
    """One agent with its own mock server and config. Each scenario method returns
    `(once, report)`: `once()` measures a single run, `report(rows)` sums them up."""

    def __init__(self, name, binary, tls=False):
        self.name = name
        self.binary = binary
        self.tls = tls
        self.root = os.path.realpath(tempfile.mkdtemp(prefix=f"bench-{name}-"))
        certificate = make_certificate(self.root) if tls else None
        self.mock = Mock(self.root, certificate)
        url = f"{'https' if tls else 'http'}://127.0.0.1:{self.mock.port}"
        self.env = environment(make_config(self.root, url))
        if certificate:  # trusted by libcurl (pib) and by Node (pi), and only by these runs
            self.env.update(CURL_CA_BUNDLE=certificate[0], NODE_EXTRA_CA_CERTS=certificate[0])
        self.cwd = os.path.join(self.root, "work")
        os.makedirs(self.cwd)
        with open(os.path.join(self.cwd, "big.txt"), "w") as f:
            f.write("".join(f"line {i:05d}: the quick brown fox jumps over the lazy dog\n" for i in range(2000)))
        with open(os.path.join(self.cwd, "small.txt"), "w") as f:
            f.write("".join(f"row {i}\n" for i in range(200)))
        self.help = run([binary, "--help"], self.env, self.cwd)["stdout"]

    def close(self):
        self.mock.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def base(self, *extra):
        return [self.binary, "--provider", "mock", "--model", "mock-model", *extra]

    def checked(self, cmd, requests=None, **kwargs):
        self.mock.reset()
        result = run(cmd, self.env, self.cwd, **kwargs)
        seen = self.mock.requests()
        if result["code"] != 0:
            raise RuntimeError(f"exit {result['code']}: {result['stderr'][-2000:] or result['stdout'][-2000:]}")
        if requests is not None and len(seen) != requests:
            raise RuntimeError(f"expected {requests} LLM requests, saw {len(seen)}: "
                               f"{result['stderr'][-1500:] or result['stdout'][-1500:]}")
        result["requests"] = seen
        return result

    # ---- scenarios -----------------------------------------------------------

    def version(self):
        return (lambda: self.checked([self.binary, "--version"])), timing

    def bare_node(self):
        """What starting Node costs before pi loads anything: the floor for any program written on it."""
        with open(self.binary, "rb") as f:
            if b"node" not in f.readline(100):
                return None
        return (lambda: self.checked(["node", "-e", "0"])), timing

    def one_turn(self):
        cmd = self.base("-p", "--no-session", scn({"n": 20}))

        def once():
            row = self.checked(cmd, requests=1)
            assert "w19" in row["stdout"], row["stdout"][:500]
            row["first_request_ms"] = row["requests"][0]["t"] - row["started_epoch"]
            return row

        return once, lambda rows: timing(rows, **medians(rows, "first_request_ms"))

    def stream_20k(self):
        cmd = self.base("-p", "--no-session", scn({"n": 20000, "size": 5}))

        def once():
            row = self.checked(cmd, requests=1)
            assert "w19999" in row["stdout"]
            return row

        return once, timing

    def tool_loop(self, tool, args, count):
        cmd = self.base("-p", "--no-session", scn(*[{"tool": tool, "args": args}] * count))

        def once():
            row = self.checked(cmd, requests=count + 1)
            results = row["requests"][-1]["toolResults"]
            assert results and not results[0]["isError"], results
            row["ms_per_call"] = (row["requests"][-1]["t"] - row["requests"][0]["t"]) / count
            row["result_bytes"] = len(results[-1]["text"])
            return row

        return once, lambda rows: timing(rows, **medians(rows, "ms_per_call", "result_bytes"))

    def read_x30(self):
        return self.tool_loop("read", {"path": "big.txt"}, 30)

    def bash_x30(self):
        return self.tool_loop("bash", {"command": "echo ok"}, 30)

    def resume_large(self):
        """Resume a ~2 MB session with 800+ messages and take one turn."""
        sessions = os.path.join(self.root, "sessions")
        os.makedirs(sessions)
        steps = [{"tool": "read", "args": {"path": "small.txt"}}] * 400
        self.checked(self.base("-p", "--session-dir", sessions, scn(*steps)), requests=401, timeout=900)
        files = [os.path.join(d, f) for d, _, names in os.walk(sessions) for f in names if f.endswith(".jsonl")]
        assert len(files) == 1, files
        with open(files[0], "rb") as f:
            saved = f.read()
        copy = os.path.join(sessions, "resume.jsonl")

        def once():
            with open(copy, "wb") as f:  # every run resumes the same history
                f.write(saved)
            row = self.checked(self.base("-p", "--session", copy, scn({"n": 5})), requests=1)
            row["first_request_ms"] = row["requests"][0]["t"] - row["started_epoch"]
            row["history_messages"] = row["requests"][0]["messages"]
            return row

        def report(rows):
            return timing(rows, **medians(rows, "first_request_ms", "history_messages"),
                          session_mb=round(len(saved) / 1e6, 2))

        return once, report

    def rpc_ready(self):
        """Time until an RPC process answers, and what it weighs while idle."""

        def once():
            started = time.perf_counter()
            proc = subprocess.Popen(self.base("--mode", "rpc", "--no-session"), env=self.env, cwd=self.cwd,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                proc.stdin.write(b'{"id":"1","type":"get_state"}\n')
                proc.stdin.flush()
                while True:
                    line = proc.stdout.readline()
                    assert line, "rpc closed early"
                    if json.loads(line).get("command") == "get_state":
                        break
                ready = (time.perf_counter() - started) * 1000
                time.sleep(0.5)
                return {"ready_ms": ready, "idle_rss_mb": tree_usage([proc.pid])[0] / 1000}
            finally:
                proc.stdin.close()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

        return once, lambda rows: medians(rows, "ready_ms", "idle_rss_mb")

    def tui_idle(self):
        """The interactive screen left alone: resident memory and CPU used over 5 seconds."""

        def once():
            pid, fd = pty.fork()
            if pid == 0:
                os.chdir(self.cwd)
                os.environ.clear()
                os.environ.update(self.env)
                os.execv(self.binary, self.base("--no-session"))

            def drain(seconds):
                end, seen = time.time() + seconds, 0
                while time.time() < end:
                    if select.select([fd], [], [], 0.05)[0]:
                        try:
                            data = os.read(fd, 65536)
                        except OSError:
                            break
                        seen += len(data)
                return seen

            try:
                assert drain(4) > 0, "the screen drew nothing"
                _, cpu_before, _ = tree_usage([pid])
                drain(5)
                rss, cpu_after, processes = tree_usage([pid])
                assert processes > 0, "the interactive process exited"
                return {"idle_rss_mb": rss / 1000, "idle_cpu_ms_per_5s": (cpu_after - cpu_before) * 1000,
                        "processes": processes}
            finally:
                # Keep reading while it shuts down: on macOS a process does not finish exiting
                # while its terminal output is unread.
                try:
                    os.killpg(pid, signal.SIGTERM)
                    drain(0.5)
                    os.close(fd)
                    os.killpg(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):  # macOS answers EPERM for a zombie
                    pass
                os.waitpid(pid, 0)

        return once, lambda rows: medians(rows, "idle_rss_mb", "idle_cpu_ms_per_5s", "processes")

    def parallel_8(self):
        """8 independent processes streaming at the same time: threads without a main session."""
        cmd = self.base("-p", "--no-session", scn({"n": 200}, delay=5))

        def once():
            done, peak = threading.Event(), [0]
            started = time.perf_counter()
            procs = [subprocess.Popen(cmd, env=self.env, cwd=self.cwd, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(8)]
            sampler = threading.Thread(target=sample, args=([p.pid for p in procs], done, peak), daemon=True)
            sampler.start()
            assert all(p.wait(300) == 0 for p in procs)
            wall = (time.perf_counter() - started) * 1000
            done.set()
            sampler.join()
            return {"wall_ms": wall, "peak_rss_mb": peak[0] / 1000}

        return once, lambda rows: medians(rows, "wall_ms", "peak_rss_mb")

    def threads_8(self):
        """One main session that spawns 8 threads doing the same work as parallel_8 and waits."""
        if "--threads" not in self.help:
            return None
        task = scn({"n": 200}, delay=5)
        spawn = [{"tool": "thread_spawn", "args": {"task": task, "name": f"t{i}"}} for i in range(8)]
        main = scn({"parallel": spawn}, {"tool": "thread_wait", "args": {}}, {"text": "all done"})
        cmd = self.base("-p", "--no-session", "--threads", "--max-threads", "8", main)

        def once():
            row = self.checked(cmd, requests=11, tree=True)
            assert "all done" in row["stdout"], row["stdout"][-500:]
            return row

        def report(rows):
            return medians(rows, "wall_ms") | {"peak_rss_mb": round(statistics.median(r["tree_rss_mb"] for r in rows), 2)}

        return once, report


SCENARIOS = ["bare_node", "version", "one_turn", "stream_20k", "read_x30", "bash_x30", "resume_large", "rpc_ready",
             "tui_idle", "parallel_8", "threads_8"]
RUNS = {"tui_idle": 3, "parallel_8": 7, "threads_8": 7}
COMPARED = ["wall_ms", "cpu_ms", "rss_mb", "first_request_ms", "ms_per_call", "ready_ms", "idle_rss_mb", "idle_cpu_ms_per_5s", "peak_rss_mb"]
NO_WARMUP = {"tui_idle"}


def measure(benches, scenario, runs, rng):
    """(name -> summary, name -> samples), the agents taking turns."""
    plans, results = {}, {}
    for bench in benches:
        try:
            plan = getattr(bench, scenario)()
            if plan is None:
                continue
            if scenario not in NO_WARMUP:
                plan[0]()
            plans[bench.name] = plan
        except Exception as error:  # report and go on: one broken scenario must not hide the rest
            results[bench.name] = {"error": str(error)[:2000]}
    rows = {name: [] for name in plans}
    for _ in range(min(runs, RUNS.get(scenario, runs))):
        order = rng.sample(list(plans), len(plans))
        for name in order:
            if name in results:
                continue
            try:
                rows[name].append(plans[name][0]())
            except Exception as error:
                results[name] = {"error": str(error)[:2000]}
    for name, (_, report) in plans.items():
        if name not in results:
            results[name] = report(rows[name])
    keep = lambda row: {k: round(row[k], 3) for k in COMPARED if k in row}
    return results, {name: [keep(r) for r in rows[name]] for name in plans if "error" not in results[name]}


def compare(samples, base):
    """name -> metric -> (base / name, low, high), over the medians of rounds that ran both."""
    out = {}
    for name in samples:
        if name == base or base not in samples:
            continue
        rounds = list(zip(samples[base], samples[name]))
        for key in COMPARED:
            if not all(key in a and key in b for a, b in rounds) or not statistics.median(b[key] for _, b in rounds):
                continue
            middle = lambda groups, key=key: (statistics.median(a[key] for a, _ in groups[0])
                                              / max(statistics.median(b[key] for _, b in groups[0]), 1e-6))
            out.setdefault(name, {})[key] = [round(v, 3) for v in bootstrap([rounds], middle)]
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", action="append", required=True, help="name=/path/to/binary")
    parser.add_argument("--only", default="")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--out", default=os.path.join(HERE, "results", "latest.json"))
    parser.add_argument("--tls", action="store_true", help="serve the mock over https")
    args = parser.parse_args()
    wanted = args.only.split(",") if args.only else SCENARIOS
    benches = []
    for spec in args.agent:
        name, binary = spec.split("=", 1)
        benches.append(Bench(name, os.path.abspath(os.path.expanduser(binary)), args.tls))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    report = {"machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs", "tls": args.tls,
              "date": time.strftime("%Y-%m-%d %H:%M"), "load_at_start": [round(x, 1) for x in os.getloadavg()],
              "scenarios": {}, "comparison": {}, "samples": {}}
    rng = random.Random(7)
    failed = False
    try:
        for scenario in wanted:
            results, samples = measure(benches, scenario, args.runs, rng)
            report["scenarios"][scenario], report["samples"][scenario] = results, samples
            report["comparison"][scenario] = compare(samples, benches[0].name)
            for name, summary in results.items():
                failed |= "error" in summary
                print(f"{scenario:13} {name:8} {json.dumps(summary)}", flush=True)
            for name, metrics in report["comparison"][scenario].items():
                for key, interval in metrics.items():
                    print(f"  {key:19} {ratio_text(interval, benches[0].name, name)}", flush=True)
            report["load_at_end"] = [round(x, 1) for x in os.getloadavg()]
            with open(args.out, "w") as f:
                json.dump(report, f)
    finally:
        for bench in benches:
            bench.close()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
