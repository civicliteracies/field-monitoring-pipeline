"""Read the dashboard template as a browser reads it: its markup, its style sheet, and its script's strings and names.

The script is read by a small reader of its own tokens: each string, each regular expression and each comment is
found where it starts, so a quotation mark inside a regular expression or an apostrophe in a comment starts nothing.
A string that holds markup is closed so it parses alone, and is read by the same parser as the template.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser

from field_monitoring_pipeline.presentation.dashboard import TEMPLATE

# The tokens after which a slash starts a regular expression, not a division.
REGEX_AFTER = set("(,=:[!&|?{};")
# The tag and attribute that open a string that begins inside a tag, so it parses alone.
OPENER = "x"


@dataclass(frozen=True)
class Script:
    # The script with each string's text, each regular expression and each comment blanked, place for place.
    code: str
    # Each string, by where it starts in the script.
    strings: list[tuple[int, str]]


def lex(script: str) -> Script:
    code = list(script)
    strings: list[tuple[int, str]] = []
    last, at = "", 0
    while at < len(script):
        char = script[at]
        end = at + 1
        if char in "'\"":
            text: list[str] = []
            while script[end] != char:
                step = 2 if script[end] == "\\" else 1
                text.append(script[end + step - 1])
                end += step
            strings.append((at, "".join(text)))
            code[at + 1 : end] = " " * (end - at - 1)
            end += 1
        elif script.startswith("//", at):
            end = script.index("\n", at)
            code[at:end] = " " * (end - at)
        elif char == "/" and last in REGEX_AFTER:
            while script[end] != "/":
                end += 2 if script[end] == "\\" else 1
            end += 1
            while script[end].isalpha():
                end += 1
            code[at:end] = " " * (end - at)
        if not char.isspace():
            last = char
        at = end
    return Script("".join(code), strings)


class Markup(HTMLParser):
    # Every tag, attribute and text a piece of markup holds; the style sheet apart, and the script's text left out.
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.elements: list[tuple[str, dict[str, str]]] = []
        self.attributes: list[tuple[str, str]] = []
        self.texts: list[str] = []
        self.css: list[str] = []
        self.inside: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_startendtag(tag, attrs)
        if tag in {"style", "script"}:
            self.inside.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != OPENER:
            self.tags.append(tag)
            self.elements.append((tag, {name: value or "" for name, value in attrs}))
        self.attributes += [(name, value or "") for name, value in attrs if name != OPENER]

    def handle_endtag(self, tag: str) -> None:
        if self.inside and self.inside[-1] == tag:
            self.inside.pop()

    def handle_data(self, data: str) -> None:
        match self.inside:
            case []:
                self.texts.append(data)
            case [*_, "style"]:
                self.css.append(data)
            case _:
                pass


def closed(text: str) -> str | None:
    # A string that holds markup, made to parse alone; None for a string that holds none.
    if "<" not in text and not text.startswith('"'):
        return None
    if text.startswith('"'):
        text = f'<{OPENER} {OPENER}="{text}'
    return text + '">' if text.rfind("<") > text.rfind(">") else text


def parsed(*texts: str) -> Markup:
    markup = Markup()
    for text in texts:
        markup.feed(text)
        markup.close()
        markup.reset()
    return markup


def template() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def page_markup() -> str:
    # The template without its script, whose strings are read one by one.
    head, rest = template().split("<script>\n", 1)
    return head + rest.split("</script>\n", 1)[1]


def script() -> Script:
    return lex(template().split("<script>\n", 1)[1].split("</script>\n", 1)[0])


def markup_strings() -> list[str]:
    return [made for _, text in script().strings if (made := closed(text)) is not None]


# What ends a run of strings joined into one piece of markup: the end of a statement, an argument, a block, or an
# assignment.
UNJOINED = re.compile(r"[;,{}\[\]]|(?<![=!<>])=(?![=>])")


def in_class(whole: Script, at: int) -> bool:
    # Whether the string that starts here is joined onto markup whose class attribute is still open, so its words
    # are classes: the nearest string before it that holds a quotation mark, among those joined to it, ends inside
    # a class attribute.
    for start, text in reversed([each for each in whole.strings if each[0] < at]):
        if UNJOINED.search(whole.code[start + 1 : at].strip(" '\"")):
            return False
        if '"' in text:
            return re.search(r'class="[^"]*$', text) is not None
    return False


def plain_strings() -> list[tuple[str, str, bool]]:
    # Each string that holds no markup, with the script's code just before it, which says what it is used for, and
    # whether it is written inside a class attribute.
    whole = script()
    return [(whole.code[:at].rstrip(), text, in_class(whole, at)) for at, text in whole.strings if closed(text) is None]


def taken_apart(code: str) -> list[str]:
    # The names read by taking a value apart: braces a "const", "let" or "var" declares, in a statement or a loop,
    # and braces among a function's arguments, wherever they stand among them.
    found: list[str] = []
    for each in re.finditer(r"\{([^{}]*)\}", code):
        before, after = code[: each.start()], code[each.end() :]
        declared = re.search(r"(?:const|let|var)\s*$", before)
        argument = re.match(r"[^(){}]*\)\s*=>", after) or re.search(r"function\s*[\w$]*\s*\([^(){}]*$", before)
        if declared or argument:
            names = each.group(1).split(",")
            found += [name.split(":")[0].split("=")[0].strip() for name in names if name.strip()]
    return found


def reads(code: str | None = None) -> list[tuple[str | None, str]]:
    # Each name the script reads after a dot, with the name it is read from: "$" when it is read from an element the
    # script finds by its id, and None when it is read from another call's result or an element of a list. A name
    # read by taking it apart, as in "({published})=>published", is read from None too, since nothing says what it
    # is read from.
    code = script().code if code is None else code
    found: list[tuple[str | None, str]] = []
    for each in re.finditer(r"(?<!\.)\.\s*([A-Za-z_]\w*)", code):
        before = code[: each.start()]
        root = re.search(r"([A-Za-z_$][\w$]*)\s*$", before)
        by_id = re.search(r"(?<![\w$])\$\([^()]*\)\s*$", before)
        found.append(("$" if by_id else None if root is None else root.group(1), each.group(1)))
    return found + [(None, name) for name in taken_apart(code)]
