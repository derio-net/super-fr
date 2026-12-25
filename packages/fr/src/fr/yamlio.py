"""Safe YAML loading backed by libyaml when it is installed.

Spec 2026-11-01-ci-speed §3.A: PyYAML's pure-Python loader dominates the
acceptance matrix's parse time; ``CSafeLoader`` is the same grammar in C. This
module is the one place that picks the loader. Standardizing every other
``yaml.safe_load`` call site on it is a tracked follow-up issue, not part of
this change.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from itertools import chain, count
from typing import Any, NoReturn

import yaml

SafeLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def safe_load(text: str) -> object:
    """`yaml.safe_load`, through libyaml's loader when available."""
    return yaml.load(text, Loader=SafeLoader)  # noqa: S506 - a safe loader


EXPANDED_NODES = 30_000
"""What a text somebody else wrote may weigh (`_weigh`) with every alias and merge written out:
ten times the largest YAML file on this repository's own placement branch (2,900 nodes
on 2026-12-23), and few enough that a text of a few lines costs a reader no more than a second."""
_LONG = 100
"""A scalar weighs one more for each so many characters: a long one repeated is no small text."""
_CHARACTERS = 1_000_000
"""The longest text read, nearly ten times that largest file: a push compresses a longer one to
a few hundred bytes."""
_NUMBER = 1_000
"""The longest base 60 number read: `1:1:1…` costs the square of its length."""


def load_foreign(text: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> Any:
    """*text* that somebody else wrote. YAML's own constructors raise whatever they meet (a date
    no calendar has, a bad `!!bool`, nesting deeper than the stack): all of it is a
    `yaml.YAMLError` here, so a reader of many files refuses one alone. So is a text of a few
    lines that expands past `EXPANDED_NODES`, before anything is constructed of it, and a longer
    one as soon as so many nodes are read; fr's own dumper writes an alias for a repeated
    object, so an alias alone is refused nowhere."""
    with _composed(text, loader) as (parser, node):
        if node is None:
            return None
        return parser.construct_document(node)  # type: ignore[no-untyped-call]


def compose_foreign(text: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> yaml.Node | None:
    """The node tree of *text*, for a reader that needs its lines: held to the same limits as
    `load_foreign`, before anything past them is parsed."""
    with _composed(text, loader) as (_, node):
        return node


@contextmanager
def _composed(
    text: str, loader: type[yaml.SafeLoader]
) -> Iterator[tuple[yaml.SafeLoader, yaml.Node | None]]:
    """The one parse of a foreign text: its parser and its root node, weighed. Whatever is
    raised here or while the caller constructs from it is a `yaml.YAMLError`."""
    if len(text) > _CHARACTERS:
        raise yaml.YAMLError(f"it has more than {_CHARACTERS} characters")
    try:
        parser = loader(text)
        compose, read = parser.compose_node, count(1)

        def counted(parent: yaml.Node | None, index: Any) -> yaml.Node | None:
            if next(read) > EXPANDED_NODES:
                raise yaml.YAMLError(f"it has more than {EXPANDED_NODES} nodes")
            return compose(parent, index)

        parser.compose_node = counted  # type: ignore[method-assign]
        try:
            node = parser.get_single_node()
            if node is not None:
                _weigh(node, {})
            yield parser, node
        finally:
            parser.dispose()  # type: ignore[no-untyped-call]
    except yaml.YAMLError:
        raise
    except Exception as e:
        raise yaml.YAMLError(f"{type(e).__name__}: {str(e)[:200]}") from e


def _weigh(node: yaml.Node, known: dict[int, int]) -> int:
    """How many nodes *node* is once each alias in it is written out. Each node is looked into
    once (*known*; 0 while it is), so this takes time linear in the text."""
    if isinstance(node, yaml.ScalarNode):
        number = ":" in node.value and node.tag.endswith((":int", ":float"))
        if number and len(node.value) > _NUMBER:
            raise yaml.YAMLError(f"a number in it has more than {_NUMBER} characters")
        return 1 + len(node.value) // _LONG
    if (weight := known.get(id(node))) is not None:
        if not weight:
            raise yaml.YAMLError("a structure in it contains itself")
        return weight
    known[id(node)] = 0
    weight = 1
    pairs = isinstance(node, yaml.MappingNode)
    for child in chain.from_iterable(node.value) if pairs else node.value:
        weight += _weigh(child, known)
        if weight > EXPANDED_NODES:
            raise yaml.YAMLError(f"it expands to more than {EXPANDED_NODES} nodes")
    known[id(node)] = weight
    return weight


class StrictLoader(yaml.SafeLoader):
    """`SafeLoader` that refuses a mapping with a repeated key.

    PyYAML keeps the LAST occurrence and says nothing, which makes a duplicate
    key a *silent drop*: the shape still validates, and everything the earlier
    block declared is simply gone. This repo shipped exactly that: a row of
    `docs/acceptance/matrix.yaml` carried `levels:` twice, so one of its two
    test refs disappeared from the matrix, from the generated reports and from
    `fr acceptance check`, with nothing anywhere reporting a problem.

    This is the one owner of the detector. A reader that words the refusal
    differently overrides `duplicate_key` only. It is still based on the
    pure-Python `yaml.SafeLoader`; moving it to libyaml is a separate change.
    """

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            # PyYAML ships no stubs for its constructor API, hence the ignore.
            key: Any = self.construct_object(key_node, deep=deep)  # type: ignore[no-untyped-call]
            try:
                duplicate = key in seen
            except TypeError:  # pragma: no cover - an unhashable YAML key
                continue
            if duplicate:
                self.duplicate_key(node, key_node, key)
            seen.add(key)
        return super().construct_mapping(node, deep=deep)

    def duplicate_key(self, node: Any, key_node: Any, key: Any) -> NoReturn:
        """Refuse a repeated `key`; the default is PyYAML's own error type."""
        raise yaml.constructor.ConstructorError(
            "while constructing a mapping",
            node.start_mark,
            f"found duplicate key {key!r}",
            key_node.start_mark,
        )
