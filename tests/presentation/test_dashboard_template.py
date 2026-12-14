import dataclasses
import re
from typing import TypeAliasType, get_args, get_type_hints, is_typeddict

from field_monitoring_pipeline.presentation.dashboard import (
    Block,
    CallEntry,
    Choices,
    Entry,
    LastRun,
    ReportEntry,
    RowEntry,
    Run,
)
from field_monitoring_pipeline.presentation.groups import Group, GroupEntry
from field_monitoring_pipeline.presentation.page_help import Help, Line, Part, Section
from field_monitoring_pipeline.presentation.page_words import VIEWS, Limits, State, StateEntry, Style, View, Words
from field_monitoring_pipeline.presentation.write import Fact
from tests.presentation.template import (
    Markup,
    lex,
    markup_strings,
    page_markup,
    parsed,
    plain_strings,
    reads,
    script,
    taken_apart,
)
from tests.presentation.template import in_class as joined_in_class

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
    "stroke-linecap",
    "aria-hidden",
    "aria-controls",
    "aria-expanded",
    "aria-selected",
    "aria-pressed",
    "aria-modal",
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
    "r": RowEntry,
    "l": LastRun,
    "h": Help,
    "sec": Section,
    "part": Part,
    "line": Line,
    "lim": Limits,
    "ch": Choices,
    # A report's dated row, read through the report.
    "date": Fact,
}
# The names the script holds an element or an event in, as its opening comment names them, and "$" for an element
# it finds by its id. A browser name that is also a key of the block is read from these alone.
ELEMENTS = {"t", "el", "ev", "document", "$"}
# The browser's own names the script reads, from an element, a list, a text or the browser itself.
BROWSER = {
    "getElementById",
    "keys",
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
    "concat",
    "reduce",
    "reverse",
    "some",
    "sort",
    "localeCompare",
    "charAt",
    "toUpperCase",
    "min",
    "max",
    "id",
    "key",
    "style",
    "disabled",
    "focus",
    "closest",
    "contains",
    "matches",
    "classList",
    "toggle",
    "target",
    "relatedTarget",
    "activeElement",
    "addEventListener",
    "getBoundingClientRect",
    "offsetHeight",
    "offsetWidth",
    "top",
    "bottom",
    "left",
}
# The browser's own words the script writes, each only in its place, named by the code just before it: the events
# it listens for, the keys it reads, the attributes it sets, the pointer it asks about and the unit of a place on the
# screen. A reader sees none of them.
BROWSER_WORDS: dict[str, set[str]] = {
    r"addEventListener\($": {"click", "input", "keydown", "focusout", "mouseover", "mouseout", "scroll"},
    r"\.key(?:===|!==)$": {"Escape", "Enter"},
    r"setAttribute\($": {"aria-label", "aria-expanded", "aria-selected", "placeholder", "title"},
    r"matchMedia\($": {"hover"},
    r"\.style\.\w+=[^;]*\+$": {"px"},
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


def unknown(text: str, before: str, *, in_class: bool = False) -> list[str]:
    # The names a plain string writes that are not declared where it writes them, its place told by the code before
    # it: an id where an element is found by its id or picked, a view where one is opened, a name Python declares
    # where a value is compared, a selector's tags, ids, classes and attributes where one is matched, a class where
    # one is switched on an element or chosen inside a class attribute, and a browser word in its own place.
    # Anywhere else a plain string is shown, and holds no name.
    markup = everything()
    css = set(re.findall(r"\.([A-Za-z][\w-]*)", "".join(markup.css)))
    ids = {value for name, value in markup.attributes if name == "id"}
    attributes = {name for name, _ in markup.attributes}
    declared = {*get_args(State.__value__), *VIEW_KEYS, *get_args(Group.__value__)}
    places: dict[str, set[str]] = {
        r"(?:\$|getElementById|pick|fillSelect)\($|\.id(?:===|!==)$": ids,
        r"(?<![\w.])(?:clear|go|tile)\($": set(VIEW_KEYS),
        r"tile\('\s*',$|(?<!\.id)(?<!\.key)(?:===|!==)$": declared,
        **BROWSER_WORDS,
    }
    selector = re.search(r"(?:closest|querySelector|querySelectorAll)\($", before)
    if selector and re.fullmatch(r"[a-z]+(,[a-z]+)*", text) and set(text.split(",")) <= set(markup.tags):
        return []
    if (re.search(r"classList\.toggle\($", before) or (in_class and before.endswith("?"))) and text.strip() in css:
        return []
    allowed = set[str]().union(*(names for place, names in places.items() if re.search(place, before)))
    found: list[str] = []
    for at in re.finditer(r"([#.]?)\[?([A-Za-z][\w-]*)", re.sub(r"&\w+;", "", text)):
        mark, name = at.group(1), at.group(2)
        bracketed = at.group(0).startswith("[")
        marked: set[str] = ids if mark == "#" else css if mark == "." else attributes if bracketed else set()
        if name not in (marked if selector else set()) | (allowed if not mark and not bracketed else set()):
            found.append(name)
    return found


def test_the_template_and_the_script_show_no_word_of_their_own() -> None:
    markup = everything()
    assert [text for text in markup.texts if re.search(r"[A-Za-z]", text)] == []
    shown = [(name, value) for name, value in markup.attributes if name not in UNSHOWN and not name.startswith("data-")]
    assert [(name, value) for name, value in shown if re.search(r"[A-Za-z]", value)] == []


def test_every_name_the_script_writes_as_text_is_one_python_or_the_template_declares_where_it_writes_it() -> None:
    found = [(text, unknown(text, before, in_class=in_class)) for before, text, in_class in plain_strings()]
    assert [(text, names) for text, names in found if names] == []


def test_a_name_written_out_of_its_place_is_refused() -> None:
    # A class, a tag, an id, a key or a browser word written where it would be shown is a word a reader could see,
    # so each counts only in its own place.
    shown = "x.textContent=W.a+"
    assert [unknown(text, shown) for text in ("more", "card", "button", "closed ", "calls", "open", "title", "px")] == [
        ["more"],
        ["card"],
        ["button"],
        ["closed"],
        ["calls"],
        ["open"],
        ["title"],
        ["px"],
    ]
    assert [unknown(text, "t.closest(") for text in ("button", "#card", ".gone", "[more]", "#cn")] == [
        [],
        ["card"],
        ["gone"],
        ["more"],
        [],
    ]
    assert [
        unknown(text, before) for text, before in (("open", "st(call)==="), ("cn", "$("), ("title", "setAttribute("))
    ] == [
        [],
        [],
        [],
    ]


def test_a_class_is_a_name_only_inside_a_class_attribute_or_where_one_is_switched_on_an_element() -> None:
    def chosen(code: str) -> list[str]:
        # The names the last string of the code writes.
        whole = lex(code + "\n")
        at, text = whole.strings[-2]
        return unknown(text, whole.code[:at].rstrip(), in_class=joined_in_class(whole, at))

    # Chosen inside a class attribute, a class is a name; the same word chosen where it is shown is a reader's word.
    assert chosen("""x='<div class="lr'+(i>=lim.rows?' rest':'')""") == []
    assert chosen("""x='<span class="tag p-'+(style||'')+(m?' def':'')""") == []
    assert chosen("""$('cn').textContent=C.length?'card':''""") == ["card"]
    assert chosen("""x='<div class="lr">'+(i?'rest':'')""") == ["rest"]
    assert chosen("""x='<div class="lr';y=i?'rest':''""") == ["rest"]
    assert chosen("""x='<div class="lr';f(i?'rest':'')""") == ["rest"]
    assert chosen("""x='<div class="lr';y.title=i?'rest':''""") == ["rest"]
    assert unknown("open", "card.classList.toggle(") == []
    assert unknown("open", "x.textContent=toggle(") == ["open"]


def test_a_name_read_by_taking_a_value_apart_is_found_wherever_the_braces_stand() -> None:
    code = (
        "const a=({one})=>one,b=({two},i)=>two,c=(x,{three:t,four=1})=>t;function f(y,{five}){};"
        "for(const {six} of xs){};let {seven}=z;xs.map(r=>({eight:r}));if(a){nine()}"
    )
    assert taken_apart(code) == ["one", "two", "three", "four", "five", "six", "seven"]
    # A name taken apart is read from nothing that says what it is, so it must be a browser's own name.
    assert reads("xs.map(({published},i)=>published)") == [("xs", "map"), (None, "published")]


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
    block = {name for shape in shapes(Block) for name in keys(shape)}
    assert [
        (root, name) for root, name in read if name in block and root not in ROOTS.keys() | ELEMENTS | {"dataset"}
    ] == []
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


def test_the_script_holds_no_number_of_its_own_but_a_date_s_digits_a_day_s_length_and_the_tooltip_s_gaps() -> None:
    # Every count, limit and day the page shows comes from the block; 0 and 1 count and index.
    numbers = re.findall(r"(?<![\w$.])\d[\w.]*", script().code)
    assert [number for number in numbers if number not in {"0", "1"}] == ["2", "864e5", "6", "8", "6", "8", "8"]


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
