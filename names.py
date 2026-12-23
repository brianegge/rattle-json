#!/usr/bin/env python3
"""Usage: ./names.py CRATE. Lists each proof file's answers in the `use` lines of CRATE/proofs/Lib.antt."""
import pathlib, re, sys
crate = sys.argv[1]
lib = pathlib.Path(crate, "proofs/Lib.antt")
text = lib.read_text()
for file in sorted(lib.parent.glob("*.antt")):
    if file.stem in ("Lib", "Invariants"):
        continue
    names = sorted(re.findall(r"^pub (\S+) (?:\{𝓁\} )?: needs\.", file.read_text(), re.M))
    lines, line = [], "   "
    for name in names:
        piece = " " + name + ("," if name != names[-1] else "")
        if len(line + piece) > 100 and line.strip():
            lines.append(line)
            line = "   "
        line += piece
    lines.append(line)
    use = f"pub from Rattle.{crate}.crate.proofs.{file.stem} use\n" + "\n".join(lines) + "\n"
    text = re.sub(rf"pub from Rattle\.{crate}\.crate\.proofs\.{file.stem} use\n(    .*\n)+", lambda _: use, text)
lib.write_text(text)
