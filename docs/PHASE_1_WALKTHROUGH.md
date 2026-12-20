# Walk through a NEXUS scan

Run this from the repository root in PowerShell.

```powershell
python -m nexus scan examples/sample_repo --tree --duplicates
```

## 1. Start at the entry point

The `-m` flag asks Python to run a module by name. NEXUS is a package, so Python starts with [nexus/__main__.py](../nexus/__main__.py).

```python
from .cli import main

raise SystemExit(main())
```

- `from .cli import main` imports the function from `cli.py` inside the same package. The leading dot means “this package.”
- `main()` parses the command using `argparse`, validates the options, and returns an integer. Zero means success. The CLI uses 1 for a fatal I/O or scan error, and 130 for a cancelled scan. Argument errors exit with code 2.
- `SystemExit` carries that code back to the terminal.

```mermaid
flowchart TD
    Cmd["python -m nexus scan ..."] --> Start["nexus/__main__.py"]
    Start --> CLI["cli.main() validates options"]
    CLI --> Scan["RepositoryScanner.scan() walks folders"]
    Scan --> Analyze["FileAnalyzer counts lines"]
    Scan --> Dup["DuplicateDetector when enabled"]
    Scan --> Result["ScanResult"]
    Result --> Output["Dashboard or JSON"]
    Result --> Tree["Optional tree"]
```

## 2. Classes, objects, and dataclasses

A class defines behavior and state. An object is one instance of that class. These lines from [scanner.py](../nexus/core/scanner.py) run when the CLI creates its scanner.

```python
self.exclusions = DEFAULT_EXCLUSIONS.union(name.casefold() for name in exclusions)
self.analyzer = FileAnalyzer(max_text_bytes)
```

- `self` is the particular scanner being initialized. It keeps its own settings.
- `DEFAULT_EXCLUSIONS` is a `frozenset`, an immutable collection of unique items. `union` returns a new collection with the custom names added. `casefold()` lets `CACHE` and `cache` match the same rule.
- `FileAnalyzer(max_text_bytes)` creates the analyzer object the scanner will reuse for each file.

[repository.py](../nexus/models/repository.py) uses dataclasses for objects whose main job is carrying data. This is the complete definition of `ScanWarning`.

```python
@dataclass(slots=True)
class ScanWarning:
    path: str
    code: str
    message: str
```

- `@dataclass` generates methods such as the initializer. `slots=True` limits instances to the declared fields and avoids a per-instance dictionary.
- The three annotations tell readers and type checkers that each field holds a string.
- A call such as `ScanWarning("notes.txt", "missing", "File disappeared during analysis.")` creates one warning. `warning.path` retrieves its relative path.

## 3. Lists, stacks, and iterative depth-first search

A list keeps multiple items in order. The scanner uses separate lists for file records, directory strings, and warnings. It also uses a list as a **stack**, where the last item added is the first taken out.

```python
pending = [(root, "")]

while pending:
    current, directory_path = pending.pop()
```

- The initial tuple contains the repository's absolute path and an empty relative directory path.
- `while pending` repeats while the stack contains work.
- `pop()` removes the last pending tuple. Inside the loop, directory entries that pass the ignore rules are appended as `pending.append((Path(entry.path), relative))`.
- `os.scandir(current)` supplies directory entries as an iterator. The `with` block closes the operating system's directory handle before the next pending directory is processed.

This is iterative depth-first search (DFS). If the scan encounters `config`, then `notes`, then `src`, the stack dry run looks like this. Actual directory enumeration order can vary, so the scanner sorts the results afterward.

| Event | Stack from bottom to top |
| --- | --- |
| Start | `[root]` |
| Visit root and queue its directories | `[config, notes, src]` |
| Pop and visit `src` | `[config, notes]` |
| Pop and visit `notes` | `[config]` |
| Pop and visit `config` | `[]` |

If `src` has a child directory, that child goes on the top of the stack and is visited before `notes`. Because Python function calls do not represent the folder depth, a deep path does not consume Python's recursion budget.

## 4. Streaming bytes and counting text lines

[FileAnalyzer](../nexus/core/file_analyzer.py) checks file type and size before reading. It uses byte chunks and an incremental decoder for eligible text.

```python
with path.open("rb") as stream:
    first = stream.read(min(CHUNK_SIZE, item.size))
    sample = first[:8192]
```

- `"rb"` opens for binary reading. A byte is a stored unit, and a text character may need several bytes.
- `min(CHUNK_SIZE, item.size)` caps the first read at 64 KiB or the recorded file size, whichever is smaller.
- `first[:8192]` supplies the prefix for encoding and binary checks. The analyzer passes the first block into the counter so it gets counted once.

