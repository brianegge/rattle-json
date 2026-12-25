#!/usr/bin/env python3
"""Compares orjson and its replacements on random Python values that JSON documents don't give: dates, NumPy, dataclasses,
enums, subclasses, options and so on. Nothing here is proved: the first package given is the reference.

Usage: checker/values.py [--memory] SEED COUNT FOLDER:MODULE...   It starts itself in the sandbox (sandbox.py).
"""
import collections, dataclasses, datetime, enum, importlib, json, os, pathlib, random, sys, typing, uuid

COMMON = ["OPT_APPEND_NEWLINE", "OPT_INDENT_2", "OPT_NAIVE_UTC", "OPT_NON_STR_KEYS", "OPT_OMIT_MICROSECONDS",
          "OPT_PASSTHROUGH_DATACLASS", "OPT_PASSTHROUGH_DATETIME", "OPT_PASSTHROUGH_SUBCLASS", "OPT_SERIALIZE_NUMPY",
          "OPT_SORT_KEYS", "OPT_STRICT_INTEGER", "OPT_UTC_Z"]


class Text(str): pass
class Whole(int): pass
class Table(dict): pass
class Row(list): pass
class Other:
    def __init__(self, inside): self.inside = inside
class Colour(enum.Enum):
    RED = "red"
    ONE = 1
    HALF = 0.5
    BOTH = (1, "two")
class Level(enum.IntEnum):
    LOW = 1
Point = collections.namedtuple("Point", "x y")

@dataclasses.dataclass
class Plain:
    name: typing.Any
    value: typing.Any = None
    _hidden: int = 1
    kind: typing.ClassVar[int] = 3

@dataclasses.dataclass(slots=True, frozen=True)
class Slotted:
    a: typing.Any
    b: typing.Any


def text(rng):
    letters = ['"', "\\", "\n", "\0", "\x7f", "é", "€", "\uffff", "😀", "a", "b", "z", " "] + (["\ud800"] if rng.random() < 0.02 else [])
    return "".join(rng.choice(letters) for _ in range(rng.choice([0, 1, 2, 7, 8, 15, 16, 17, 31, 32, 33, 63, 64, 65, 200, 1100])))


def number(rng):
    return rng.choice([0, -1, 2**31, 2**53 - 1, 2**53, -2**53, 2**63 - 1, 2**63, 2**64 - 1, 2**64, -2**63, -2**63 - 1, 10**30,
                       rng.getrandbits(rng.randrange(1, 66)), 0.0, -0.0, 1.5, float("nan"), float("inf"), 5e-324, 1e16, rng.uniform(-1e6, 1e6)])


def zone(rng):
    minutes = rng.choice([0, 60, -300, 330, 1439, -1439, rng.randrange(-1439, 1440)])
    return rng.choice([None, datetime.timezone.utc, datetime.timezone(datetime.timedelta(minutes=minutes)),
                       datetime.timezone(datetime.timedelta(seconds=rng.randrange(-86399, 86400)))])


def time(rng):
    day = datetime.date(rng.choice([1, 999, 1000, 1970, 2026, 9999]), rng.randint(1, 12), rng.randint(1, 28))
    hour = datetime.time(rng.randrange(24), rng.randrange(60), rng.randrange(60), rng.choice([0, 1, 100, 123456, 999999]))
    return rng.choice([day, hour, hour.replace(tzinfo=zone(rng)), datetime.datetime.combine(day, hour, zone(rng))])


def rearranged(rng, np, made):
    """The array itself, or another view of its memory, or one number of it."""
    way = rng.randrange(8)
    if way == 0:
        return np.asfortranarray(made)
    if way == 1 and made.shape:
        return made[::2]
    if way == 2 and made.shape:
        return made[::-1]
    if way == 3:
        return made.T
    if way == 4 and made.size:
        return made.reshape(-1)[0]  # One number
    return made


