"""The judge itself: a Blood program that is right for one task passes there and fails in another."""
import sys, tempfile; sys.argv = ["run.py", "a=/bin/true", "b=/bin/true", "--out", tempfile.mkdtemp(prefix="jt-out-", dir="/tmp")]
import run, pathlib
w = pathlib.Path(tempfile.mkdtemp(prefix="jt-", dir="/tmp")); (w / "src").mkdir()
(w / "package.blood").write_text('Package { name: "app", entry: "app.main", toolchain: "0.0.28" }\n')
print("nothing:", run.judge(w, "lru"))
(w / "src/main.blood").write_text('namespace app;\n\npub fn main() fails { std.sys.IoError } {\n    provide { std.sys.Host } { std.sys.Stdio.write_out("6\\n")? }\n}\n')
print("always 6:", run.judge(w, "maze"), run.judge(w, "lru"))
import shutil; shutil.rmtree(w)