```python
remaining -= len(block)
parts = decoder.decode(block, final=remaining == 0).split("\n")
tail = parts.pop()
```

- Each block reduces the number of bytes left. The next read is also limited to the remaining bytes.
- The decoder remembers incomplete multi-byte characters and converts CRLF and CR to LF. The final call also detects an incomplete encoded character at the end.
- Splitting at LF gives complete physical lines plus one possible partial tail. The scanner carries forward whether that tail exists and whether it contains non-whitespace.

If one block ends with `a\r` and the next begins with `\n\n b`, the CR and first LF form one line ending. The next LF ends a blank line. The final ` b` counts as a third physical line even without a trailing newline.

## 5. Dictionaries and totals

A dictionary maps each unique key to a value. Here a language name is the key and its `LanguageStats` object is the value.

```python
if item.language not in by_language:
    by_language[item.language] = LanguageStats(item.language, item.category)
group = by_language[item.language]
group.file_count += 1
group.size += item.size
```

- The first file of a language creates its record. Later files reuse it.
- The group accumulates file count and bytes. The scanner also adds nonblank lines when a count is available.
- The denominator for a language percentage is all scanned files. In the example, two Plain Text files out of five give 40%. Python and JavaScript each give 20%. Among programming languages, JavaScript comes first alphabetically when counts tie.

## 6. SHA-256 and duplicates

[DuplicateDetector](../nexus/core/duplicate_detector.py) collects candidate groups by byte size before reading them.

```python
by_size: dict[int, list[FileMetadata]] = defaultdict(list)
for item in files:
    if item.size:
        by_size[item.size].append(item)
```

- Each size maps to a list of files. `defaultdict(list)` creates an empty list when a size first appears.
- An empty file has size zero, and zero is false in a condition, so empty files stay out of duplicate groups.
- A size with only one file cannot have a duplicate. In the remaining groups, the detector calls `digest.update(chunk)` for each block read and uses `digest.hexdigest()` as the grouping key. SHA-256 produces a fixed-length digest from the bytes, so identical bytes produce the same key.

Dry run: `same`, `same`, `same` and `diff` all enter the 4-byte bucket. The three identical files enter the same digest group. The fourth file has another digest. Keeping one file leaves two redundant copies, so the report estimates `2 × 4 = 8` recoverable bytes.

## 7. Generators, exceptions, and JSON

A generator yields a value and pauses until its caller asks for the next one. [TreeBuilder](../nexus/core/tree_builder.py) yields the current printable row with `yield "".join(prefix) + (end if last else branch) + label`. The prefix list keeps one indentation segment per level. Once a directory's children are exhausted, the builder pops that stack level and its indentation.

Files can disappear between listing and reading. [FileAnalyzer](../nexus/core/file_analyzer.py) handles that case explicitly.

```python
except FileNotFoundError:
    item.status = "missing"
    return item, ScanWarning(relative, item.status, "File disappeared during analysis.")
```

The file's previously observed metadata remains in the report. Its line counts stay unavailable, and the scan continues with the next file. Other readable files still contribute to the totals.

JSON serialization converts Python values into JSON text. [write_json()](../nexus/reports/report_generator.py) uses this line to turn a dataclass into named fields:

```python
return {field.name: getattr(value, field.name) for field in fields(value)}
```

`fields(value)` provides the declared names and `getattr()` retrieves each value. The encoder writes chunks via `encoder.iterencode(value)`, keeping output memory bounded by records and chunks. An unavailable Python value of `None` becomes JSON `null`. Pass `--json` to send the document to stdout or `--output report.json` to save it.

## 8. Time and space complexity

Let F represent files, D represent directories, T represent bytes analyzed as text, and B represent bytes read for duplicate candidates.

| Operation | Time | Extra space |
| --- | --- | --- |
| Scan and count lines | O(F + D + T), plus sorting and visited ignored entries | Metadata and pending work scale with the entries and path lengths. Text buffers are bounded by the chunk size. |
| Sort recorded paths | O(F log F + D log D) worst case for path comparisons | Sort working storage can grow with the number of entries. |
| Detect duplicates | O(F + B) expected for grouping and reading, plus sorting the groups and their paths | O(F) candidate references and one fixed-size read buffer. |
| Render a tree | Sort sibling lists, then spend time proportional to emitted text | A temporary child index and a stack with one frame per active depth. |

Big-O describes how work grows with input size. It does not predict wall-clock seconds. Compare it with the measured [benchmark](BENCHMARKS.md), then try the fixture with and without `--duplicates`.