def array(rng, np):
    kind = rng.choice(["bool", "i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8", "f2", "f4", "f8", "M8[s]", "M8[ns]", "M8[D]", "M8[us]",
                       ">i4", ">f8", "c16", "U3", "O"])
    shape = tuple(rng.choice([0, 1, 2, 3, 5, 17]) for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])))
    count = 1
    for it in shape:
        count *= it
    if kind == "O":
        made = np.array([number(rng) for _ in range(count)], dtype=object).reshape(shape)
    elif kind.startswith("M8"):
        made = np.array([rng.randrange(-10**9, 10**9) // (1 if kind != "M8[D]" else 10**5) for _ in range(count)], dtype="i8").astype(kind).reshape(shape)
    elif kind[0] in "fc>" and kind != ">i4":
        made = np.array([rng.uniform(-1000, 1000) for _ in range(count)]).astype(kind).reshape(shape)
    else:
        made = np.array([rng.randrange(0, 100) for _ in range(count)]).astype(kind).reshape(shape)
    return rearranged(rng, np, made)


def leaf(rng, np, package, pick):
    """A value without others inside, for a pick below 12."""
    if pick < 2: return text(rng)
    if pick < 4: return number(rng)
    if pick < 6: return time(rng)
    if pick == 6: return uuid.UUID(int=rng.getrandbits(128))
    if pick == 7: return rng.choice(list(Colour) + [Level.LOW, None, True, False])
    if pick == 8: return rng.choice([Text(text(rng)), Whole(rng.randrange(1000))])
    if pick < 11: return array(rng, np)
    return rng.choice([b"bytes", {1, 2}, 1j, object, getattr(package, "Fragment", bytes)(b'{"a":[1]}'), getattr(package, "Fragment", str)("[1, 2]")])


def value(rng, np, package, depth):
    pick = rng.randrange(22 if depth else 12)
    if pick < 12: return leaf(rng, np, package, pick)
    inside = lambda: value(rng, np, package, depth - 1)
    many = lambda: range(rng.choice([0, 1, 2, 3, 9]))
    if pick < 14: return [inside() for _ in many()]
    if pick == 14: return tuple(inside() for _ in many())
    if pick == 15: return Point(inside(), inside())
    if pick == 16: return rng.choice([Plain, Slotted])(inside(), inside())
    if pick == 17: return Other(inside())
    if pick == 18: return Row(inside() for _ in many())
    if pick == 19: return Table((text(rng), inside()) for _ in many())
    if pick == 20:
        keys = [number, time, text, lambda rng: uuid.UUID(int=rng.getrandbits(128)), lambda rng: rng.choice([None, True, Level.LOW, Colour.RED, (1, 2)])]
        return {rng.choice(keys)(rng): inside() for _ in many()}
    return {text(rng): inside() for _ in many()}


def default(it):
    if isinstance(it, Other):
        return it.inside
    if isinstance(it, (set, tuple)):
        return list(it)
    if isinstance(it, complex):
        return None
    raise TypeError(type(it).__name__)


def inside_sandbox(name, seed, first, last):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"  # NumPy would start a thread per processor.
    import numpy as np
    np.seterr(all="ignore")
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    sys.path.insert(0, "/package")
    package = importlib.import_module(name)
    print("ready", file=out, flush=True)
    for turn in range(first, last):
        rng = random.Random(f"{seed} {turn}")
        it = value(rng, np, package, rng.randrange(5))
        chosen = rng.sample(COMMON, rng.choice([0, 0, 1, 2, 4])) + (["OPT_SERIALIZE_NUMPY"] if rng.random() < 0.7 else [])
        option = 0
        for each in chosen:
            option |= getattr(package, each)
        try:
            answer = package.dumps(it, default if rng.random() < 0.7 else None, option).decode("latin-1")
            if rng.random() < 0.3:  # Back again, from each kind of input
                data = answer.encode("latin-1")
                way = rng.choice([bytes, bytearray, memoryview, lambda it: it.decode()])
                answer += " -> " + repr(package.loads(way(data)))
        except Exception as error:
            known = [it.__name__ for it in (TypeError, ValueError) if isinstance(error, it)]
            answer = "refused " + (known[0] if known else type(error).__name__)  # What an `except` would see
        print(json.dumps([answer, sorted(set(chosen)), repr(it)[:300]]), file=out, flush=True)


def answers(folder, module, seed, count, memory):
    import sandbox
    found, crashes = [], 0
    while len(found) < count and crashes < 20:
        run = sandbox.run(__file__, folder, "inside", module, str(seed), str(len(found)), str(count), memory=memory, capture_output=True,
                          **({} if memory else {"image": sandbox.MEMORY["image"]}))
        lines = run.stdout.split(b"\n")
        if lines[0] != b"ready":
            sys.exit(f"{module} did not start: {run.stderr.decode(errors='replace')[-2000:]}")
        found += [json.loads(it) for it in lines[1:-1]]
        if len(found) < count:
            found.append(["CRASHED " + sandbox.report(run), [], f"turn {len(found)}"])
            crashes += 1
    return found + [["skipped", [], ""]] * (count - len(found))


def main():
    import concurrent.futures
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    memory = "--memory" in sys.argv
    seed, count, *packages = [it for it in sys.argv[1:] if it != "--memory"]
    packages = [it.rsplit(":", 1) for it in packages]
    with concurrent.futures.ThreadPoolExecutor(7) as pool:
        everything = list(pool.map(lambda it: answers(*it, seed, int(count), memory), packages))
    first = everything[0]
    print(f"seed {seed}: {count} values, {sum(it[0].startswith('refused') for it in first)} refused by {packages[0][1]}")
    for (_, module), got in zip(packages, everything):
        crashed = [it for it in got if it[0].startswith("CRASHED")]
        other = [(a, b, turn) for turn, (a, b) in enumerate(zip(got, first)) if a[0] != b[0] and a not in crashed and not a[0].startswith("skipped")]
        print(f"\n{module}: {len(crashed)} crashes or memory errors, {len(other)} answers differ from {packages[0][1]}'s, "
              f"{sum(it[0] == 'skipped' for it in got)} not run")
        for it in crashed[:3]:
            print("   ", it[2], it[0])
        kinds = collections.defaultdict(list)
        for a, b, turn in other:
            refused = a[0].startswith("refused"), b[0].startswith("refused")
            kinds[{(True, False): "refuses more", (False, True): "accepts more", (True, True): "another error", (False, False): "OTHER OUTPUT"}[refused]].append((a, b, turn))
        shown = [(kind, *it) for kind, cases in kinds.items() for it in sorted(cases, key=lambda it: len(it[0][2]))[:6]]
        print("   ", {kind: len(cases) for kind, cases in kinds.items()} or "")
        for kind, a, b, turn in shown:
            print(f"    {kind}, turn {turn}: {a[2][:140]} {a[1]}\n        {a[0][:160]!r}\n        reference {b[0][:160]!r}")


if __name__ == "__main__":
    sys.exit(inside_sandbox(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])) if sys.argv[1] == "inside" else main())
