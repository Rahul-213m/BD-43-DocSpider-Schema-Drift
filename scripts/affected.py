"""Which collection does each field path in a pipeline read, and where.

The question a drift benchmark has to answer per task is narrow: does this
pipeline read field F of collection C, where C is the collection that drifted?
Getting it wrong in either direction corrupts the measurement:

* a miss marks a genuinely affected task as unaffected, and it silently leaves
  the affected set, dragging every affected-set average with it;
* a false positive marks a task affected when nothing it reads changed, which
  inflates the set with tasks the drift cannot touch.

A field name alone cannot answer it, because the same name can live on several
collections in one pipeline. After

    {$lookup: {from: "Faculty", localField: "Advisor", foreignField: "FacID",
               as: "advisor_details"}},
    {$match: {"advisor_details.Rank": "Professor"}}

`Rank` is a Faculty field, read through the alias, on a pipeline whose head
collection is Student. And a bare `Rank` inside a `$lookup` sub-pipeline is a
field of that sub-pipeline's `from` collection, not of the head.

So this module tracks, stage by stage, which collection each path belongs to:

* an alias introduced by `$lookup.as` maps to that lookup's `from`, and survives
  `$unwind` and `$sort`/`$match` on the alias path;
* a `$lookup` sub-pipeline is walked in the scope of its own `from`, with its own
  aliases, so nested lookups resolve to their own collections;
* `$group`, `$project` and `$addFields` create output names. A later reference to
  an output name is not a stored-path read: the read happened where the value was
  computed, and counting it again invents reads that are not there;
* `$replaceRoot`/`$replaceWith` on an alias path switches the current collection.

Two callers use the same walk, so they cannot disagree: `field_reads` /
`reads_field` for scoring, and `rewrite.py` for repointing paths. The rewriter
gets its answer from `walk`'s hooks rather than from a second implementation.

`walk` also reports the *scope* of each occurrence, which is what the rewriter
needs: the empty tuple for the head pipeline, and the alias path of the enclosing
lookups otherwise (`("advisor_details",)`, `("advisor_details", "dept")`).
"""
from __future__ import annotations

WHOLE_DOC = ""


class Ctx:
    """Where the current document's fields live."""

    __slots__ = ("coll", "aliases", "outputs")

    def __init__(self, coll, aliases=None, outputs=None):
        self.coll = coll
        self.aliases = dict(aliases or {})
        self.outputs = set(outputs or ())

    def copy(self):
        return Ctx(self.coll, self.aliases, self.outputs)


class Hooks:
    """Callbacks the walk calls. Return a replacement to change the pipeline."""

    def path(self, scope, coll, path, raw):
        """A path occurrence: `raw` as written, resolved to (coll, path)."""
        return None

    def lookup(self, scope, body, from_coll, alias):
        """A $lookup stage body, before its sub-pipeline is walked."""
        return None

    def project_field(self, scope, coll, path, raw):
        """A $project inclusion of a path: return an expression to use as its
        value, keeping the output name. Renaming the key would rename the answer's
        column, which is a different answer."""
        return None


class Collect(Hooks):
    def __init__(self):
        self.reads = set()

    def path(self, scope, coll, path, raw):
        if coll is not None:
            self.reads.add((coll, path))
        return None


def _resolve(key, ctx):
    """(coll, path, alias_prefix) for a dotted path, or None if not a path."""
    if not isinstance(key, str) or not key or key.startswith("$"):
        return None
    seg = key.split(".")[0]
    rest = key[len(seg):].lstrip(".")
    if seg in ctx.aliases:
        return ctx.aliases[seg], rest, seg
    if seg in ctx.outputs:
        return None
    return ctx.coll, key, None


def _path(key, ctx, scope, hooks):
    r = _resolve(key, ctx)
    if r is None:
        return None
    coll, path, _alias = r
    return hooks.path(scope, coll, path, key)


def _expr(v, ctx, scope, hooks):
    if isinstance(v, str):
        if v.startswith("$") and not v.startswith("$$"):
            new = _path(v[1:], ctx, scope, hooks)
            return ("$" + new) if new is not None else v
        return v
    if isinstance(v, list):
        out = [_expr(x, ctx, scope, hooks) for x in v]
        return out if any(a is not b for a, b in zip(out, v)) else v
    if isinstance(v, dict):
        changed = False
        out = {}
        for k, x in v.items():
            if k == "$literal":
                out[k] = x
                continue
            nx = _expr(x, ctx, scope, hooks)
            changed = changed or (nx is not x)
            out[k] = nx
        return out if changed else v
    return v


