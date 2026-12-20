# Shop pricing fixture

Run from the NEXUS checkout:

```powershell
python -m nexus analyze examples/analysis_sample --summary --quality --imports
python -m nexus search examples/analysis_sample --name Calculator --partial --type class
```

Expected default results by inspection:

- Four Python files, including `shop/__init__.py`. Two classes, seven standalone functions and five methods. The standalone count includes two nested functions. `quote_order` is the one async callable.
- Six import rows across four modules. `from .pricing import TaxedCalculator` is local. The other five rows are standard-library imports, including the repeated `os` import.
- Eighteen call sites. The default complexity average is 2.50, with eleven Low callables and one High callable. `legacy_total` scores 12 at depth 6. `discount` scores 4 and `Calculator.subtotal` and `TaxedCalculator.quote` each score 3.
- Ten maintainability indicators. `legacy_total` demonstrates a mutable default, broad and bare handlers, high complexity, deep nesting, and too many parameters. `pending_export` is an empty placeholder. These two functions lack public docstrings. The repeated import contributes a separate module finding.
- Seven of nine public callables and both public classes are documented.

`legacy.py` intentionally demonstrates maintainability findings. NEXUS examines the fixture without running its code.
