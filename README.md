# rattle-json

[![Proofs](https://github.com/brianegge/rattle-json/actions/workflows/proofs.yml/badge.svg)](https://github.com/brianegge/rattle-json/actions/workflows/proofs.yml)

A small verified JSON reader and writer in [Rattle](https://github.com/anthropics/rattle), inspired by
the bugs that orjson had in December 2026: writes past a buffer whose room was miscounted, and a key
cache that trusted a hash. It is a proof of concept, not a replacement for orjson. It has no
SIMD, and it shares no code with orjson. [`safety/`](safety/README.md) compares the two on
orjson's published advisories, through a Python extension whose outer layer is not proved.

```
$ echo '{ "a": [1, -0, "\u00e9", 1.50, 1E-7] }' | bazel-bin/json/json
{"a":[1,0,"é",1.5,1e-7]}
```

## Limits: read this first

- **Rattle is a research preview with known holes**, and so is AnTT, its proof assistant. Its authors
  say not to use either in production. See its
  [threat model](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md).
- **Its front end is trusted.** The proofs are about the compiler's intermediate code (MIR), not the
  source as you read it, and the front end is known to miscompile some programs silently.
- **A verified program can still abort if it runs out of stack or heap.** "Never panics" below doesn't
  cover that. Only tests show that nesting to 254 levels fits the stack.
- The proofs say that the code meets the specs. Whether the specs say what JSON is, only a reader can judge.

## What it does

A value is `Null`, `Bool`, `Int` (`i64`), `Float` (`f64`), `Str` (UTF-8), `Array` or `Object`. An object is a list of
pairs, in order, with duplicates kept. Nesting stops at 254 levels in both directions.

A number with a point or an exponent is a `Float`, and any other is an `Int`, so `1` and `1.0` differ. A
float is written with the fewest digits that read back as the same float, and of those the nearest. It has a
point up to 1e16 and from 0.00001, as in `120.0`, and else an exponent, as in `1e+16`. That matches orjson
3.13.0 byte for byte in our tests. The writer refuses NaN and the infinities; the Python extension writes `null` for them.

The parser refuses integers outside `i64`, numbers too large for a float (`1e400`), leading zeros, lone surrogates and trailing
text. It accepts RFC 8259's whitespace and escapes, and reads `-0` as `0`.

`json` reads standard input and writes standard output. It exits with:

| Status | Meaning |
|---|---|
| 0 | Done |
| 1 | A read or a write failed (there is no message) |
| 2 | The input was refused: standard error says why, and at which byte |

## What is proved

| Claim | Contract |
|---|---|
| Each unchecked write has room, and room is always kept for every open bracket | `push_unchecked` in `buffer/src/lib.rt`, and the `room` clauses in `writer/src/lib.rt` |
| `write` gives exactly `render value`, or `TooDeep` only if the depth is over 254, or `NotFinite` only if it holds a NaN or an infinity | `write` in `writer/src/lib.rt` |
| Writing and then parsing gives back the same value, up to depth 254. Every finite float comes back bit for bit, `-0.0` too | `round_trip` in `roundtrip/src/lib.rt` |
| If a text is JSON for `v`, with any spacing and escapes, parsing it gives exactly `v`. This holds up to depth 254 and for every `v` that a program can hold | `accepts` in `parser/src/lib.rt` |
| Parsing `render v` gives exactly `v` | `complete` in `parser/src/lib.rt`, which follows from `accepts` |
| If parsing any bytes gives `v`, those bytes are JSON for `v` in UTF-8, and `v` is within the limits. With `accepts`, so the parser accepts exactly the JSON that it should | `sound` in `parser/src/lib.rt` |
| A number that is accepted as a float gives the float nearest to it, and at a tie the even one | `Real` in `floats/specs/Lib.antt`, through `sound` |
| Writing and parsing terminate and never panic, on any input | `#![total]` in both |
| The program never panics. If it exits with 0, the input was JSON in UTF-8 for some value within the limits, and the output is its compact text. If it exits with 2, the input was not JSON for any value within the limits | `main` in `json/src/main.rt` |
| Building a value piece by piece, or taking one apart, gives exactly the pieces asked for | `bridge/src/lib.rt` |
| The key cache returns the key that was asked for, for any hash function that returns at all | `key` in `cache/src/lib.rt` |

No proof is left open, and no axiom is added.

### What to review

The specs are what you trust. The files in `proofs/` need no review.

| File | Lines | Says |
|---|---|---|
| `floats/specs/Lib.antt` | 93 | How a float is written, and which numbers are floats |
| `value/specs/Lib.antt` | 128 | `render`, `depth`, and which values a program can hold |
| `value/specs/Grammar.antt` | 109 | Which bytes are JSON for a value, apart from UTF-8, which `Valid` in the file above asks for |
| `json/specs/Lib.antt` | 21 | What the program may answer |
| `cli/specs/` | 69 | Which system calls it may make |
| `buffer/specs/Lib.antt` | 9 | A buffer's bytes and room |
| `bridge/specs/Lib.antt` | 67 | What is directly inside a value |

Also read the `requires` and `ensures` in the table above. `parser/specs/Lib.antt` (89 lines) only serves
the parser's inner functions.

The float specs rest on definitions in Rattle's library, which you trust too: `digits_of` (the fewest digits)
in `FloatDigits.antt`, and `float_of` (the nearest float) in `FloatText.antt`, about 190 lines in
`rattle/library/core/specs/Numbers`, and what those import. `digits_of` takes the upper of two equally near
candidates. Python and orjson take the even one, so `to_even` in our spec corrects that. We found this only
by testing: about 1 random float in 5,000 differed.

## What is only tested

- The error message and its byte offset. The proofs say when a text is refused, but not which problem is reported,
  nor what the program writes to standard error.
- That the program ends. The reader and the writer are proved to, but the program's own contract doesn't say so.
- That nothing runs out of stack at 254 levels.
- Speed: see [Performance](#performance).

`tests/compare.py` compares the program with Python's `json` module on random documents, random
bit patterns, points halfway between two floats,
spoiled ones, nesting from 0 to 260, and outputs just below, at and above powers of two up to 2^20.
Python accepts lone surrogates, larger integers and deeper nesting, so the script expects those to differ.
`safety/floats.py` compares the extension with orjson on millions of floats.

## Performance

It is much slower than orjson. The Python extension, in MB/s of JSON, where higher is better:

| Document | rattle-json dumps / loads | orjson 3.13.0 | Python's json |
|---|---|---|---|
| Records | 134 / 69 | 1242 / 233 | 130 / 122 |
| Integers | 233 / 273 | 746 / 822 | 292 / 324 |
| Floats | 161 / 211 | 935 / 628 | 49 / 98 |
| Long strings | 621 / 836 | 18927 / 3258 | 818 / 1425 |

Each figure is the best of 60 calls, on an Intel Core i9-10850K with CPython 3.12.3. A second run was within
about 5%. The documents are made up: 2,000 small records, 20,000 integers, 20,000 floats, and 200 strings of
2,400 bytes.

So orjson is 3 to 30 times as fast at `dumps`, and 3 to 4 times as fast at `loads`. Python's own `json` is
faster too, except on floats and at writing records, where the two are level.

The extension copies everything through a `Value` and handles a byte at a time, and the key cache clones its keys.
The proofs need none of that. To measure it yourself, get both
extensions as in [`safety/README.md`](safety/README.md#running-the-comparison), then:

```
PYTHONPATH=/tmp/ours:/tmp/orjson python3 safety/bench.py
```

## The proofs matter

Each branch puts one bug back, and then `bazel build` fails. `demos/` has the change and the full output.

| Branch | Bug | What can't be proved |
|---|---|---|
| `demo/closing-brackets` | No room is reserved for an array's closing bracket | `put_items` needs room for every open bracket |
| `demo/strings-then-integers` | An integer relies on the room that the strings before it left | `push_unchecked` needs room for a byte |
| `demo/hash-only` | A cache hit is decided by the hash alone | The key returned equals the key requested |

They follow the published descriptions of orjson's bugs, not its code.

`demos/planted.py` plants fifteen more bugs in turn, and the build refuses each. Nine are on floats, such as a digit left
out, a tie rounded the wrong way, `-0.0` without its sign and `1e400` read as infinity. Three make the parser refuse good JSON, such
as `\/`; before `accepts` was proved, the build let those three through.
The last three are for the gaps below. A refusal alone
is weak evidence, since a harmless change to code with a hand-written proof is refused too until the proof is adapted.

### Gaps that a review found

On 2026-12-24, two AI reviewers read only the contracts and specs, with the code and proofs removed, and looked for wrong
programs that they would still accept. They found three gaps. The code was right each time, but nothing proved it:

- **UTF-8.** The grammar takes any byte from 32 in a string, and nothing else asked for UTF-8. So the contract of `json`
  let it echo the bytes `22 FF 22` and exit with 0, and that of `parse` was as weak. Both now ask for `Valid` too.
  `value/proofs/Examples.antt` has this case.
- **A refused `close_object`** could lose or change every value in the builder. Now it loses at most those that it was asked
  to take. The build had accepted a version that lost them all.
- **`Builder::write`** could give a text for a NaN or an infinity, though `put_float` never puts one there.

Earlier versions of this page said more than was proved about the first.

## Build and test

It needs x86-64 Linux with AVX2, Bazelisk installed as `bazel`, and Rattle built from source beside this folder.
Rattle's authors say that takes four to six hours and 32 GiB of memory. Follow
[their instructions](https://github.com/anthropics/rattle/blob/main/rattle/README.md#building-from-source).
We only tried commit `3237c14`, of 2026-12-17:

```
git clone https://github.com/anthropics/rattle.git ../rattle
git -C ../rattle checkout 3237c1496bb7566637d2bacf51c67d8c984d4e56
```

To skip that, [take the compiler that we built](https://github.com/brianegge/rattle-json/releases/tag/rattle-3237c14)
from the same commit, and unpack it as `../rattle/rattle/build`. You then trust our copy as well as Rattle.
It isn't a release by Rattle's authors.

Then:

```
bazel build //...          # proves everything; this is the verdict
bazel test //tests/...
python3 tests/compare.py   # needs the build; takes an optional seed
```

GitHub runs these three on each push, and the extension's own test, in [`proofs.yml`](.github/workflows/proofs.yml).
It takes the compiler that we built, so a green badge means that our copy of Rattle accepted the proofs.

`./dev.sh CRATE` and `./goals.py CRATE` recheck one crate quickly while editing. They give no verdict.
`./names.py CRATE` updates the imports of a crate's `proofs/Lib.antt`.

| Crate | Holds |
|---|---|
| `value` | The data model and its specs |
| `floats` | How floats are written and read, and the proof that they come back |
| `buffer`, `writer` | The unchecked buffer and the writer |
| `cache`, `parser` | The key cache and the parser that uses it |
| `roundtrip` | The round trip, as a function whose contract is the theorem |
| `cli`, `json` | System calls and the program |
| `bridge` | Builds a value and takes one apart, piece by piece, for callers like C |
| `python` | The Python extension: not proved |

## License

[Apache License 2.0](LICENSE), the same as Rattle's, since parts are adapted from it. See [`NOTICE`](NOTICE).

`cli/` is adapted from Rattle's `examples/zlib/cli`, under the Apache License 2.0. See `cli/LICENSE` and
`cli/NOTICE`.

`floats/lemmas/` holds about 950 lines adapted from Rattle's own proof that its floats read back, which other crates
can't import, and about 730 new ones. Each file says which it is. See `floats/LICENSE` and `floats/NOTICE`.
