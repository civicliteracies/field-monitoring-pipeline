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


def plain_strings() -> list[str]:
    return [text for _, text in script().strings if closed(text) is None]


def reads() -> list[tuple[str | None, str]]:
    # Each name the script reads after a dot, with the name it is read from, or None when it is read from a call's
    # result or an element of a list.
    code = script().code
    found: list[tuple[str | None, str]] = []
    for each in re.finditer(r"(?<!\.)\.\s*([A-Za-z_]\w*)", code):
        root = re.search(r"([A-Za-z_$][\w$]*)\s*$", code[: each.start()])
        found.append((None if root is None else root.group(1), each.group(1)))
    return found
