# Phase 1 guide

NEXUS scans a directory and answers inventory questions such as which languages appear, how much space files occupy, and which paths hold duplicate data.

## Follow a scan

1. `python -m nexus scan examples/sample_repo --tree --duplicates` starts `nexus/__main__.py`, which calls `cli.main()`.
2. `argparse` parses the directory and flags. `RepositoryScanner.scan()` validates the root and uses a list of pending directories to visit each directory in turn.
3. `FileAnalyzer.analyze()` combines filesystem metadata with a label from `LanguageDetector.detect()`. For eligible text, it counts physical and blank lines. A trailing newline ends its current line. An unterminated final line is counted too. For example, `a\n\n b` has three physical lines, one blank, and two nonblank.
4. `_statistics()` aggregates the `FileMetadata` records into `RepositoryStats`. If requested, `DuplicateDetector.detect()` groups nonempty files by size first, then hashes candidate content in chunks.
5. `ScanResult` carries the metadata, statistics and diagnostics. `TreeBuilder.lines()` yields one rendered line at a time. `dashboard()` displays the summary and `write_json()` serializes the same model.

The utilities module holds limits and exclusion defaults, stderr logging, timestamp formatting, reparse-point detection and byte formatting.

## Use the scanner from Python

```python
from nexus.core.scanner import RepositoryScanner

scanner = RepositoryScanner(exclusions=["generated"], max_text_bytes=1024)
result = scanner.scan("examples/sample_repo", duplicates=True)
print(result.stats.total_files)
for item in result.files:
    print(item.path, item.language, item.status)
```

A JSON report marks unavailable counts with `null`. The result can have a warning even when a file has a usable path and size. A skipped link has a warning but no file metadata, since its target is outside the scan contract.

## Run and debug

Use `python -m nexus scan --help` for the scan flags. Add `--verbose` for stderr progress and inspect file statuses with `--json`. To step through the fixture scan with Python's debugger, run `python -m pdb -m nexus scan examples/sample_repo`. Set a breakpoint with `b nexus/core/scanner.py:77`, using a current line number from the body of `scan()`, and enter `c` to continue to it. Use `n` to advance one line, `s` to step into a call, and `p directory` to inspect the argument. Run `python -m unittest discover -s tests -v` after making changes.

## Make a small change

Add a recognized extension to the corresponding group in `language_detector.py`, then add a matching case to `test_language_detection`. For a new report field, update its dataclass and the scanner that populates it. Check the CLI and JSON tests, and consider updating the schema version for a breaking output change.
