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

Rattle can't prove a library that foreign code calls. So the extension has these layers:

| Layer | Lines | Status |
|---|---|---|
| `value`, `buffer`, `writer`, `cache`, `parser` | | Proved, each as a library. The program `json` is a verified program with all of them |
| `bridge` | | Proved, as a library and in a test program: builds a value and takes one apart, piece by piece, and refuses calls that make no sense |
| `python/src/lib.rt` | 177 | Not proved. It turns pointers into references and back, and calls `bridge` and `parser` |
| `python/shim.c` | 295 | Not proved. C, with all the usual risks: reference counts, buffers, exceptions |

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
  mixed          ok x3  (210923 documents)
  nested         ok x3  (742988 documents)
  floats         ok x3  (93371 documents)
  loads          ok x3  (260491 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
rattle-json, checked
  mixed          ok x3  (185249 documents)
  nested         ok x3  (664332 documents)
  floats         ok x3  (120368 documents)
  loads          ok x3  (303803 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
rattle-json, checked, bugs back
  mixed          STOPPED by a run-time check x3  (0 documents)
  nested         STOPPED by a run-time check x3  (7900 documents)
  floats         ok x3  (107604 documents)
  loads          ok x3  (186600 documents)
  released view  refused  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.13.0
  mixed          CRASH (signal 11) x1, CRASH (signal 6) x1, ok x1  (142774 documents)
  nested         ok x3  (770703 documents)
  floats         ok x3  (115552 documents)
  loads          ok x3  (218015 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.11.4
  mixed          ok x3  (273281 documents)
  nested         CRASH (signal 6) x1, HEAP OVERRUN x2  (1150 documents)
  floats         ok x3  (130572 documents)
  loads          ok x3  (208032 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     refused  (1 documents)
orjson 3.9.14
  mixed          ok x3  (195301 documents)
  nested         ok x3  (994652 documents)
  floats         ok x3  (115603 documents)
  loads          ok x3  (408374 documents)
  released view  read it  (1 documents)
  deep dumps     refused  (1 documents)
  deep loads     CRASH (signal 11)  (0 documents)
```

## Floats

`floats.py` gives both libraries the same floats: random bit patterns, everyday decimals, neighbours of powers of
two and ten, subnormals, and floats that lie exactly between two decimals. Over 54 million of them, `dumps` gave
the same bytes, and every finite one came back bit for bit. It also gives both the same 3.6 million
texts: points halfway between two floats, and spoiled numbers.

They read 122 of those differently, apart from integers outside `i64`. All that we checked are exact ties written out with 768
digits or more. The rule is to take the even float, which Python and rattle-json do, and orjson 3.13.0 rounds up. We saw
the same in 3.11.4 and 3.9.14. It is an error of one last bit in numbers that hardly anyone writes, not a fault in memory.

```
PYTHONPATH=/tmp/ours:/tmp/orjson python3 safety/floats.py
```

## Tests of the C shim

No proof covers the shim, so these stand in for one:

- `shim_test.py`: answers, errors, and that references and memory stay level over thousands of rounds. It also
  passes with the shim built under AddressSanitizer and UndefinedBehaviorSanitizer, which do catch a use
  after free that was put in on purpose.
- `no_memory_test.py`: fails each allocation of Python's in turn. Each time it is an exception, or the right answer.

```
PYTHONPATH=/tmp/ours python3 safety/shim_test.py

gcc -shared -fPIC -o /tmp/fail_malloc.so safety/fail_malloc.c
LD_PRELOAD=/tmp/fail_malloc.so PYTHONMALLOC=malloc PYTHONPATH=/tmp/ours python3 safety/no_memory_test.py

bazel build //python:extension '--per_file_copt=python/shim\.c@-fsanitize=address,-fsanitize=undefined,-fno-sanitize-recover'
mkdir -p /tmp/asan && cp -f bazel-bin/python/extension /tmp/asan/rattle_json.abi3.so
LD_PRELOAD="$(gcc -print-file-name=libasan.so) $(gcc -print-file-name=libubsan.so)" \
    ASAN_OPTIONS=detect_leaks=0 PYTHONMALLOC=malloc PYTHONPATH=/tmp/asan python3 safety/shim_test.py 200
```

## Running the comparison


```
bazel build //python:extension
mkdir -p /tmp/ours && cp -f bazel-bin/python/extension /tmp/ours/rattle_json.abi3.so
python3 safety/fetch.py 3.13.0 /tmp/orjson
python3 safety/compare.py ours=rattle_json:/tmp/ours orjson=orjson:/tmp/orjson
```

For the other two builds, `git apply safety/checked.patch`, and then `safety/bugs.patch`, before building the
extension. Revert them afterwards. Neither passes its proofs.

## The price

It has no options, few types, and far less speed. Best of 60 runs on one machine, in MB/s:

| Document | rattle-json dumps / loads | orjson 3.13.0 | Python's json |
|---|---|---|---|
| Records | 127 / 68 | 1243 / 232 | 121 / 115 |
| Integers | 226 / 271 | 746 / 816 | 283 / 309 |
| Floats | 155 / 209 | 933 / 628 | 46 / 95 |
| Long strings | 601 / 813 | 18880 / 3261 | 783 / 1387 |

It copies everything through a `Value`, and it handles a byte at a time. Neither is needed for the proofs.
