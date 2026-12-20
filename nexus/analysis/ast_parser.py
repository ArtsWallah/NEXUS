"""Read and parse one bounded Python source file without executing it."""
import ast
import io
import os
import stat
import tokenize
import warnings
from dataclasses import dataclass
from pathlib import Path
from os import stat_result

from ..models.code_analysis import AnalysisWarning
from ..utils.helpers import is_link
from .config import AnalysisConfig


@dataclass(slots=True)
class ParsedFile:
    status: str
    tree: ast.Module | None = None
    physical_lines: int | None = None
    warning: AnalysisWarning | None = None


class PythonASTParser:
    """Parse Python 3.10 grammar using PEP 263 source encoding detection."""

    def __init__(self, config: AnalysisConfig) -> None:
        self.config = config

    @staticmethod
    def eligible(path: str) -> bool:
        return Path(path).suffix.casefold() in {".py", ".pyw", ".pyi"}

    def parse(self, path: Path, relative: str, expected: stat_result) -> ParsedFile:
        def issue(code: str, message: str, line: int | None = None,
                  status: str = "failed") -> ParsedFile:
            return ParsedFile(status, warning=AnalysisWarning(relative, code, message, line))

        if expected.st_size > self.config.max_source_bytes:
            return issue("source_limit", "Source byte limit exceeded.", status="skipped")
        try:
            before = path.lstat()
            if is_link(before) or not stat.S_ISREG(before.st_mode):
                return issue("changed", "Source changed before opening.")
            with path.open("rb") as stream:
                opened = os.fstat(stream.fileno())
                if (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != (
                    before.st_dev, before.st_ino, expected.st_size, expected.st_mtime_ns,
                ):
                    return issue("changed", "Source changed since discovery.")
                data = stream.read(min(expected.st_size + 1, self.config.max_source_bytes + 1))
                after = os.fstat(stream.fileno())
            current = path.lstat()
            if len(data) > self.config.max_source_bytes:
                return issue("source_limit", "Source byte limit exceeded.", status="skipped")
            if (len(data) != expected.st_size or after.st_size != opened.st_size
                    or after.st_mtime_ns != opened.st_mtime_ns or is_link(current)
                    or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)):
                return issue("changed", "Source changed during reading.")
            try:
                encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
                source = data.decode(encoding)
            except (SyntaxError, UnicodeError, LookupError):
                return issue("encoding_error", "Invalid or unsupported Python source encoding.")
            del data
            source = source.replace("\r\n", "\n").replace("\r", "\n")
            lines = source.count("\n") + int(bool(source) and not source.endswith("\n"))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                tree = ast.parse(source, filename=relative, feature_version=(3, 10))
            del source
            for count, _ in enumerate(ast.walk(tree), start=1):
                if count > self.config.max_ast_nodes:
                    return issue("ast_limit", "AST node limit exceeded.", status="skipped")
            return ParsedFile("analyzed", tree, lines)
        except SyntaxError as error:
            return issue("syntax_error", "Source could not be parsed as Python 3.10.", error.lineno)
        except UnicodeError:
            return issue("encoding_error", "Invalid text for Python source parsing.")
        except ValueError:
            return issue("syntax_error", "Source could not be parsed as Python 3.10.")
        except (RecursionError, MemoryError, OverflowError):
            return issue("parser_resource", "Python parser resource limit reached.", status="skipped")
        except FileNotFoundError:
            return issue("missing", "Source disappeared during analysis.")
        except OSError:
            return issue("unreadable", "Could not read Python source.")
