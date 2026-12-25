#!/usr/bin/env python3
"""Looks for memory errors where a package calls back into Python, and for leaks. Needs packages built by memory/build.py.

Usage: checker/changing.py SEED COUNT FOLDER:MODULE...   It starts itself in the sandbox (sandbox.py). Three tests:

change   `dumps` calls Python code (a `default` function, a time zone's `utcoffset`), which changes or frees what is
         being written: lists, dicts, dataclasses, NumPy arrays
threads  the same, while three other threads read, write and change the same objects
leaks    `dumps` and `loads`, also when they fail, again and again: is more memory in use afterwards?

Any answer or exception is right here. Only a memory error, a crash or a leak counts.
"""
import collections, concurrent.futures, ctypes, dataclasses, datetime, gc, importlib, json, os, pathlib, random, sys, threading

TESTS = "change", "threads", "leaks"


class Hook:
    """An object that packages hand to `default`."""


class Zone(datetime.tzinfo):
    """A time zone that runs code when it is asked for its offset."""
    def __init__(self, act): self.act = act
    def utcoffset(self, _):
        self.act()
        return datetime.timedelta(hours=1)
    def dst(self, _): return None
    def __deepcopy__(self, _): return self


@dataclasses.dataclass
class Record:
    a: object
    b: object
    c: object


class Changer:
    """Random nested objects, and an action that changes one of them."""
    def __init__(self, rng, np):
        self.rng, self.np, self.known, self.left, self.calls = rng, np, [], 60, 0
        self.top = self.make(4)

    def leaf(self):
        rng = self.rng
        return rng.choice([lambda: "text %d" % rng.getrandbits(40), lambda: rng.getrandbits(60), lambda: rng.random(), lambda: Hook(),
                           lambda: Hook(), lambda: datetime.datetime(2026, 1, 1, tzinfo=Zone(self.act)),
                           lambda: self.np.arange(rng.randrange(1, 9))])()

    def make(self, depth):
        rng = self.rng
        if not depth or rng.random() < 0.3:
            return self.leaf()
        inside = [self.make(depth - 1) for _ in range(rng.choice([1, 2, 4, 9]))]
        kind = rng.randrange(4)
        if kind < 2:
            it = inside
        elif kind == 2:
            it = {"key %d" % rng.getrandbits(40): x for x in inside}
        else:
            it = Record(*(inside * 3)[:3])
        self.known.append(it)
        return it

    def act(self):
        rng, self.left = self.rng, self.left - 1
        if self.left < 0 or not self.known:
            return
        it, way = rng.choice(self.known), rng.randrange(7)
        try:
            if isinstance(it, list):
                [it.clear, lambda: it.pop(), lambda: it.extend([self.leaf()] * 50), lambda: it.__setitem__(slice(None), [str(rng.random())]),
                 lambda: it.pop(0), lambda: it.reverse(), lambda: it.__setitem__(rng.randrange(len(it)), None)][way]()
            elif isinstance(it, dict):
                key = rng.choice(list(it) or [""])
                [it.clear, lambda: it.pop(key), lambda: it.update({str(rng.random()): 1 for _ in range(50)}), lambda: it.__setitem__(key, str(rng.random())),
                 lambda: (it.pop(key), it.update({str(rng.random()): 2})), lambda: it.popitem(), lambda: it.__setitem__(key, None)][way]()
            else:
                name = rng.choice("abc")
                [it.__dict__.clear, lambda: delattr(it, name), lambda: setattr(it, name, str(rng.random())), lambda: setattr(it, "new", [1]),
                 lambda: setattr(it, name, None), lambda: it.__dict__.update({str(rng.random()): 3 for _ in range(40)}), lambda: setattr(it, name, [])][way]()
        except (IndexError, KeyError, AttributeError, ValueError):
            pass
        if rng.random() < 0.02:
            gc.collect()

    def default(self, _):
        self.act()
        self.calls += 1
        if self.rng.random() < 0.05 or self.calls > 300:  # Some objects would otherwise expand for ever.
            raise ValueError("on purpose")
        return self.rng.choice([None, "new text %d" % self.rng.getrandbits(40), [1, 2], self.rng.choice(self.known or [0])])


def options(rng, package):
    names = ["OPT_INDENT_2", "OPT_NON_STR_KEYS", "OPT_SERIALIZE_NUMPY", "OPT_SORT_KEYS", "OPT_PASSTHROUGH_DATACLASS", "OPT_PASSTHROUGH_SUBCLASS"]
    option = 0
    for it in rng.sample(names, rng.randrange(4)):
        option |= getattr(package, it, 0)
    return option


