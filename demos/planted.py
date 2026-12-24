"""Plants one bug at a time, and checks that `bazel build` refuses each. Usage: demos/planted.py

It changes files in this checkout and restores them, so it refuses to start on one with changes.
"""

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent.parent
FLOAT, NUMBER, BRIDGE = "writer/src/float.rt", "parser/src/number.rt", "bridge/src/lib.rt"
STRING, MAIN = "parser/src/string.rt", "json/src/main.rt"
BUGS = [
    ("the last digit is left out", FLOAT, "put_last(out, n, count - 1);", "put_last(out, n / 10, count - 2);"),
    ("a tie keeps the odd digit", FLOAT, "        n - 1\n", "        n\n"),
    ("ties are looked for one place off", FLOAT, "place != 1382", "place != 1383"),
    ("too little room is reserved", FLOAT, "reserve(27 + around)", "reserve(20 + around)"),
    ("-0.0 loses its sign", FLOAT, "bits >= 0x8000_0000_0000_0000", "bits > 0x8000_0000_0000_0000"),
    ("1e16 gets the plain layout", FLOAT, "place + 16 < count + 309", "place + 16 < count + 308"),
    ("1e400 is read as infinity", NUMBER, "if x.is_finite() { Ok((Value::Float(x), left)) } else { Err(bad) }", "Ok((Value::Float(x), left))"),
    ("1. is accepted", NUMBER, "'.', digits @ ..] = text else {\n        return Some(text);\n    };\n    let left = skip_digits(digits);\n    if left.len() == digits.len() { None } else { Some(left) }",
     "'.', digits @ ..] = text else {\n        return Some(text);\n    };\n    Some(skip_digits(digits))"),
    ("NaN reaches the writer", BRIDGE, "if value.is_finite() { Value::Float(value) } else { Value::Null }", "Value::Float(value)"),
    # Good JSON is refused. The proofs caught none of these while they covered only compact text.
    ("\\uFFFF is refused", STRING, "    if unit < 0xD800 || 0xE000 <= unit {\n",
     "    if unit == 0xFFFF {\n        return Err(lone);\n    }\n    if unit < 0xD800 || 0xE000 <= unit {\n"),
    ("\\uDBFF\\uDFFF is refused", STRING, "    push_char(out, c);\n    Ok(rest)\n",
     "    if low == 0xDFFF {\n        return Err(lone);\n    }\n    push_char(out, c);\n    Ok(rest)\n"),
    ("\\/ is refused", STRING, "    let meaning = match *letter {",
     "    if *letter == b'/' {\n        return Err(Failure { problem: Problem::BadEscape, left: text.len() });\n    }\n    let meaning = match *letter {"),
    # For the gaps that a review of the contracts found. Before, the build let the second of these through.
    ("a string that isn't UTF-8 is echoed", MAIN, "    let value = match parser::parse(&input) {",
     "    if input.len() == 3 && input[0] == b'\"' && input[1] == 0xFF && input[2] == b'\"' {\n        return cli::write_output(&input);\n    }\n"
     "    let value = match parser::parse(&input) {"),
    ("a refused object loses every value", BRIDGE, "        let Some(members) = pair_up(parts) else {\n",
     "        let Some(members) = pair_up(parts) else {\n            self.values = Vec::new();\n"),
    ("a value with a NaN is written as nothing", BRIDGE, "            Err(_) => None,", "            Err(_) => Some(Vec::new()),"),
]


def git(*arguments):
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def build(crate):
    return subprocess.run(["bazel", "build", f"//{crate}"], cwd=ROOT, capture_output=True, text=True)


if git("status", "--porcelain", "writer", "parser", "bridge", "json"):
    sys.exit("writer, parser, bridge or json has changes: commit them first")
accepted = 0
for name, file, old, new in BUGS:
    path = ROOT / file
    good = path.read_text()
    assert good.count(old) == 1, name
    try:
        path.write_text(good.replace(old, new))
        result = build(file.split("/")[0])
    finally:
        path.write_text(good)
    accepted += result.returncode == 0
    print(f"{'ACCEPTED' if result.returncode == 0 else 'refused'}: {name}")
    for line in re.findall(r"^error.*(?:\n +--> .*)?", result.stderr, re.M)[:3]:
        print("    " + line.replace("\n", " ")[:230])
for crate in ("writer", "parser", "bridge", "json"):
    if build(crate).returncode:
        sys.exit(f"{crate} is refused without a bug")
print("Without a bug, all four pass.")
sys.exit(accepted > 0)
