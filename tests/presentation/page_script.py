"""Run a built dashboard page's script with Node, on a fixed day, against a small stand-in for the page's elements.

The stand-in holds what the script reads and writes: each element of the template by its id and its tag, made when
first asked for, with its text, markup, value and attributes, its data attributes as the template writes them,
starting hidden when the template hides it, and, as in a browser, nothing for an id the template does not have; the
inputs and selects of each section, taken from the template's markup, so "clear filters" clears what a browser would;
the buttons an element's markup holds, with the data attributes the page drew them with; and the listeners the
script adds. A test makes an element of its own with `node`, alone or inside another, and a card with its "see more"
button with `card`; an element finds the nearest element around it by an id, a class, a data attribute or a tag, as
in a browser, so a click on a link or a button inside a card is a click inside that card. A test can click an
element, or a button the page drew, move the pointer onto or off an element, take the focus from it, press a key on
it or type into it, say that the pointer hovers, and select text. A select takes only a value one of its options
offers, and a click on a button the page did not draw fails the test, so a button or an option the page writes wrong
fails it. The reader's day is fixed by giving the script a clock that starts
on it. A probe, a JavaScript expression, runs after the script and its value comes back read from JSON. A test can
give the script another data block than the page's own.
"""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from nodejs_wheel import node

from tests.presentation.block import data_of
from tests.presentation.template import page_markup, parsed

STAND_IN = """
const DAY = %(day)s, DATA = %(data)s, SECTIONS = %(sections)s, TAGS = %(tags)s, HIDDEN = %(hidden)s;
const DATASETS = %(datasets)s;
const RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(...DAY, 12); } };
const listeners = {}, els = new Map();
let hover = false, selected = '';
const sectionOf = id => Object.keys(SECTIONS).find(s => SECTIONS[s].includes(id));
const camel = name => name.replace(/-(\\w)/g, (_, c) => c.toUpperCase());
const attribute = s => camel(s.slice(6, -1));
// Whether an element is what one part of a selector names: an id (its own or its section's), a class, a data
// attribute or a tag.
const is = (e, s) => s[0] === '#' ? [e.id, sectionOf(e.id)].includes(s.slice(1)) : s[0] === '.' ? e.cls === s.slice(1)
  : s[0] === '[' ? attribute(s) in e.dataset : e.tag === s;
// An element: its tag, its data attributes and the element it sits in.
function node(tag, data, parent, more) {
  return { tag, dataset: data || {}, parent, attrs: {}, textContent: '',
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    focus() { document.activeElement = this; },
    closest(sel) { for (let e = this; e; e = e.parent) if (sel.split(',').some(s => is(e, s))) return e; return null; },
    contains(other) { for (let e = other; e; e = e.parent) if (e === this) return true; return false; },
    getBoundingClientRect() { return this.rect || { top: 0, bottom: 0, left: 0 }; }, ...more };
}
// The buttons an element's markup holds, each with the data attributes it was drawn with, kept so what the script
// sets on one stays.
function buttons(e) {
  return [...e.innerHTML.matchAll(/<button([^>]*)>/g)].map(([drawn, attrs]) => {
    const data = Object.fromEntries([...attrs.matchAll(/ data-([\\w-]+)="([^"]*)"/g)].map(([, k, v]) => [camel(k), v]));
    if (!e.kids.has(drawn)) e.kids.set(drawn, node('button', data, e));
    return e.kids.get(drawn);
  });
}
function make(id) {
  const data = Object.fromEntries(Object.entries(DATASETS[id]).map(([k, v]) => [camel(k), v]));
  return node(TAGS[id], data, null, { id, innerHTML: '', value: '', hidden: HIDDEN.includes(id), disabled: false,
    style: {}, kids: new Map(), offsetHeight: 0, offsetWidth: 0, classList: { toggle: () => true },
    querySelectorAll(sel) { return sel === 'select,input' ? (SECTIONS[id] || []).map(el) : sel === 'button' ? buttons(this) : []; } });
}
function el(id) { if (!els.has(id)) els.set(id, make(id)); return els.get(id); }
globalThis.document = {
  getElementById: id => id in TAGS ? el(id) : null, addEventListener: (t, f) => { listeners[t] = f; }, title: '',
  activeElement: null };
Object.assign(globalThis, { addEventListener: (t, f) => { listeners[t] = f; }, matchMedia: () => ({ matches: hover }),
  scrollTo() {}, getSelection: () => selected, innerHeight: 800, innerWidth: 1200 });
el('data').textContent = DATA;
// A card with its "see more" button and that button's label, each inside the one before.
function card(label) {
  const open = new Set();
  const c = node('article', {}, null, { cls: 'card',
    classList: { toggle(k) { if (open.delete(k)) return false; open.add(k); return true; } } });
  c.more = node('button', { more: '' }, c);
  c.shut = node('span', { shut: label }, c.more, { textContent: label });
  c.more.querySelector = () => c.shut;
  c.querySelector = s => s === '[data-more]' ? c.more : null;
  return c;
}
// A click on an element; on the one button the page drew inside an element with these data attributes and no other,
// as it sits there or inside another element given; and on an element by its id. No such button fails the test.
function hit(target) { listeners.click({ target }); }
function click(id, data, parent) {
  const same = b => Object.keys(b.dataset).length === Object.keys(data).length && Object.keys(data).every(k => b.dataset[k] === data[k]);
  const found = buttons(el(id)).filter(same);
  if (found.length !== 1) throw new Error(`${found.length} buttons in ${id} with ${JSON.stringify(data)}`);
  hit(parent ? node('button', found[0].dataset, parent) : found[0]);
}
function press(id) { hit(el(id)); }
// The pointer moved onto an element and off it to another, the focus taken from one, a key pressed on one, and
// typing into an input or a select. A select takes only a value one of its options offers, as in a browser.
function over(target) { listeners.mouseover({ target }); }
function out(target, to) { listeners.mouseout({ target, relatedTarget: to }); }
function blur(target) { listeners.focusout({ target }); }
function key(name, target) { listeners.keydown({ key: name, target: target || el('data') }); }
function type(id, value) {
  if (el(id).tag === 'select' && !options(id).some(([offered]) => offered === value)) throw new Error(`${id} offers no ${value}`);
  el(id).value = value; listeners.input({ target: el(id) });
}
const options = id => [...el(id).innerHTML.matchAll(/<option value="([^"]*)">([^<]*)<\\/option>/g)].map(m => [m[1], m[2]]);
"""


