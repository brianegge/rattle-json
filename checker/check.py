#!/usr/bin/env python3
"""Compares JSON packages with the proved program `json`. Usage: checker/check.py [--memory] SEED FOLDER:MODULE...

Run `bazel build //json` first. Each package runs only in the sandbox (sandbox.py), with --memory
under a checker of memory errors, for which memory/build.py has to build it. The documents are those of
tests/compare.py. Where `json` accepts a document, a package should read the same value and write the same bytes.
Where it refuses one that is still JSON, its own limits are the reason (64-bit integers, 254 levels, no lone
surrogates or infinite floats), so the package is not blamed. There it is compared with the first package given.
"""
import collections, concurrent.futures, json, os, pathlib, random, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tests")]
import compare, sandbox

sys.set_int_max_str_digits(0)
sys.setrecursionlimit(10_000)
MEMORY = "--memory" in sys.argv
CRASHES = 20  # After so many the rest is not run.


def proved(data):
    """What the proved program writes for the bytes, or None if it refuses them."""
    run = subprocess.run([compare.PROGRAM], input=data, capture_output=True)
    if run.returncode not in (0, 2):
        raise RuntimeError(f"json stopped with {run.returncode} on {data[:200]}")
    return run.stdout if run.returncode == 0 else None


def python(data):
    try:
        return json.loads(data.decode("utf-8"), parse_constant=compare.refuse), True
    except (ValueError, RecursionError, compare.Refused):
        return None, False


def reference(data):
    """(the value's text or None, the bytes to write or None, whether it is JSON)"""
    text = proved(data)
    value, valid = python(data)
    if text is None:
        return None, None, valid
    value = json.loads(text)  # Of equal keys, the last counts.
    return json.dumps(value), proved(json.dumps(value).encode()), True


def answers(folder, module, documents):
    """What the package says of each document, and "crashed" for one that ends its process."""
    found, crashes = [], 0
    while len(found) < len(documents) and crashes < CRASHES:
        rest = documents[len(found):]
        run = sandbox.run(HERE / "runner.py", folder, module, memory=MEMORY, capture_output=True,
                          input=b"".join(len(it).to_bytes(8, "little") + it for it in rest))
        lines = run.stdout.split(b"\n")
        if lines[0] != b"ready":
            sys.exit(f"{module} did not start: {run.stderr.decode(errors='replace')[-2000:]}")
        done = [json.loads(it) for it in lines[1:-1]]
        found += done
        if len(done) < len(rest):
            found.append({"crashed": sandbox.report(run)})
            crashes += 1
    if len(found) < len(documents):
        print(f"{module}: stopped after {CRASHES} crashes, {len(documents) - len(found)} documents not run")
    return found + [{"skipped": True}] * (len(documents) - len(found))


def misread(answer, value):
    if "refused" in answer:
        return ["refuses JSON"]
    return ["reads another value"] if answer["read"] != value else []


def miswritten(answer, value, written):
    if "unwritten" in answer:
        return ["can't write a value"]
    data = answer.get("written", "").encode("latin-1")
    if data == written:
        return []
    again = proved(data)
    same = again is not None and json.dumps(json.loads(again)) == value
    return ["writes the same value in other bytes" if same else "writes another value"]


def judge(answer, wanted, first):
    """The kinds of difference between a package's answer and the proved one."""
    if "skipped" in answer:
        return []
    if "crashed" in answer:
        return ["crashed"]
    value, written, valid = wanted
    if value is None and not valid:
        return ["accepts what is not JSON"] if "read" in answer else []
    if value is None:
        same = answer.get("read") == first.get("read") and answer.get("written") == first.get("written")
        return [f"(beyond json's limits: {'as' if same else 'not as'} the first package)"]
    return misread(answer, value) + miswritten(answer, value, written)


def show(module, kinds):
    """Prints how often each kind of difference was found, with the shortest documents."""
    print(f"\n{module}: " + ("no differences" if all(it[0] == "(" for it in kinds) else "DIFFERS"))
    for kind, cases in sorted(kinds.items()):
        print(f"  {kind}: {len(cases)}")
        if kind[0] != "(" or "not" in kind:
            for data, answer, want in sorted(cases, key=lambda it: len(it[0]))[:4]:
                print("     ", data[:80], "->", str(answer)[:260], "| wanted", str(want)[:120])


def main():
    sandbox.prepare()
    packages = [it for it in sys.argv[1:] if it != "--memory"]
    seed, packages = int(packages[0]), [it.rsplit(":", 1) for it in packages[1:]]
    documents = [it for _, group in compare.groups(random.Random(seed)) for it in group]
    with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        wanted = list(pool.map(reference, documents))
        print(f"seed {seed}: {len(documents)} documents, {sum(it[0] is not None for it in wanted)} accepted by json")
        first = None
        with concurrent.futures.ThreadPoolExecutor(5) as few:
            everything = list(few.map(lambda it: answers(*it, documents), packages))
        for (_, module), got in zip(packages, everything):
            first = first or got
            kinds = collections.defaultdict(list)
            for data, answer, want, found in zip(documents, got, wanted, pool.map(judge, got, wanted, first)):
                for kind in found:
                    kinds[kind].append((data, answer, want))
            show(module, kinds)


main()
