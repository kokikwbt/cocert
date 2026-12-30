"""Check manuscript notation and reuse its definitions in Matplotlib labels."""

import re
from functools import lru_cache
from pathlib import Path

NOTATION = Path(__file__).with_name("notation.tex")
DEFINITION = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}(?:\[(\d+)\])?\{(.*)\}")
COMMAND = re.compile(r"\\([A-Za-z]+)")
# Standard operators, alignment and formatting. Every variable comes from notation.tex.
STANDARD = set(
    """
    Call bigl bigr checkmark frac geq gets in le left leq lfloor log lor max min
    nabla ne notag notin pm qquad quad rfloor right sum tfrac times top vdots
""".split()
)
MATH = re.compile(
    r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$.*?(?<!\\)\$|\\\[.*?\\\]|\\\(.*?\\\)"
    r"|\\begin\{((?:equation|align|gather|multline|math|displaymath)\*?)\}.*?\\end\{\1\}",
    re.S,
)


@lru_cache(maxsize=1)
def definitions():
    commands = {}
    for line, raw in enumerate(NOTATION.read_text().splitlines(), 1):
        text = raw.partition("%")[0].strip()
        if not text:
            continue
        match = DEFINITION.fullmatch(text)
        if not match:
            raise ValueError(f"notation.tex:{line}: expected one newcommand per line")
        name, nargs, body = match.groups()
        if name in commands:
            raise ValueError(f"notation.tex:{line}: duplicate command {name}")
        commands[name] = int(nargs or 0), body
    return commands


def check_formula(formula):
    """Reject undeclared letters, raw variable commands and literal star subscripts."""
    text = re.sub(r"\\(?:label|begin|end)\{[^{}]+\}", "", formula)
    for name in COMMAND.findall(text):
        if name not in definitions() and name not in STANDARD:
            raise ValueError(f"Use a notation command for \\{name} in {formula!r}")
    residue = COMMAND.sub("0", text)
    if re.search(r"[^\W\d_]|\*|_\s*\{?\s*\+", residue):
        raise ValueError(f"Use notation.tex for the symbols in {formula!r}")


def mathtext(label):
    """Expand paper variables in a plot label, leaving ordinary MathText syntax intact."""
    for match in MATH.finditer(label):
        check_formula(match.group())
    # Figure labels only use simple, braced arguments. Resolve nested macros
    # before passing the label to Matplotlib, which does not read a TeX preamble.
    for _ in range(len(definitions()) + 1):
        match = next((m for m in COMMAND.finditer(label) if m[1] in definitions()), None)
        if not match:
            return label.replace(r"\operatorname", r"\mathrm")
        nargs, value = definitions()[match[1]]
        end = match.end()
        for index in range(1, nargs + 1):
            arg = re.match(r"\{([^{}]*)\}", label[end:])
            if not arg:
                raise ValueError(f"Expected a braced index for {match[0]} in {label!r}")
            value = value.replace(f"#{index}", arg[1])
            end += len(arg[0])
        label = label[: match.start()] + value + label[end:]
    raise ValueError(f"Recursive figure notation in {label!r}")
