# Shop graph fixture

From the NEXUS checkout, run:

```powershell
python -m nexus graph examples/graph_sample --cycles --metrics --topological
python -m nexus impact examples/graph_sample --file shop/database.py
python -m nexus path examples/graph_sample --source main.py --target shop/database.py
```

The dependency graph has **13 nodes and 12 edges**. The package initializer and `shop/isolated.py` have no incident module edges. The two cycle modules import each other inside function bodies. Their SCC has one representative loop, `cycle_a → cycle_b → cycle_a`. A full dependency-first order is unavailable. Four weak components contain the checkout application, the cycle, and the two isolated modules.

`shop/database.py` has two direct dependents, payment and users. Auth and checkout are two edges away, and main is three. Five of 13 eligible modules are potentially affected. One shortest dependency path from main is `main → checkout → payment → database`. The cycle fixture adds mutual static calls between `ping` and `pong`, and `PaymentLogger` inherits from the explicitly aliased `Logger`.

The graph uses source files as data. The example does not require a real database, payment provider, or notification service.
