"""Classify files using case-insensitive names and extensions."""
from pathlib import PurePath


def _extension_map() -> dict[str, tuple[str, str]]:
    groups = {
        "programming": {
            "Python": "py pyw pyi", "JavaScript": "js mjs cjs jsx",
            "TypeScript": "ts tsx mts cts", "Java": "java", "C": "c h",
            "C++": "cc cpp cxx hpp hxx hh", "C#": "cs", "Go": "go",
            "Rust": "rs", "PHP": "php", "Ruby": "rb", "Kotlin": "kt kts",
            "Swift": "swift", "SQL": "sql", "Shell": "sh bash zsh fish ksh",
            "PowerShell": "ps1 psm1 psd1", "Dart": "dart",
        },
        "markup": {"HTML": "html htm", "XML": "xml svg xhtml"},
        "stylesheet": {"CSS": "css", "SCSS": "scss"},
        "configuration": {
            "JSON": "json jsonc", "YAML": "yaml yml",
            "Configuration": "ini cfg conf toml env properties",
        },
        "documentation": {"Markdown": "md markdown", "Plain Text": "txt rst"},
        "binary": {
            "Binary": "exe dll obj o so pyc class png jpeg jpg gif webp ico "
                      "pdf zip gz 7z tar mp3 mp4 wav woff woff2 sqlite db",
        },
    }
    return {
        "." + extension: (language, category)
        for category, languages in groups.items()
        for language, extensions in languages.items()
        for extension in extensions.split()
    }


_EXTENSIONS = _extension_map()


class LanguageDetector:
    """Provide a best-effort label without reading file contents."""

    def detect(self, name: str) -> tuple[str, str]:
        name = name.casefold()
        if name == "dockerfile" or name.startswith("dockerfile."):
            return "Dockerfile", "configuration"
        if name in {".gitignore", ".gitattributes", ".editorconfig", "makefile"}:
            return "Configuration", "configuration"
        if name == ".env" or name.startswith(".env."):
            return "Configuration", "configuration"
        if name in {"readme", "license", "copying", "changelog"}:
            return "Plain Text", "documentation"
        if name in {"gemfile", "rakefile"}:
            return "Ruby", "programming"
        return _EXTENSIONS.get(PurePath(name).suffix, ("Unknown", "unknown"))