def attempt(action):
    try:
        return action()
    except Exception:
        return None


def change(rng, np, package):
    it = Changer(rng, np)
    attempt(lambda: package.dumps(it.top, it.default, options(rng, package)))


def threads(rng, np, package):
    it = Changer(rng, np)
    it.left = 400
    choices = [options(rng, package) for _ in range(4)]
    def work(option):
        for _ in range(6):
            data = attempt(lambda: package.dumps(it.top, it.default, option))
            if data:
                attempt(lambda: package.loads(data))
            it.act()
    running = [threading.Thread(target=work, args=(option,)) for option in choices]
    for each in running: each.start()
    for each in running: each.join()


def leaks(rng, np, package):
    import values
    in_use = ctypes.CDLL(None).__sanitizer_get_current_allocated_bytes
    in_use.restype = ctypes.c_size_t
    it = values.value(rng, np, package, rng.randrange(4))
    default, option = values.default if rng.random() < 0.6 else None, options(rng, package)
    data = attempt(lambda: package.dumps(it, default, option)) or b'{"a": [1.5, "text", null, "\\u00e9"], "b": 1}'
    if rng.random() < 0.5:  # Broken, so that `loads` stops halfway
        at = rng.randrange(len(data) + 1)
        data = data[:at] + rng.choice([b"", b"\xff", b"]", b"}", b"\\", b'"', b"1"]) + data[at + 1:]
    actions = ("dumps", lambda: package.dumps(it, default, option)), ("loads", lambda: package.loads(data))
    for name, action in actions:
        def grown(times):
            gc.collect()
            before = in_use()
            for _ in range(times):
                attempt(action)
            gc.collect()
            return in_use() - before
        grown(20)
        if grown(50) >= 50 * 8 and grown(200) >= 200 * 8 and grown(4000) >= 0 and grown(2000) >= 2000 * 8:  # A cache stops growing.
            return f"{name} leaks about {grown(2000) // 2000} bytes each time: {(repr(it) if name == 'dumps' else repr(data))[:200]} {option}"


def inside(name, test, seed, first, last):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    import numpy as np
    np.seterr(all="ignore")
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    sys.path[:0] = ["/package", "/"]
    sys.setswitchinterval(1e-6)
    package = importlib.import_module(name)
    print("ready", file=out, flush=True)
    for turn in range(first, last):
        print(json.dumps(globals()[test](random.Random(f"{seed} {turn}"), np, package)), file=out, flush=True)


def run(folder, module, test, seed, count):
    """The memory errors and leaks: (turn, what)"""
    import sandbox
    found, turn, crashes = [], 0, 0
    limits = [it for it in sandbox.LIMITS if not it.startswith("--timeout")] + ["--timeout=45"]
    while turn < count and crashes < 12:
        ended = sandbox.run(__file__, folder, "inside", module, test, str(seed), str(turn), str(count), limits=limits, memory=True, capture_output=True,
                            beside=[pathlib.Path(__file__).resolve().parent / "values.py"])
        lines = ended.stdout.split(b"\n")
        if lines[0] != b"ready":
            sys.exit(f"{module} did not start: {ended.stderr.decode(errors='replace')[-2000:]}")
        start = turn
        for line in lines[1:-1]:
            if json.loads(line):
                found.append((turn, json.loads(line)))
            turn += 1
        if ended.returncode == 255 and turn > start:  # Out of time, so go on in a new container
            continue
        if turn < count:
            found.append((turn, sandbox.report(ended)))
            turn, crashes = turn + 1, crashes + 1
    return found, turn


def main():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    seed, count, packages = int(sys.argv[1]), int(sys.argv[2]), [it.rsplit(":", 1) for it in sys.argv[3:]]
    jobs = [(*it, test) for it in packages for test in TESTS]
    with concurrent.futures.ThreadPoolExecutor(7) as pool:
        share = {"change": 1, "threads": 20, "leaks": 10}
        waiting = {pool.submit(run, *it, seed, count // share[it[2]]): it for it in jobs}
        bad = False
        for done in concurrent.futures.as_completed(waiting):
            (_, module, test), (found, turns) = waiting[done], done.result()
            bad |= bool(found)
            print(f"{module} {test}: {len(found)} found in {turns} turns", flush=True)
            for turn, what in found[:4]:
                print(f"    turn {turn}: {what}", flush=True)
    return bad


if __name__ == "__main__":
    sys.exit(inside(*sys.argv[2:5], int(sys.argv[5]), int(sys.argv[6])) if sys.argv[1] == "inside" else main())
