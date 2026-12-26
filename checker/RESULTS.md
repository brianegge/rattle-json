# Results, 25 December 2026

orjson 3.13.0 and five packages meant to replace it, each built from its `main` branch on that day. Linux x86-64, CPython 3.12, NumPy 2.5.5.
Except for the first column of the table, everything here is tested, not proved: no difference means only that these inputs showed none.

| Package | JSON documents, against the proved program | Python values, against orjson | Fuzzing |
|---|---|---|---|
| orjson 3.13.0 (`bd00937`) | no differences | the reference | reproduces [published bugs](https://github.com/google/oss-fuzz/pull/16882) |
| [meteorjson](https://github.com/trailofbits/meteorjson) `db885fd` | no differences | no differences | nothing found, 11.5 million inputs |
| [braced](https://github.com/AAraKKe/braced) `5890691` | no differences | 1 differs: orjson is wrong | nothing found, 11.5 million |
| [nbjson](https://github.com/social-home-io/nbjson) `2b4e2e3` | no differences | no differences | nothing found, 13.5 million |
| [xorjson](https://github.com/tkp-forks/xorjson) `1247021` | no differences | 1 differs: orjson is wrong | nothing found, 11.2 million |
| [armorjson](https://github.com/google/armorjson) `dd25882` | no differences | 234 differ, see below | nothing found, 14.8 million |

## What was run

- **JSON documents:** `check.py --memory` with seeds 1 and 2, 19,882 documents each. A package has to read the value that the proved program reads, and write the same bytes.
- **Python values:** `values.py --memory` with seeds 1 to 5, 5,000 values each: dates, NumPy arrays, dataclasses, enums, subclasses, all options.
- **Fuzzing:** the seven targets of [google/oss-fuzz#16882](https://github.com/google/oss-fuzz/pull/16882), adapted to each package, with coverage feedback and AddressSanitizer. About one minute per target, so a smoke test. They ran on CPython 3.11, for nbjson on 3.12. The orjson entry is from that pull request, not from this day.

AddressSanitizer reported nothing in the first two either.

**Not covered:** objects that change while they are being written. `changing.py` tests that, and this file has no results of it. Nor free-threaded Python, other processors and other Python versions.

## Differences from orjson

**Time zone offsets.** orjson rounds an offset such as 19:59:32 to `+19:60`, which is not a valid offset. braced, xorjson and armorjson write `+20:00`.
From 23:59:30, armorjson writes `+24:00`, which isn't valid either; braced and xorjson stop at `+23:59`.
meteorjson and nbjson write what orjson writes. Fixes: [xorjson#16](https://github.com/tkp-forks/xorjson/pull/16) (merged),
[nbjson#3](https://github.com/social-home-io/nbjson/pull/3) and [meteorjson#126](https://github.com/trailofbits/meteorjson/pull/126) (open).

**armorjson**, of 25,000 values:

| | Values | What we saw |
|---|---|---|
| Accepts more | 173 | Big-endian arrays, in all 30 that we looked at. This looks harmless |
| Refuses more | 31 | Enum members and `None` as keys, `datetime64` with `OPT_PASSTHROUGH_DATETIME` |
| Writes something else | 30 | `OPT_INDENT_2` has no effect on `float32` and `datetime64` arrays, `float16` with more digits, and offsets, where orjson is wrong |

Only some of these were looked at one by one. They are reported in [armorjson#4](https://github.com/google/armorjson/issues/4),
and [armorjson#5](https://github.com/google/armorjson/pull/5) (open) fixes the last two rows.

**Depth.** All six read 1,024 levels of nesting. armorjson writes 256 levels, the others 254.