def _elements() -> list[tuple[str, dict[str, str]]]:
    # The template's elements, each with its attributes: an element the template hides starts hidden.
    return parsed(page_markup()).elements


def _sections() -> dict[str, list[str]]:
    # The inputs and selects inside each section of the template, by the section's id.
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for tag, attributes in _elements():
        if tag == "section":
            current = attributes["id"]
            sections[current] = []
        elif tag in {"input", "select"} and current is not None:
            sections[current].append(attributes["id"])
    return sections


def run_script(
    text: str, day: tuple[int, int, int], probe: str, folder: Path, given: dict[str, Any] | None = None
) -> Any:
    # The page's script, run on the day given with the page's data block or the one given, and the probe's value.
    found = re.search(r"<script>\s*(.*?)</script>", text, re.DOTALL)
    assert found is not None
    block = json.dumps(data_of(text) if given is None else given)
    values = {
        "day": json.dumps([day[0], day[1] - 1, day[2]]),
        "data": json.dumps(block),
        "sections": json.dumps(_sections()),
        "tags": json.dumps({attributes["id"]: tag for tag, attributes in _elements() if "id" in attributes}),
        "hidden": json.dumps([attributes["id"] for _, attributes in _elements() if "hidden" in attributes]),
        # The data attributes each element of the template is written with, by its id.
        "datasets": json.dumps({
            attributes["id"]: {name[5:]: value for name, value in attributes.items() if name.startswith("data-")}
            for _, attributes in _elements()
            if "id" in attributes
        }),
    }
    program = folder / "page.js"
    program.write_text(
        STAND_IN % values + found.group(1) + f"\nprocess.stdout.write(JSON.stringify({probe}));\n", encoding="utf-8"
    )
    done = node([str(program)], return_completed_process=True, capture_output=True, encoding="utf-8", timeout=60)
    assert isinstance(done, subprocess.CompletedProcess)
    assert done.returncode == 0, done.stderr
    return json.loads(str(done.stdout))
