# Cyclomatic complexity in NEXUS

**Time complexity** describes how computation grows with input size. **Cyclomatic complexity** estimates how many independent decision paths a routine has. A loop over a million items can have a small complexity score. A short chain of unrelated conditions can have a high score even if each condition takes constant time.

Control flow is the order in which statements can execute. An `if` branches. A loop can repeat or exit. An exception handler offers an alternative path. Nesting asks how many statement-level blocks surround a point.

```mermaid
flowchart TD
    Start["Enter quote"] --> Taxable{"taxable?"}
    Taxable -- yes --> Total{"total > 0?"}
    Taxable -- no --> Untaxed["Return total"]
    Total -- yes --> Taxed["Return taxed total"]
    Total -- no --> Untaxed
```

## Exact scoring rules

Each named function or method starts at **1**.

| Construct | Added points |
| --- | ---: |
| `if` or `elif` | 1 each |
| `for`, `async for`, or `while` | 1 each |
| `except` handler | 1 each |
| Boolean `and` or `or` | 1 per additional operand in each Boolean node |
| Conditional expression `a if test else b` | 1 |
| Comprehension or generator expression | 1 per generator and 1 per filter, plus expression decisions inside |
| `match` | 1 for each refutable case pattern, plus 1 for each guard |
| `else`, `finally`, `with`, `try`, ordinary return | 0 |

An unguarded irrefutable wildcard or capture adds zero. A guarded capture adds its guard point. An OR-pattern is one case, and Boolean operators inside guards still count. The root `match` statement adds no separate point. Nested function, class and lambda subtrees are excluded from the enclosing function's score, including their headers. Named nested functions are scored separately.

For depth, entering an `if`, loop, `with`, `try` or `match` body adds one level. Alternate bodies occupy the same depth as their corresponding body, including try handlers and case bodies. An `elif` occupies the depth of its first `if` and adds another decision point. Comprehensions, conditional expressions and Boolean operators add decision points without adding statement depth.

Defaults are Low (1–5), Moderate (6–10), High (11–20) and Very High (21+). Configure boundaries with `--complexity-bands 4,8,15`. The separate `--quality-complexity` threshold defaults to 10.

## Dry runs

- `TaxedCalculator.quote` starts at 1. Its `if taxable and total > 0` adds 1 for the `if` and 1 for `and`. Score 3, depth 1.
- `Calculator.subtotal` starts at 1. Its generator plus filter adds 2. The nested `round_value` body belongs to a separate function. Score 3, depth 0.
- `discount` starts at 1. The gold literal pattern and its guard add 2. The silver literal adds 1, and the wildcard adds 0. Score 4, depth 1.
- `legacy_total` starts at 1. Two loops, three `if` statements, four short-circuit Boolean points and two handlers add 11. Score 12, depth 6.

This formula is an approximation over syntax. Other tools differ on Boolean decisions, comprehensions, exception branches, match patterns and nested definitions. This count does not measure testing completeness, business importance, runtime cost, or bug probability. Inspect high-scoring functions alongside their tests and responsibilities.