def _filter(v, ctx, scope, hooks):
    """A $match document: keys are paths, keys starting with $ are operators."""
    if isinstance(v, list):
        out = [_filter(x, ctx, scope, hooks) for x in v]
        return out if any(a is not b for a, b in zip(out, v)) else v
    if not isinstance(v, dict):
        return v
    changed = False
    out = {}
    for k, x in v.items():
        if k in ("$and", "$or", "$nor"):
            nx = _filter(x, ctx, scope, hooks)
            changed = changed or (nx is not x)
            out[k] = nx
        elif k == "$expr":
            nx = _expr(x, ctx, scope, hooks)
            changed = changed or (nx is not x)
            out[k] = nx
        elif k == "$not":
            nx = _filter(x, ctx, scope, hooks)
            changed = changed or (nx is not x)
            out[k] = nx
        elif k.startswith("$"):
            nx = _expr(x, ctx, scope, hooks)
            changed = changed or (nx is not x)
            out[k] = nx
        else:
            nk = _path(k, ctx, scope, hooks)
            nx = _filter(x, ctx, scope, hooks)
            changed = changed or (nk is not None) or (nx is not x)
            out[nk if nk is not None else k] = nx
    return out if changed else v


def _walk(pipeline, ctx, scope, hooks):
    changed = False
    out = []
    for st in pipeline:
        if not isinstance(st, dict) or not st:
            out.append(st)
            continue
        name, body = next(iter(st.items()))
        new = st

        if name == "$match":
            nb = _filter(body, ctx, scope, hooks)
            new = {name: nb} if nb is not body else st

        elif name == "$sort":
            if isinstance(body, dict):
                nd, ch = {}, False
                for k, v in body.items():
                    nk = _path(k, ctx, scope, hooks)
                    nd[nk if nk is not None else k] = v
                    ch = ch or nk is not None
                new = {name: nd} if ch else st

        elif name == "$project":
            if isinstance(body, dict):
                nd, ch = {}, False
                for k, v in body.items():
                    if isinstance(v, (bool, int)):
                        if v:
                            r = _resolve(k, ctx)
                            expr = None
                            if r is not None:
                                expr = hooks.project_field(scope, r[0], r[1], k)
                            if expr is not None:
                                nd[k] = expr
                                ch = True
                            else:
                                nk = _path(k, ctx, scope, hooks)
                                nd[nk if nk is not None else k] = v
                                ch = ch or nk is not None
                        else:
                            nd[k] = v
                    else:
                        nv = _expr(v, ctx, scope, hooks)
                        nd[k] = nv
                        ch = ch or nv is not v
                new = {name: nd} if ch else st
                ctx = Ctx(ctx.coll, {}, set(body))

        elif name in ("$addFields", "$set"):
            if isinstance(body, dict):
                nd, ch = {}, False
                for k, v in body.items():
                    nv = _expr(v, ctx, scope, hooks)
                    nd[k] = nv
                    ch = ch or nv is not v
                new = {name: nd} if ch else st
                ctx.outputs |= set(body)

        elif name == "$unset":
            new = st

        elif name == "$group":
            if isinstance(body, dict):
                nd, ch = {}, False
                for k, v in body.items():
                    if k == "_id" and isinstance(v, dict):
                        nd2, ch2 = {}, False
                        for kk, vv in v.items():
                            nv = _expr(vv, ctx, scope, hooks)
                            nd2[kk] = nv
                            ch2 = ch2 or nv is not vv
                        nd[k] = nd2 if ch2 else v
                        ch = ch or ch2
                    else:
                        nv = _expr(v, ctx, scope, hooks)
                        nd[k] = nv
                        ch = ch or nv is not v
                new = {name: nd} if ch else st
                ctx = Ctx(ctx.coll, {}, set(body))

        elif name == "$lookup":
            if isinstance(body, dict):
                from_coll = body.get("from")
                alias = body.get("as")
                nb = dict(body)
                ch = False
                if isinstance(body.get("localField"), str):
                    nl = _path(body["localField"], ctx, scope, hooks)
                    if nl is not None:
                        nb["localField"] = nl
                        ch = True
                if isinstance(body.get("foreignField"), str) and isinstance(from_coll, str):
                    nf = hooks.path(scope + (alias,), from_coll, body["foreignField"],
                                    body["foreignField"])
                    if nf is not None:
                        nb["foreignField"] = nf
                        ch = True
                if isinstance(body.get("let"), dict):
                    nl2, ch2 = {}, False
                    for k, v in body["let"].items():
                        nv = _expr(v, ctx, scope, hooks)
                        nl2[k] = nv
                        ch2 = ch2 or nv is not v
                    if ch2:
                        nb["let"] = nl2
                        ch = True
                sub_scope = scope + (alias,) if isinstance(alias, str) else scope
                repl = hooks.lookup(sub_scope, nb, from_coll, alias)
                if repl is not None:
                    nb = repl
                    ch = True
                if isinstance(nb.get("pipeline"), list):
                    np = _walk(nb["pipeline"], Ctx(nb.get("from")), sub_scope, hooks)
                    if np is not nb["pipeline"]:
                        nb = dict(nb)
                        nb["pipeline"] = np
                        ch = True
                new = {name: nb} if ch else st
                if isinstance(alias, str):
                    ctx.aliases[alias] = from_coll
                    ctx.outputs.add(alias)

        elif name == "$unwind":
            p = body if isinstance(body, str) else (body or {}).get("path")
            if isinstance(p, str):
                np_ = _path(p.lstrip("$"), ctx, scope, hooks)
                if np_ is not None:
                    new = {name: "$" + np_} if isinstance(body, str) else \
                          {name: dict(body, path="$" + np_)}
            elif isinstance(body, dict) and isinstance(body.get("path"), str):
                pass

        elif name in ("$replaceRoot", "$replaceWith"):
            newroot = body.get("newRoot") if name == "$replaceRoot" and isinstance(body, dict) else body
            if isinstance(newroot, str) and newroot.startswith("$"):
                seg = newroot[1:].split(".")[0]
                if seg in ctx.aliases and "." not in newroot:
                    ctx = Ctx(ctx.aliases[seg], {}, set())
                else:
                    nr = _path(newroot[1:], ctx, scope, hooks)
                    if nr is not None:
                        new = ({name: dict(body, newRoot="$" + nr)} if name == "$replaceRoot"
                               else {name: "$" + nr})
            else:
                ne = _expr(newroot, ctx, scope, hooks)
                if ne is not newroot:
                    new = ({name: dict(body, newRoot=ne)} if name == "$replaceRoot"
                           else {name: ne})

        elif name == "$facet" and isinstance(body, dict):
            nd, ch = {}, False
            for k, sub in body.items():
                if isinstance(sub, list):
                    ns = _walk(sub, ctx.copy(), scope, hooks)
                    nd[k] = ns
                    ch = ch or ns is not sub
                else:
                    nd[k] = sub
            new = {name: nd} if ch else st

        elif name == "$unionWith":
            if isinstance(body, dict):
                coll = body.get("coll")
                sub = body.get("pipeline") or []
                ns = _walk(sub, Ctx(coll) if isinstance(coll, str) else ctx.copy(), scope, hooks)
                if ns is not sub:
                    new = {name: dict(body, pipeline=ns)}
            elif isinstance(body, str):
                new = st

        else:
            nb = _expr(body, ctx, scope, hooks)
            new = {name: nb} if nb is not body else st

        changed = changed or (new is not st)
        out.append(new)
    return out if changed else pipeline


def walk(pipeline, head_coll, hooks=None):
    """Walk the pipeline, calling hooks. Returns a new pipeline if hooks changed it."""
    return _walk(pipeline, Ctx(head_coll), (), hooks or Hooks())


def field_reads(pipeline, head_coll):
    """Every (collection, path) pair the pipeline reads. Path "" is a whole doc."""
    h = Collect()
    walk(pipeline, head_coll, h)
    return h.reads


def reads_field(pipeline, head_coll, drift_coll, field):
    """Does the pipeline read <field> (or a sub-path of it) of <drift_coll>?"""
    for coll, path in field_reads(pipeline, head_coll):
        if coll != drift_coll or not path:
            continue
        if path == field or path.startswith(field + "."):
            return True
    return False
