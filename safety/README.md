# Safety, compared with orjson

Rattle's zlib example compares speed. This compares faults: orjson's published advisories, and what rules
each one out here. As of 2026-12-23 the four from December 2026 have no fixed release, and the latest is 3.13.0.

| Advisory | Fault | Here | Seen in our runs |
|---|---|---|---|
| CVE-2026-120506 | Closing brackets written past the buffer | **Proved** absent (`buffer`, `writer`) | Yes, in 3.11.4. Not in 3.13.0, which is also listed as affected |
| CVE-2026-111186 | Numbers after strings written past the buffer | **Proved** absent (`buffer`, `writer`) | Yes, in 3.13.0 |
| CVE-2026-111182 | A key swapped for another with the same hash | **Proved** absent (`cache`) | Not tried: it takes a made collision |
| CVE-2026-111189 | Reads a memoryview that was released | **Not proved.** CPython refuses it, since the C shim asks for the buffer properly | Yes, 3.13.0 reads it. The test keeps the memory alive |
| CVE-2025-67221 | `dumps` has no depth limit | The limit is **proved** in `writer`; the shim's own limit and the stack's size are only tested | No. 3.11.4 refused our document |
| CVE-2024-27454 | `loads` has no depth limit | The limit is **proved** in `parser`; that 254 levels fit the stack is only tested | Yes, in 3.9.14 |

## What is not proved

Rattle can't prove a library that foreign code calls. So the extension has three layers:

| Layer | Lines | Status |
|---|---|---|
| `value`, `buffer`, `writer`, `cache`, `parser` | | Proved, each as a library. The program `json` is a verified program with all of them |
| `python/src/lib.rt` | 215 | Not proved. It passes values on and checks the shim's arguments |
| `python/shim.c` | 286 | Not proved. C, with all the usual risks: reference counts, buffers, exceptions |

A mistake in the last two can corrupt memory just as orjson's did. The fourth advisory above is of that kind,
and a proof of the parser would not have caught it. The extension's build also uses a compiler path (`o3`,
joined to foreign code) that no theorem covers.

## The runs

`compare.py` gives each library random, ordinary documents for 20 seconds from each of three seeds, and checks
each answer against Python's `json`. Python's debug allocator puts guard bytes around orjson's buffer. The
documents aren't aimed at a fault, so "ok" means only that these runs didn't meet one.

Those guards can't watch Rattle's own heap. So two more builds stand in: `checked` stops the process if an
unchecked write ever has no room, and `bugs back` is that with two of the bugs put back. The first never
stops, and the second always does, so the runs can find such a bug.

```
rattle-json
  mixed          ok x3  (223897 documents)
  nested         ok x3  (665784 documents)
  loads          ok x3  (235300 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
rattle-json, checked
  mixed          ok x3  (186294 documents)
  nested         ok x3  (853628 documents)
  loads          ok x3  (282621 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
rattle-json, checked, bugs back
  mixed          STOPPED by a run-time check x3  (0 documents)
  nested         STOPPED by a run-time check x3  (7900 documents)
  loads          ok x3  (223117 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.13.0
  mixed          CRASH (signal 6) x1, HEAP OVERRUN x1, ok x1  (142512 documents)
  nested         ok x3  (765877 documents)
  loads          ok x3  (261319 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.11.4
  mixed          ok x3  (273119 documents)
  nested         CRASH (signal 6) x1, HEAP OVERRUN x2  (1150 documents)
  loads          ok x3  (216511 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.9.14
  mixed          ok x3  (213391 documents)
  nested         ok x3  (1106426 documents)
  loads          ok x3  (250372 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     CRASH (signal 11)  (0 documents)
```

To run it:

```
bazel build //python:extension
mkdir -p /tmp/ours && cp -f bazel-bin/python/extension /tmp/ours/rattle_json.abi3.so
python3 safety/fetch.py 3.13.0 /tmp/orjson
python3 safety/compare.py ours=rattle_json:/tmp/ours orjson=orjson:/tmp/orjson
```

For the other two builds, `git apply safety/checked.patch`, and then `safety/bugs.patch`, before building the
extension. Revert them afterwards. Neither passes its proofs.

## The price

It has no floats, no options, few types, and far less speed. Best of 60 runs on one machine, in MB/s:

| Document | rattle-json dumps / loads | orjson 3.13.0 | Python's json |
|---|---|---|---|
| Records | 135 / 68 | 1147 / 223 | 121 / 115 |
| Integers | 228 / 269 | 718 / 795 | 282 / 305 |
| Long strings | 612 / 818 | 18181 / 3192 | 781 / 1367 |

It copies everything through a `Value`, and it handles a byte at a time. Neither is needed for the proofs.
