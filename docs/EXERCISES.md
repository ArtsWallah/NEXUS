# Practice exercises

Try each task on a scratch copy. Run the example scan before and after each change, then run the tests.

## Beginner

1. **Count languages by hand.** Predict the file percentages for the example. Hint — include YAML and both notes in the denominator.
2. **Add an empty file.** Predict the effect on file count, bytes and lines. Hint — compare the empty files list and dashboard totals.
3. **Recognize another shell extension.** Classify `.ksh` as Shell. Hint — find the Shell entry in `_extension_map()`.
4. **Hide a folder.** Scan the example without its notes directory. Hint — the exclusion takes a basename.
5. **Read a report from Python.** Print the primary language from JSON. Hint — look under `stats`.

## Intermediate

6. **Change the tie-break rule.** Pick the larger language by total bytes when two programming languages have equal counts. Hint — use a separate sorted view for primary selection.
7. **Prove depth semantics.** Add a test with a two-level folder tree at depths 0, 1 and 2. Hint — convert the iterator to a list.
8. **Exercise mixed line endings.** Create a file that mixes CRLF, CR and LF with an unterminated tail. Hint — write bytes so the OS cannot translate them first.
9. **Extend duplicate coverage.** Create three identical files and one same-size file containing different bytes. Hint — verify both per-group and total redundant storage.
10. **Compare different text limits.** Run the fixture at two limits. Hint — compare file counts, analysis statuses and bytes.

## Advanced

11. **Benchmark duplicate detection.** Build a temporary fixture with many unique sizes and a second one with repeated sizes. Hint — measure with `time.perf_counter()` and compare runs with hashing disabled.
12. **Test interrupted overwrite.** Mock the JSON writer to raise after writing part of a report. Hint — check the old report and list the output directory afterward.
13. **Measure memory with and without the tree.** Generate a wide directory and render to a discard sink. Hint — use `tracemalloc` and reset the peak after scanning.

## Solutions

1. Five files yield 40% Plain Text and 20% each for JavaScript, Python and YAML.
2. Create an empty file with PowerShell's `New-Item examples/sample_repo/empty.txt -ItemType File`. The file count increases by one. Total bytes and physical line counts stay the same. The empty path appears in the list.
3. Append `ksh` to the Shell extension string, then check `LanguageDetector().detect("start.ksh") == ("Shell", "programming")`.
4. Run `python -m nexus scan examples/sample_repo --exclude notes --tree`. Expect three files and two subdirectories.
5. Run `python -m nexus scan examples/sample_repo --output report.json`. Open the report with `open("report.json", encoding="utf-8")`, call `json.load(stream)`, then print `data["stats"]["primary_programming_language"]`.
6. Filter to groups of category `programming` and sort with `key=lambda group: (-group.file_count, -group.size, group.language)`. Check a fixture where a tie in count chooses a different language because of bytes.
7. Use a fixture like `parent/child/file.py`. At depth 0 expect just the root. Depth 1 adds `parent/`, and depth 2 adds `child/`. The file first appears at depth 3.
8. Write `b"a\r\n\r\nb\rc\nlast"`. The result has five physical lines, one blank and four nonblank.
9. Write `b"same"` three times and `b"diff"` once. Assert that one group has three paths, two redundant copies, and eight recoverable bytes.
10. Compare `--max-text-bytes 10` and `--max-text-bytes 100`. Sizes and counts stay fixed. The larger limit makes text line totals available for the fixture.
11. Write one group using different lengths, and another using equal lengths with different contents. Time each with and without hashing, repeat, and compare the medians. The same-size fixture sends more bytes through the digest step.
12. Use `patch("nexus.reports.report_generator.write_json", side_effect=KeyboardInterrupt)`. Call `save_json(..., overwrite=True)` inside `assertRaises(KeyboardInterrupt)`. Confirm the old bytes remain and the directory has the original files only.
13. Call `tracemalloc.start()` before scanning. Record the scan peak, call `reset_peak()`, then exhaust `TreeBuilder().lines(result)` with a loop that discards each line. Record the new peak and repeat using a small depth.

## Interview questions

- How does a list implement LIFO behavior? What changes if you use a queue instead?
- Why does an iterative tree traversal handle deeper trees than Python recursion?
- Why group by size before hashing? What fixture creates the worst case?
- Why can a file count be complete while the line count remains partial?
- When would a bounded heap be preferable to sorting every file?
- Why does exclusive creation protect existing reports when two processes write concurrently?
