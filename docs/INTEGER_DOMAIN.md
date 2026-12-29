# Integer splits

CoCert permits fractional counts, so any shift it certifies must also hold for integer splits. A fractional split that keeps every pair within the threshold may have no integer counterpart. Proposition 5 explains why checking integer compatibility can be expensive when the numbers of bins and window pairs both vary.

## A two-bin example

In [this query](../examples/integer-gap.jsonl), the split `(5/11, 6/11)` gives a maximum TV of `1/11`. All four integer splits exceed `1/10`. From the repository root, verify the fractional answer from the checkpoints, enumerate the integer splits, then generate and check an integer certificate.

```sh
python3 -I -S scripts/verify_archive_example.py
python3 -I -S scripts/audit_integer.py examples/integer-gap.jsonl
python3 -I -S scripts/integer_query.py examples/integer-gap.jsonl --epsilon 1/10 --max-nodes 2048 --max-total-slices 1024
```

Enumeration is for small inputs. The [integer solver](../src/cocert/integer.py) searches over split totals and integer ranges. A negative proof provides a feasible integer split. A positive proof covers every candidate range. The [checker](../src/cocert/verify_integer.py) verifies the proof independently. Exhausting a search budget yields `undecided`.

## Section 6.3.3

The paper tested 30,228 inputs with a feasible real split, supplying the split total when available and counting distinct totals separately. The experiment excludes Scania because its counts can be fractional. The search certified 36 additional shifts, found 30,138 integer witnesses and left 54 inputs undecided.

For this experiment the Python API received the real witness as `candidate`, with `max_nodes=2048` and `max_total_slices=1024`. The CLI example above uses the same limits on a constructed query. Supply known totals separately as described in the [input guide](FORMATS.md).
