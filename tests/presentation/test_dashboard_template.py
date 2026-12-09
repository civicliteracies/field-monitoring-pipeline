import dataclasses
import re
from typing import TypeAliasType, get_args, get_type_hints, is_typeddict

from field_monitoring_pipeline.presentation.dashboard import (
    Block,
    CallEntry,
    Entry,
    Group,
    GroupEntry,
    LastRun,
    ReportEntry,
    RowEntry,
    Run,
    Style,
)
from field_monitoring_pipeline.presentation.page_words import VIEWS, State, StateEntry, View, Words
from field_monitoring_pipeline.presentation.write import Fact
from tests.presentation.template import Markup, markup_strings, page_markup, parsed, plain_strings, reads, script

# The attributes a reader neither sees nor hears: every other attribute, and every text, holds no word of the
# template's own.
UNSHOWN = {
    "lang",
    "charset",
    "name",
    "content",
    "class",
    "style",
    "id",
    "role",
    "hidden",
    "type",
    "viewbox",
    "preserveaspectratio",
    "d",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "fill",
    "stroke",
    "stroke-width",
    "aria-hidden",
    "aria-controls",
    "aria-expanded",
    "aria-selected",
    "aria-pressed",
}
# Which part of the block each name of the script holds, as the script's opening comment names them.
ROOTS: dict[str, object] = {
    "D": Block,
    "W": Words,
    "call": CallEntry,
    "next": CallEntry,
    "first": CallEntry,
    "report": ReportEntry,
    "e": Entry,
    "f": Fact,
    "s": StateEntry,
    "g": GroupEntry,
    "v": View,
    "view": View,
    "run": Run,
    "newest": Run,
    "r": RowEntry,
    "l": LastRun,
}
# The browser's own names the script reads, from an element, a list, a text or the browser itself.
BROWSER = {
    "getElementById",
    "querySelectorAll",
    "querySelector",
    "getAttribute",
    "setAttribute",
    "textContent",
    "innerHTML",
    "hidden",
    "onclick",
    "oninput",
    "value",
    "dataset",
    "title",
    "getFullYear",
    "getMonth",
    "getDate",
    "padStart",
    "toLowerCase",
    "replace",
    "includes",
    "slice",
    "length",
    "filter",
    "find",
    "map",
    "flatMap",
    "forEach",
    "join",
    "pop",
    "round",
    "parse",
    "fromEntries",
}
VIEW_KEYS = [view["key"] for view in VIEWS]


def everything() -> Markup:
    return parsed(page_markup(), *markup_strings())


def keys(shape: object) -> set[str]:
    if dataclasses.is_dataclass(shape):
        return {each.name for each in dataclasses.fields(shape)}
    return set(get_type_hints(shape))


def shapes(shape: object) -> set[object]:
    # Every record shape the block holds, through the lists, tuples and unions that hold them.
    if isinstance(shape, TypeAliasType):
        return shapes(shape.__value__)
    if is_typeddict(shape) or dataclasses.is_dataclass(shape):
        inner = get_type_hints(shape).values()
        return {shape} | {each for kind in inner for each in shapes(kind)}
    return {each for part in get_args(shape) for each in shapes(part)}


def bases(shape: object) -> set[object]:
    # A shape and every shape it is made from.
    above = [base for base in getattr(shape, "__orig_bases__", ()) if is_typeddict(base)]
    return {shape} | {each for base in above for each in bases(base)}


def known() -> set[str]:
    # Every name the script may write as plain text: the keys and styles Python declares, and the ids, tags,
    # attributes and classes the template and the script's markup hold.
    markup = everything()
    css = re.findall(r"\.([A-Za-z][\w-]*)", "".join(markup.css))
    ids = [value for name, value in markup.attributes if name == "id"]
    declared = [*get_args(State.__value__), *VIEW_KEYS, *get_args(Group.__value__)]
    return {*declared, *get_args(Style.__value__), *ids, *markup.tags, *(name for name, _ in markup.attributes), *css}


def test_the_template_and_the_script_show_no_word_of_their_own() -> None:
    markup = everything()
    assert [text for text in markup.texts if re.search(r"[A-Za-z]", text)] == []
    shown = [(name, value) for name, value in markup.attributes if name not in UNSHOWN and not name.startswith("data-")]
    assert [(name, value) for name, value in shown if re.search(r"[A-Za-z]", value)] == []


def test_every_name_the_script_writes_as_text_is_one_python_or_the_template_declares() -> None:
    names = known()
    written = [re.sub(r"&\w+;", "", text) for text in plain_strings()]
    assert [text for text in written if not set(re.findall(r"[A-Za-z][\w-]*", text)) <= names] == []


def test_each_view_has_its_section_and_every_view_the_page_opens_is_one_python_declares() -> None:
    markup = parsed(page_markup())
    sections = [attributes["id"] for tag, attributes in markup.elements if tag == "section"]
    assert sections == VIEW_KEYS
    # A view a button opens is written in full in the markup, or given by a plain string the names test reads.
    assert {value for name, value in everything().attributes if name == "data-go"} - {""} <= set(VIEW_KEYS)


def test_the_script_reads_each_part_of_the_block_by_its_own_shape_and_reads_every_part() -> None:
    read = reads()
    data_attributes = {name.removeprefix("data-") for name, _ in everything().attributes if name.startswith("data-")}
    assert [(root, name) for root, name in read if root in ROOTS and name not in keys(ROOTS[root])] == []
    assert [name for root, name in read if root == "dataset" and name not in data_attributes] == []
    other = {name for root, name in read if root not in ROOTS and root != "dataset"}
    assert other - BROWSER == set()
    unread = {
        (str(shape), name)
        for shape in shapes(Block)
        for name in keys(shape)
        if not any(root in ROOTS and ROOTS[root] in bases(shape) for root, read_name in read if read_name == name)
    }
    assert unread == set()


def test_the_script_makes_every_link_in_one_place_and_the_template_makes_none() -> None:
    whole = script()
    made = [(at, text) for at, text in whole.strings if "href" in text or re.search(r"<a[\s>]", text)]
    defined = whole.code.index("const link=")
    assert [defined < at < whole.code.index("\n", defined) for at, _ in made] == [True]
    assert "a" not in parsed(page_markup()).tags


def test_every_mark_style_python_names_is_one_the_style_sheet_defines() -> None:
    css = "".join(everything().css)
    assert set(re.findall(r"\.p-(\w+)", css)) == set(get_args(Style.__value__))
    assert set(re.findall(r"\.v-(\w+)", css)) <= set(get_args(Style.__value__))
