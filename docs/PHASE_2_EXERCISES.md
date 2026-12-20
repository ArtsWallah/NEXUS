# Phase 2 exercises

Use the bundled shop fixture for inspection and temporary copies for code changes. Predict the results before running the CLI.

## Beginner

1. **Find a class.** Identify the source line for `Calculator`. Hint — use exact search and `--type class`.
2. **Find an instance method.** Look up `Calculator.subtotal`. Hint — use `--qualified`.
3. **Count Python files.** Explain why the package initializer contributes to coverage. Hint — inspect the `files` array.
4. **Draw an AST.** Parse `total = price + fee` and sketch its first statement and children. Hint — print `ast.dump(tree, indent=2)`.
5. **Read a finding.** Find `pending_export` and identify the rule for its placeholder. Hint — use the quality section and increase `--top`.

## Intermediate

6. **Count parameters.** Predict the count for `def f(a, /, b, *rest, c, **extras): pass`. Hint — each declared parameter counts once.
7. **Calculate complexity.** Work out the score and maximum depth of `TaxedCalculator.quote`. Hint — count short-circuit operators separately.
8. **Trace an import.** Resolve `from .pricing import TaxedCalculator` in `shop/orders.py`. Hint — start at its package directory.
9. **Isolate nested functions.** Add an `if` inside a local copy of `round_value`. Predict which complexity score changes. Hint — follow the scope boundary.
10. **Debug a false positive.** Compare `import os` twice at module level with one occurrence inside a function. Hint — compare the two parent scope IDs.

## Advanced

11. **Test the AST budget.** Use `--max-ast-nodes 5` on `shop/pricing.py` and predict its status. Hint — node count is measured after parsing.
12. **Model local shadowing.** In a scratch repository add `json.py` and import `json` elsewhere. Hint — compare `classification` and `shadows_stdlib` before and after adding the file.
13. **Check determinism.** Serialize a sample twice and compare the results. Hint — remove the duration field before comparing.
14. **Measure complexity overhead.** Run the benchmark with five repetitions and compare the three modes at 500 files. Hint — subtract the two Phase 2 medians and check symbol counts.
15. **Inspect a dynamic call.** In a scratch file add `callbacks[choice](item)` and `factory().run()`. Hint — inspect the callee AST shapes and compare the outer and inner calls.

## Solutions

1. Run `python -m nexus search examples/analysis_sample --name Calculator --type class`. The exact match is at `shop/pricing.py:16`.
2. Supply `--name Calculator.subtotal --qualified --type method`. The result points to `shop/pricing.py:33`.
3. Four files contribute to coverage, including the initializer because it is Python source. An initializer can be analyzable without defining a named function.
4. The module contains an `Assign`. The target is a `Name` with `Store` context and the value is a `BinOp` with two loaded names.
5. Run `--quality --top 20 --file shop/legacy.py`. `empty-function` flags `pending_export` because its body has only `pass`. It also has a documentation finding.
6. Five parameters. The slash and star syntax separates categories. The variadic parameters `rest` and `extras` each count once.
7. Base 1, one `if`, one Boolean `and`. Score 3 and depth 1.
8. The module is `shop.pricing`, the relative level is 1 and the imported symbol is `TaxedCalculator`.
9. Only `round_value` gets one extra complexity point. `Calculator.subtotal` stays at 3.
10. The repeated module imports share the same scope and produce one duplicate import finding. The import inside a separate function belongs to another scope.
11. `pricing.py` has status `skipped` and a warning with code `ast_limit`. Other selected files can still be analyzed.
12. With an included local `json.py` the import is local and has the shadowing flag. Without that file it is classified as standard library.
13. Compare `json.loads()` objects after deleting `duration_seconds` from each. Identical inputs on the same interpreter give identical record order and content.
14. Run `python -m benchmarks.analysis_benchmark --repeats 5`. The two analysis modes both extract 3,000 symbols. The median difference includes complexity scoring and its associated quality and summary work.
15. Subscripted callables and attributes on call results have no safe static dotted callee. The outer calls are dynamic. `factory` is still recorded separately as a direct call.

## Interview questions and answers

| Question | Answer |
| --- | --- |
| What differs between a token and an AST node? | A token is a lexical unit. A node represents a grammatical construct and can connect several tokens or nodes. |
| Why can an AST be smaller than a concrete parse tree? | It omits details such as most punctuation and whitespace after recording the relevant structure. |
| What does `generic_visit` do? | It walks a node's AST children when using `ast.NodeVisitor`. |
| Why pass a scope instead of using only a name? | Different definitions can share a name, and scope identifies the lexical context. |
| Why normalize qualified names and IDs separately? | Names are for display and lookup. IDs add path and location so repeated definitions stay distinguishable. |
| Why analyze from one shared tree? | Parsing repeatedly wastes time and peak memory and can mix different source snapshots. |
| Does finding `obj.run()` resolve the invoked function? | No. The receiver and runtime binding can change, so the record describes a call site. |
| Why classify imports without importing? | Importing can execute module code and depends on runtime state. Path and interpreter metadata support cautious classification offline. |
| Can two functions of equal cyclomatic complexity have different performance? | Yes. The score counts syntactic decisions. Runtime cost depends on operations, input and execution paths. |
| What speeds up repeated exact searches? | Dictionaries map stable keys to already-sorted result buckets, avoiding repeated scans and AST parsing. |

## Debugging challenges

- **One file fails while its neighbors succeed.** Create a temporary file with an invalid encoding declaration. Inspect `status` and warning `code` in JSON, then fix the cookie and confirm that coverage changes.
- **A method appears missing.** Search `subtotal` first without a kind, then with `--type method` and `--type function`. Inspect which kind is attached and how it affects the standalone count.
- **A caller looks surprising.** Use `--calls --file shop/pricing.py --top 30` and compare decorator, default-expression and comprehension calls with the source. Reproduce one confusing case using `ast.dump` in a scratch script.
