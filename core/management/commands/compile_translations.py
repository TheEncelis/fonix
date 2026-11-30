"""Build Django gettext catalogs (.po + .mo) without GNU gettext.

    python manage.py compile_translations          # build locale/{uz,ru}/LC_MESSAGES/django.(po|mo)
    python manage.py compile_translations --check  # list msgids that still need a translation

English is the source language (msgids). Translations live in
``locale/strings.py`` as ``{"English msgid": ("Uzbek", "Russian")}``.
The command extracts every msgid used in templates ({% trans %}, {% blocktrans %})
and Python code (_(), gettext(), gettext_lazy()), so missing strings are reported.
"""

import importlib.util
import re
from pathlib import Path

import polib
from django.conf import settings
from django.core.management.base import BaseCommand

BASE = Path(settings.BASE_DIR)
LANGS = ("uz", "ru")

TRANS_RE = re.compile(r"""\{%\s*(?:trans|translate)\s+(?P<q>["'])(?P<msg>.+?)(?P=q)(?:\s+as\s+\w+)?\s*%\}""", re.S)
BLOCK_RE = re.compile(r"\{%\s*(?:blocktrans|blocktranslate)(?P<args>[^%]*)%\}(?P<body>.*?)\{%\s*(?:endblocktrans|endblocktranslate)\s*%\}", re.S)
PY_RE = re.compile(r"""(?<![\w.])(?:_|gettext|gettext_lazy|pgettext_lazy)\(\s*(?P<q>["'])(?P<msg>(?:\\.|(?!(?P=q)).)*?)(?P=q)\s*[,)]""", re.S)
VAR_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

SKIP_DIRS = {"node_modules", "staticfiles", "media", "private_media", ".git", "migrations", "locale"}


def iter_files(patterns):
    for pattern in patterns:
        for path in BASE.rglob(pattern):
            if not any(part in SKIP_DIRS for part in path.relative_to(BASE).parts):
                yield path


def extract() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in iter_files(["*.html", "*.txt"]):
        text = path.read_text(encoding="utf-8")
        for m in TRANS_RE.finditer(text):
            found.setdefault(m.group("msg"), set()).add(str(path.relative_to(BASE)))
        for m in BLOCK_RE.finditer(text):
            body = m.group("body")
            if "trimmed" in m.group("args"):
                body = " ".join(body.split())
            msg = VAR_RE.sub(lambda v: f"%({v.group(1)})s", body)
            found.setdefault(msg, set()).add(str(path.relative_to(BASE)))
    for path in iter_files(["*.py"]):
        if path.name.startswith("strings") or path.name in {"compile_translations.py", "settings.py"} or "tests" in path.name:
            continue
        text = path.read_text(encoding="utf-8")
        for m in PY_RE.finditer(text):
            msg = m.group("msg").encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8") \
                if "\\" in m.group("msg") else m.group("msg")
            found.setdefault(msg, set()).add(str(path.relative_to(BASE)))
    return found


def load_strings() -> dict:
    """Merge every locale/strings*.py file (each defines a STRINGS dict)."""
    merged = {}
    for path in sorted((BASE / "locale").glob("strings*.py")):
        spec = importlib.util.spec_from_file_location(f"fonix_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        merged.update(module.STRINGS)
    return merged


class Command(BaseCommand):
    help = "Extract translatable strings and compile uz/ru gettext catalogs (no GNU gettext required)."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Only report missing translations")

    def handle(self, *args, **opts):
        found = extract()
        strings = load_strings()
        missing = sorted(m for m in found if m not in strings)
        unused = sorted(m for m in strings if m not in found)
        if missing:
            self.stdout.write(self.style.WARNING(f"{len(missing)} msgids without translation:"))
            for m in missing:
                self.stdout.write(f"  {m!r}  <- {sorted(found[m])[0]}")
        if opts["check"]:
            self.stdout.write(f"{len(found)} msgids found, {len(unused)} unused entries in strings.py")
            return

        for idx, lang in enumerate(LANGS):
            po = polib.POFile()
            po.metadata = {
                "Project-Id-Version": "Fonix 1.0",
                "Language": lang,
                "MIME-Version": "1.0",
                "Content-Type": "text/plain; charset=UTF-8",
                "Content-Transfer-Encoding": "8bit",
                "Plural-Forms": "nplurals=2; plural=(n != 1);" if lang == "uz" else
                "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
            }
            # Every entry is compiled, including msgids that come from Django itself
            # (e.g. "This field is required.") so Fonix can override their wording.
            for msgid in sorted(set(found) | set(strings)):
                if msgid not in strings:
                    continue
                msgstr = strings[msgid][idx]
                if not msgstr:
                    continue
                entry = polib.POEntry(msgid=msgid, msgstr=msgstr,
                                      occurrences=[(f, "") for f in sorted(found.get(msgid, []))[:3]])
                if "%(" in msgid:
                    entry.flags.append("python-format")
                po.append(entry)
            out_dir = BASE / "locale" / lang / "LC_MESSAGES"
            out_dir.mkdir(parents=True, exist_ok=True)
            po.save(str(out_dir / "django.po"))
            po.save_as_mofile(str(out_dir / "django.mo"))
            self.stdout.write(self.style.SUCCESS(f"{lang}: {len(po)} strings compiled"))
