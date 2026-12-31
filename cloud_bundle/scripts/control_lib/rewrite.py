"""Rewrite a gold pipeline to read the drifted collection correctly.

The drift is field-scoped: one field of one collection changed shape in a subset
of documents. So the rewrite is one idea, applied wherever that field is read:

  rebuild  {$addFields: {__drift_<f>: <reconstruction>}} in the scope that holds
           the drifted documents - the head pipeline if the head collection is the
           drifted one, otherwise inside the $lookup that reads it
  repoint  every reference to that field in that scope at __drift_<f>

where the reconstruction is

  rename   {$ifNull: ["$f", "$<new name>"]}
  renest   {$ifNull: ["$f", "$<parent>.<f>"]}
  retype   {$convert: {input: "$f", to: <old type>, onError: "$f", onNull: null}}

`remove` has no rewrite: the values are gone, so a post-drift answer that differs
is the data's fault, not the model's. Those tasks are flagged lossy and excluded
from the equivalence requirement.

Scoping is decided by `affected.walk`, the same walk the scoring uses, so the two
cannot disagree about which collection a path belongs to. That is what makes
three things true that were not true before:

* a read through a `$lookup` alias is rebuilt inside that lookup, even when the
  join is on a different field - the join does not have to touch the drifted
  field for the alias read to need it;
* `alias.field` in the outer pipeline is repointed at `alias.__drift_field`, the
  field the lookup actually built;
* a same-named field on another collection is left alone, and a pipeline that
  never touches the drifted collection comes back unchanged.

A simple-form `$lookup` (localField/foreignField) cannot hold an added field, so
when one is needed it is converted to the pipeline form with a `let` and an
`$expr` join. That loses the native join's index use and is slower; it is the
price of being able to rebuild the field at all, and it is why the rewrite is
executed and compared against the pristine answer before it is used.

The alternative rejected is rewriting each site in place (an $or in every
$match, an $ifNull in every expression). It reads better but cannot express the
general case: $sort and $unwind have no union form, and a $group key cannot be
two names at once. A single rebuilt field has one failure mode - wrong for every
site at once - which is why every rewrite is verified by execution.
"""
from __future__ import annotations

from .affected import Hooks, walk

CANON = "__drift_"


def canonical_name(plan):
    return CANON + plan["field"]


def reconstruction(plan):
    f = plan["field"]
    op = plan["op"]
    if op == "rename":
        return {"$ifNull": ["$" + f, "$" + plan["new_field"]]}
    if op == "renest":
        return {"$ifNull": ["$" + f, "$" + plan["new_path"]]}
    if op == "retype":
        to = {"int": "int", "long": "long", "double": "double", "decimal": "decimal"}[plan["from_type"]]
        return {"$convert": {"input": "$" + f, "to": to, "onError": "$" + f, "onNull": None}}
    return None


class Rewriter:
    def __init__(self, plan, drift_coll):
        self.plan = plan
        self.field = plan["field"]
        self.coll = drift_coll
        self.canon = canonical_name(plan)
        self.expr = reconstruction(plan)

    # -- which scopes need the rebuilt field -------------------------------
    def _matches(self, coll, path):
        return (coll == self.coll and bool(path)
                and (path == self.field or path.startswith(self.field + ".")))

    def _needed_scopes(self, pipeline, head_coll):
        field, needed = self.field, set()
        matches = self._matches

        class Find(Hooks):
            def path(self, scope, coll, path, raw):
                if matches(coll, path):
                    if raw == path:
                        needed.add(scope)
                    elif raw.endswith("." + path):
                        prefix = raw[: -(len(path) + 1)]
                        needed.add(scope + tuple(prefix.split(".")))
                    else:
                        needed.add(scope)
                return None

        walk(pipeline, head_coll, Find())
        return needed

    # -- the rewrite -------------------------------------------------------
    def _repoint(self, raw, path):
        """Replace the drifted field segment of `raw`, keeping any alias prefix."""
        if raw == path:
            return self.canon + raw[len(self.field):]
        prefix = raw[: -(len(path) + 1)]
        return prefix + "." + self.canon + raw[len(prefix) + 1 + len(self.field):]

    def rewrite(self, pipeline, head_coll):
        if self.expr is None:
            return list(pipeline)
        needed = self._needed_scopes(pipeline, head_coll)
        if not needed:
            return list(pipeline)

        outer = self
        matches = self._matches

        class Repoint(Hooks):
            def path(self, scope, coll, path, raw):
                if matches(coll, path):
                    return outer._repoint(raw, path)
                return None

            def project_field(self, scope, coll, path, raw):
                # keep the output name, repoint the value
                if matches(coll, path):
                    return "$" + outer._repoint(raw, path)
                return None

        # Phase 1: repoint every reference. No structural change here, so the
        # reconstruction expressions inserted in phase 2 are never rewritten -
        # a single pass would repoint "$Rank" inside the $ifNull that defines it.
        out = walk(pipeline, head_coll, Repoint())

        class Inject(Hooks):
            def lookup(self, scope, body, from_coll, alias):
                if scope not in needed or from_coll != outer.coll:
                    return None
                if isinstance(body.get("pipeline"), list):
                    return dict(body, pipeline=[{"$addFields": {outer.canon: outer.expr}}]
                                + list(body["pipeline"]))
                # simple form: convert, because a joined document cannot be given
                # a field by the join itself
                lf = body.get("localField")
                ff = body.get("foreignField")
                nb = {k: v for k, v in body.items()
                      if k not in ("localField", "foreignField", "pipeline")}
                nb["let"] = {"drift_lv": ("$" + lf) if isinstance(lf, str) else None}
                nb["pipeline"] = [
                    {"$addFields": {outer.canon: outer.expr}},
                    {"$match": {"$expr": {"$eq": ["$" + ff, "$$drift_lv"]}}},
                ]
                return nb

        out = walk(out, head_coll, Inject())
        if head_coll == self.coll and () in needed:
            out = [{"$addFields": {self.canon: self.expr}}] + list(out)
        return list(out)
