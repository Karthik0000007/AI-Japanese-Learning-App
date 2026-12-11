"""tests/test_i18n.py — The English and Japanese interface text (static/i18n/*.json) match the code."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
EN = json.loads((ROOT / "static/i18n/en.json").read_text(encoding="utf-8"))
JA = json.loads((ROOT / "static/i18n/ja.json").read_text(encoding="utf-8"))
_SOURCE = "\n".join(
    p.read_text(encoding="utf-8")
    for p in [*sorted((ROOT / "static/js").rglob("*.js")), ROOT / "templates/index.html"]
)
# Without comments (the examples in utils/i18n.js are not real keys)
CODE = re.sub(r"/\*\*.*?\*/|<!--.*?-->|(?:^|\s)//\s[^\n]*", "", _SOURCE, flags=re.S | re.M)

JAPANESE = re.compile(r"[぀-ヿ一-鿿]")
PLACEHOLDER = re.compile(r"\{(\w+)\}")
# Keys built at run time: t('mode.' + m), t("deck." + id), t("kind." + type), t('mine.from_' + source)
DYNAMIC = {
    "mode.": re.search(r"const modes = \[(.*?)\]", CODE, re.S).group(1),
    "deck.": '"business", "mine"',
    "kind.": '"vocab", "kanji", "grammar", "keigo", "business", "sentence"',
    "mine.from_": '"tutor", "example", "lookup", "manual"',
}
NOT_TRANSLATED = {"settings.ui_en"}   # "English" is written in English in both languages


def _literal_keys() -> set[str]:
    """Keys the code names literally: t('a.b'), t("a.b", …), tHint('a.b'), v-t="'a.b'".
    Not a prefix that a key is built from: t('mine.from_' + source)."""
    calls = re.findall(r"""\b(?:t|tHint)\(\s*['"]([\w.]+\w)['"]\s*[,)]""", CODE)
    directives = re.findall(r"""v-t="'([\w.]+\w)'\"""", CODE)
    return set(calls) | set(directives)


def _dynamic_keys() -> set[str]:
    keys = set()
    for prefix, names in DYNAMIC.items():
        for name in re.findall(r'"(\w+)"', names):
            keys.add(prefix + name)
            if prefix == "mode.":
                keys.add(f"mode.{name}_help")
    return keys


def test_both_languages_have_the_same_keys():
    assert set(EN) == set(JA)


@pytest.mark.parametrize("key", sorted(EN))
def test_text_is_present_and_has_the_same_placeholders(key):
    assert EN[key].strip() and JA[key].strip()
    assert set(PLACEHOLDER.findall(EN[key])) == set(PLACEHOLDER.findall(JA[key])), key


def test_japanese_text_is_japanese():
    untranslated = [k for k, v in JA.items() if not JAPANESE.search(v) and k not in NOT_TRANSLATED]
    assert untranslated == []


def test_every_key_the_code_uses_exists():
    missing = sorted((_literal_keys() | _dynamic_keys()) - set(EN))
    assert missing == []


def test_every_key_is_used():
    """No leftovers: each key is named in the code (literally or as a quoted constant) or built at run time."""
    quoted = set(re.findall(r"""['"]([\w]+\.[\w]+)['"]""", CODE))
    unused = sorted(set(EN) - _literal_keys() - _dynamic_keys() - quoted)
    assert unused == []


def test_ui_language_setting_accepts_the_three_languages():
    from core.settings_store import VALIDATORS
    assert all(VALIDATORS["ui_language"](v) for v in ("en", "ja", "ja+en"))
    assert not VALIDATORS["ui_language"]("fr")
