"""Safe parser for the MongoDB shell subset used by DocSpider gold queries.

This module never evaluates JavaScript.  It tokenises the text and parses a
restricted expression grammar (literals, objects, arrays, regexes, and
collection-method chains) into an AST that is converted to call records.

Supported query forms cover all 4,663 DocSpider gold strings (including inline
``distinct()`` AST nodes and simple subquery chains) plus common chained methods
used by models: find/findOne/aggregate, sort, limit, skip, count, distinct,
projection, toArray and pretty.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

ALLOWED_METHODS = {
    "aggregate", "find", "findOne", "count", "distinct", "sort", "limit",
    "skip", "toArray", "pretty", "next", "projection", "project",
}
FORBIDDEN_METHODS = {
    "dropDatabase", "insert", "insertOne", "insertMany", "update", "updateOne",
    "updateMany", "replaceOne", "deleteOne", "deleteMany", "replace", "save",
    "bulkWrite", "mapReduce", "drop", "createIndex", "createIndexes", "dropIndex",
    "dropIndexes", "createCollection", "collMod", "renameCollection", "aggregateWrite",
}


class ParseError(ValueError):
    pass


@dataclass(frozen=True)
class Regex:
    pattern: str
    options: str


class Token:
    __slots__ = ("kind", "value", "pos")

    def __init__(self, kind: str, value: Any, pos: int):
        self.kind, self.value, self.pos = kind, value, pos

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind!r}, {self.value!r}, {self.pos})"


ID_RE = re.compile(r"(?:[^\W\d]|\$)[\w$]*", re.UNICODE)
NUM_RE = re.compile(r"(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?")


class Lexer:
    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.n = len(text)

    def _ws(self) -> None:
        while self.i < self.n and self.s[self.i] in " \t\r\n\f\v":
            self.i += 1

    def tokens(self) -> List[Token]:
        out: List[Token] = []
        while True:
            self._ws()
            if self.i >= self.n:
                out.append(Token("eof", None, self.i))
                return out
            c = self.s[self.i]
            p = self.i
            if c in "{ } [ ] ( ) , : . ;".split() or c in "{}[](),:.;":
                out.append(Token(c, c, p))
                self.i += 1
                continue
            if c in "+-":
                out.append(Token("op", c, p))
                self.i += 1
                continue
            if c in "'\"":
                out.append(Token("str", self._string(c), p))
                continue
            if c == "/":
                out.append(Token("regex", self._regex(), p))
                continue
            if c.isdigit() or (c == "." and self.i + 1 < self.n and self.s[self.i + 1].isdigit()):
                m = NUM_RE.match(self.s, self.i)
                if not m:
                    raise ParseError(f"bad number at {p}")
                txt = m.group(0)
                val = float(txt) if any(x in txt for x in ".eE") else int(txt)
                self.i = m.end()
                out.append(Token("num", val, p))
                continue
            m = ID_RE.match(self.s, self.i)
            if m:
                self.i = m.end()
                out.append(Token("ident", m.group(0), p))
                continue
            raise ParseError(f"unexpected character {c!r} at {p}")

    def _string(self, quote: str) -> str:
        start = self.i
        self.i += 1
        out = []
        while self.i < self.n:
            c = self.s[self.i]
            if c == quote:
                self.i += 1
                return "".join(out)
            if c == "\\":
                self.i += 1
                if self.i >= self.n:
                    raise ParseError(f"unterminated escape at {start}")
                e = self.s[self.i]
                mapping = {"n": "\n", "t": "\t", "r": "\r", "b": "\b",
                           "f": "\f", "v": "\v", "0": "\0", "\\": "\\",
                           "'": "'", '"': '"', "/": "/"}
                if e == "u":
                    hexs = self.s[self.i + 1:self.i + 5]
                    if len(hexs) != 4 or not re.fullmatch(r"[0-9a-fA-F]{4}", hexs):
                        raise ParseError(f"bad unicode escape at {self.i}")
                    out.append(chr(int(hexs, 16)))
                    self.i += 5
                    continue
                out.append(mapping.get(e, e))
                self.i += 1
                continue
            out.append(c)
            self.i += 1
        raise ParseError(f"unterminated string at {start}")

    def _regex(self) -> Regex:
        start = self.i
        self.i += 1
        pat = []
        in_class = False
        while self.i < self.n:
            c = self.s[self.i]
            if c == "\\":
                if self.i + 1 >= self.n:
                    raise ParseError(f"unterminated regex at {start}")
                pat.append(c)
                pat.append(self.s[self.i + 1])
                self.i += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                self.i += 1
                m = re.match(r"[A-Za-z]*", self.s[self.i:])
                flags = m.group(0) if m else ""
                self.i += len(flags)
                return Regex("".join(pat), flags)
            pat.append(c)
            self.i += 1
        raise ParseError(f"unterminated regex at {start}")


class Parser:
    def __init__(self, text: str):
        self.toks = Lexer(text).tokens()
        self.k = 0
        self.calls: List[dict] = []

    def peek(self) -> Token:
        return self.toks[self.k]

    def take(self, kind: Optional[str] = None, value: Any = None) -> Token:
        t = self.peek()
        if kind is not None and t.kind != kind:
            raise ParseError(f"expected {kind!r} got {t.kind!r} at {t.pos}")
        if value is not None and t.value != value:
            raise ParseError(f"expected {value!r} got {t.value!r} at {t.pos}")
        self.k += 1
        return t

    def accept(self, kind: str, value: Any = None) -> Optional[Token]:
        t = self.peek()
        if t.kind == kind and (value is None or t.value == value):
            self.k += 1
            return t
        return None

    def parse(self) -> Any:
        node = self.expr()
        self.accept(";")
        if self.peek().kind != "eof":
            raise ParseError(f"trailing token {self.peek().value!r} at {self.peek().pos}")
        return node

    def expr(self) -> Any:
        base = self.primary()
        while True:
            t = self.peek()
            if t.kind == ".":
                self.take(".")
                name = self.take("ident").value
                if self.peek().kind == "(":
                    args = self.args()
                    if name in FORBIDDEN_METHODS or name not in ALLOWED_METHODS:
                        # Unknown/forbidden methods are kept in the AST for
                        # inspection, but marked by the executor.
                        pass
                    base = {"kind": "call", "base": base, "method": name, "args": args}
                    self.record_call(base)
                else:
                    base = {"kind": "attr", "base": base, "name": name}
                continue
            if t.kind == "[":
                self.take("[")
                idx = self.expr()
                self.take("]")
                base = {"kind": "index", "base": base, "index": idx}
                continue
            if t.kind == "(":
                # call on an arbitrary expression is not needed; reject safely
                raise ParseError(f"unexpected call at {t.pos}")
            break
        return base

    def record_call(self, node: dict) -> None:
        base = node["base"]
        coll = self.coll_of(base)
        if coll is not None:
            self.calls.append({"coll": coll, "method": node["method"],
                               "args": [to_serialisable(a) for a in node["args"]]})

    def coll_of(self, base: Any) -> Optional[str]:
        while isinstance(base, dict):
            if base.get("kind") == "db":
                return base.get("coll")
            if base.get("kind") not in ("call", "attr", "index"):
                return None
            base = base.get("base")
        return None

    def args(self) -> List[Any]:
        self.take("(")
        args: List[Any] = []
        if not self.accept(")"):
            while True:
                args.append(self.expr())
                if self.accept(","):
                    if self.accept(")"):
                        break
                    continue
                self.take(")")
                break
        return args

    def primary(self) -> Any:
        t = self.peek()
        if t.kind == "ident":
            name = t.value
            self.take("ident")
            if name == "db":
                if self.accept("."):
                    if self.peek().kind == "ident" and self.peek().value == "getCollection":
                        self.take("ident")
                        a = self.args()
                        if not a or a[0].get("kind") != "lit" or not isinstance(a[0].get("value"), str):
                            raise ParseError("getCollection needs a string literal")
                        return {"kind": "db", "coll": a[0]["value"]}
                    coll = self.take("ident").value
                    return {"kind": "db", "coll": coll}
                return {"kind": "lit", "value": "db"}
            if name in ("true", "false"):
                return {"kind": "lit", "value": name == "true"}
            if name in ("null", "undefined"):
                return {"kind": "lit", "value": None}
            if name == "new":
                # new Date(...) etc. not present in gold, support date-like literal
                fn = self.take("ident").value
                args = self.args() if self.peek().kind == "(" else []
                return {"kind": "builtin", "name": fn, "args": args}
            if name == "function":
                return self.function_expr()
            if self.peek().kind == "(":
                args = self.args()
                return {"kind": "builtin", "name": name, "args": args}
            raise ParseError(f"bare identifier {name!r} at {t.pos}")
        if t.kind == "num":
            self.take()
            return {"kind": "lit", "value": t.value}
        if t.kind == "str":
            self.take()
            return {"kind": "lit", "value": t.value}
        if t.kind == "regex":
            self.take()
            return {"kind": "regex", "value": t.value}
        if t.kind == "op" and t.value in "+-":
            sign = self.take().value
            nt = self.take("num")
            val = nt.value if sign == "+" else -nt.value
            return {"kind": "lit", "value": val}
        if t.kind == "{":
            return self.object()
        if t.kind == "[":
            return self.array()
        raise ParseError(f"unexpected token {t.kind!r} at {t.pos}")

    def function_expr(self) -> dict:
        # Parse function expressions without evaluating their bodies.  Only
        # the inline subquery form in gold uses this (dev:171).
        fname = None
        if self.peek().kind == "ident":
            fname = self.take("ident").value
        self.take("(")
        params = []
        if not self.accept(")"):
            while True:
                params.append(self.take("ident").value)
                if self.accept(","):
                    continue
                self.take(")")
                break
        self.take("{")
        depth = 1
        body = []
        while depth and self.peek().kind != "eof":
            tok = self.take()
            body.append(str(tok.value))
            if tok.kind == "{":
                depth += 1
            elif tok.kind == "}":
                depth -= 1
        if depth:
            raise ParseError("unterminated function body")
        return {"kind": "func", "name": fname, "params": params, "body": body}

    def object(self) -> dict:
        self.take("{")
        obj: dict = {"kind": "object", "items": []}
        if self.accept("}"):
            return obj
        while True:
            if self.peek().kind not in ("ident", "str", "num"):
                raise ParseError(f"bad object key at {self.peek().pos}")
            key = self.take().value
            self.take(":")
            val = self.expr()
            obj["items"].append((str(key), val))
            if self.accept(","):
                if self.accept("}"):
                    break
                continue
            self.take("}")
            break
        return obj

    def array(self) -> dict:
        self.take("[")
        arr: dict = {"kind": "array", "items": []}
        if self.accept("]"):
            return arr
        while True:
            if self.peek().kind == ",":
                # JS array elision / malformed double commas; keep as null hole
                arr["items"].append({"kind": "lit", "value": None})
            else:
                arr["items"].append(self.expr())
            if self.accept(","):
                if self.accept("]"):
                    break
                continue
            self.take("]")
            break
        return arr


def _serialise_value(node: Any) -> Any:
    if not isinstance(node, dict) or "kind" not in node:
        return node
    k = node["kind"]
    if k == "lit":
        return node["value"]
    if k == "regex":
        r = node["value"]
        return {"$regularExpression": {"pattern": r.pattern, "options": r.options}}
    if k == "array":
        return [_serialise_value(x) for x in node["items"]]
    if k == "object":
        raw = {}
        regex_key = None
        for key, val in node["items"]:
            if key == "$regex" and isinstance(val, dict) and val.get("kind") == "regex":
                regex_key = val
                continue
            raw[key] = _serialise_value(val)
        if regex_key is not None:
            r = regex_key["value"]
            raw["$regex"] = r.pattern
            if r.options:
                raw["$options"] = r.options
        return raw
    if k == "builtin":
        name = node["name"]
        args = [_serialise_value(a) for a in node["args"]]
        if name == "ObjectId" and args:
            return {"$oid": args[0]}
        if name == "ISODate" and args:
            return {"$date": args[0]}
        if name in ("NumberInt", "NumberLong") and args:
            try:
                return int(args[0])
            except Exception:
                return args[0]
        if name == "Date" and args:
            return {"$date": args[0]}
        return {"$builtin": name, "args": args}
    if k == "call":
        return {"$call": {"coll": _coll_from_node(node),
                          "method": node["method"],
                          "args": [_serialise_value(a) for a in node["args"]]}}
    if k == "attr":
        return {"$attr": [_serialise_value(node["base"]), node["name"]]}
    if k == "index":
        return {"$index": [_serialise_value(node["base"]), _serialise_value(node["index"])]}
    if k == "db":
        return {"$db": node["coll"]}
    if k == "func":
        return {"$func": {"name": node.get("name"), "params": node.get("params")}}
    return node


def _coll_from_node(node: dict) -> Optional[str]:
    base = node.get("base")
    while isinstance(base, dict):
        if base.get("kind") == "db":
            return base.get("coll")
        base = base.get("base")
    return None


def to_serialisable(node: Any) -> Any:
    return _serialise_value(node)


def parse_query(text: str, lenient: bool = False) -> dict:
    """Parse one shell query.  Never executes JavaScript.

    Returns {"ok": bool, "calls": [...], "ast": node, "recovered": bool,
             "error": str|None}.  In lenient mode (used only for gold coverage)
    four known malformed gold strings are repaired minimally; the recovered flag
    is always set so they are never mistaken for clean parses.
    """
    if not isinstance(text, str):
        return {"ok": False, "calls": [], "ast": None, "recovered": False,
                "error": "query is not a string"}
    errors = []
    for attempt, (src, recovered) in enumerate(_attempts(text, lenient)):
        try:
            p = Parser(src)
            ast = p.parse()
            # Walk once more without recording side effects to collect inline calls?
            return {"ok": True, "calls": p.calls, "ast": ast,
                    "recovered": recovered, "error": None if not recovered else "; ".join(errors) or None}
        except ParseError as exc:
            errors.append(str(exc))
    return {"ok": False, "calls": [], "ast": None, "recovered": False,
            "error": errors[-1] if errors else "parse failed"}


def _attempts(text: str, lenient: bool):
    yield text, False
    if not lenient:
        return
    # Minimal, documented recovery for malformed gold strings.  These four
    # strings are excluded from all executable tasks; recovery is only for the
    # parser-coverage audit/artefact.
    s = text.strip()
    # 1. missing closing bracket(s)
    if s.count("(") > s.count(")") or s.count("[") > s.count("]"):
        t = s
        if t.count("[") > t.count("]"):
            t += "]"
        if t.count("(") > t.count(")"):
            t += ")"
        if t.count("[") > t.count("]"):
            t += "]"
        if t != s:
            yield t, True
    # 2. missing comma between object literals in an array
    t = re.sub(r"\}\s*\{", "}, {", s)
    if t != s:
        yield t, True
    # 3. bare key:value elements inside an array (malformed aggregate)
    def wrap_bare(m):
        return m.group(1) + "{" + m.group(2) + "}" + m.group(3)
    t = re.sub(r"(\}\s*,\s*)([A-Za-z_$][\w$]*\s*:\s*[^,{}\[\]]+)(\s*\])", wrap_bare, s)
    if t != s:
        yield t, True


def chain_calls(ast: Any) -> List[dict]:
    """Return top-level method calls from innermost collection call outward."""
    if not isinstance(ast, dict) or ast.get("kind") != "call":
        return []
    chain = []
    node = ast
    while isinstance(node, dict) and node.get("kind") == "call":
        if isinstance(node.get("base"), dict) and node["base"].get("kind") in ("attr", "index"):
            return []
        chain.append(node)
        node = node.get("base")
    if not isinstance(node, dict) or node.get("kind") != "db":
        return []
    coll = node.get("coll")
    chain.reverse()
    out = []
    for node in chain:
        out.append({"coll": coll, "method": node["method"],
                    "args": [to_serialisable(a) for a in node["args"]]})
    return out


def _contains_marker(v: Any) -> bool:
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(k, str) and k in ("$call", "$func", "$function", "$attr", "$index", "$builtin"):
                return True
            if _contains_marker(x):
                return True
    elif isinstance(v, list):
        return any(_contains_marker(x) for x in v)
    return False


def to_operation(ast: Any, lenient: bool = False) -> dict:
    """Convert a parsed top-level chain to a safe executable operation.

    Inline subqueries / JS functions / shell-only forms are rejected here; the
    prediction path never evaluates them.
    """
    calls = chain_calls(ast)
    if not calls:
        return {"ok": False, "error": "no top-level collection chain", "calls": []}
    head, tail = calls[0], calls[1:]
    if _contains_marker(head["args"]) or any(_contains_marker(c["args"]) for c in tail):
        return {"ok": False, "error": "inline subquery/function not executable on safe path", "calls": calls}
    method = head["method"]
    if method not in ("aggregate", "find", "findOne", "count", "distinct"):
        return {"ok": False, "error": f"unsupported head method {method}", "calls": calls}
    for c in tail:
        if c["method"] not in ("sort", "limit", "skip", "project", "projection"):
            return {"ok": False, "error": f"unsupported chained method {c['method']}", "calls": calls}
    pipe: List[Any] = []
    if method == "aggregate":
        if not head["args"] or not isinstance(head["args"][0], list):
            return {"ok": False, "error": "aggregate expects a pipeline array", "calls": calls}
        pipe = list(head["args"][0])
        for c in tail:
            if c["method"] == "sort" and c["args"]:
                pipe.append({"$sort": c["args"][0]})
            elif c["method"] == "limit" and c["args"]:
                pipe.append({"$limit": int(c["args"][0])})
            elif c["method"] == "skip" and c["args"]:
                pipe.append({"$skip": int(c["args"][0])})
            elif c["method"] in ("project", "projection") and c["args"]:
                pipe.append({"$project": c["args"][0]})
    elif method in ("find", "findOne"):
        flt = head["args"][0] if len(head["args"]) > 0 and head["args"][0] is not None else {}
        proj = head["args"][1] if len(head["args"]) > 1 and head["args"][1] is not None else None
        pipe = [{"$match": flt}]
        sort = limit = skip = None
        for c in tail:
            if c["method"] == "sort" and c["args"]:
                sort = c["args"][0]
            elif c["method"] == "limit" and c["args"]:
                limit = int(c["args"][0])
            elif c["method"] == "skip" and c["args"]:
                skip = int(c["args"][0])
            elif c["method"] in ("project", "projection") and c["args"]:
                proj = c["args"][0]
        if method == "findOne":
            limit = 1
        if sort:
            pipe.append({"$sort": sort})
        if skip:
            pipe.append({"$skip": skip})
        if limit is not None:
            pipe.append({"$limit": limit})
        if proj:
            pipe.append({"$project": proj})
    elif method == "count":
        pipe = [{"$match": head["args"][0] if head["args"] and head["args"][0] is not None else {}},
                {"$count": "count"}]
    elif method == "distinct":
        pipe = [{"$match": head["args"][1] if len(head["args"]) > 1 and head["args"][1] is not None else {}}]
    return {"ok": True, "coll": head["coll"], "method": method,
            "pipeline": pipe, "calls": calls, "error": None}
