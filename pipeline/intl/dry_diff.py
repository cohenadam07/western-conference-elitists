"""dry_diff.py — what a dry refresh would change, value by value (cloud_run.sh dry).

For each public/intl file the refresh modified, the JSON paths whose values differ from the committed file,
with both values: so a pull request's dry run shows *why* the cloud's merge build differs from the Mac's full
build (new source data, or arithmetic), instead of only which files. Derived numbers only, as published.

    python3 pipeline/intl/dry_diff.py [max paths per file]
"""
import gzip
import json
import subprocess
import sys

N = int(sys.argv[1]) if len(sys.argv) > 1 else 12


def walk(a, b, path, out):
    if len(out) >= 400:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            walk(a.get(k), b.get(k), f"{path}.{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append((path, a, b))


def label(obj, path):
    """players[i] -> players[i](name), so a reader sees who."""
    try:
        if ".players[" in path:
            i = int(path.split(".players[")[1].split("]")[0])
            return path.replace(f".players[{i}]", f".players[{i}]({obj['players'][i].get('name')})", 1)
    except Exception:  # noqa
        pass
    return path


def main():
    files = subprocess.run(["git", "diff", "--name-only", "--", "public/intl"], capture_output=True, text=True).stdout.split()
    print(f"dry diff: {len(files)} changed file(s)")
    for f in files:
        old = subprocess.run(["git", "show", f"HEAD:{f}"], capture_output=True).stdout
        try:
            a = json.loads(gzip.decompress(old) if f.endswith(".gz") else old)
            b = json.load(gzip.open(f) if f.endswith(".gz") else open(f))
        except Exception as e:  # noqa
            print(f"  {f}: not comparable ({e})")
            continue
        out = []
        walk(a, b, "", out)
        mag = [abs(y - x) for _, x, y in out if isinstance(x, (int, float)) and isinstance(y, (int, float))]
        print(f"  {f}: {len(out)}{'+' if len(out) >= 400 else ''} value(s) differ"
              + (f"; largest numeric change {max(mag):.6g}" if mag else ""))
        for p, x, y in out[:N]:
            print(f"    {label(b, p)}: {json.dumps(x)[:80]} -> {json.dumps(y)[:80]}")


if __name__ == "__main__":
    main()
