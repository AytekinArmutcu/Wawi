"""
Nach dem Löschen eines Artikels zeigt der Reiter „Artikel“ die übrigen.

`PUT /articles/{id}` antwortet mit `{article, duplicate_variants_removed,
message}`. `useArticleDetail.deleteVariant` legte bis 2026-10-07 die ganze
Antwort als Produkt ab: danach fehlten `variants`, `name` und alle Schalter,
der Reiter stand auf „Keine Artikel“, bis die Seite neu geladen wurde.
`saveArticle` las die Hülle schon richtig.

Sucher über beide Seiten: der Server liefert das Produkt unter `article`,
und jede Stelle im Hook, die die Antwort eines `PUT /articles` ablegt, packt
sie aus. Seit 2026-11-25 löscht `deleteVariant` über
`DELETE /articles/{id}/variants/{variant_id}`; die Antwort trägt das Produkt
ebenfalls unter `article`, für sie gilt dasselbe.
"""
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
HOOK = WURZEL / "frontend/src/components/article-detail/useArticleDetail.js"
ROUTE = WURZEL / "backend/routes/articles.py"


def test_server_liefert_das_produkt_unter_article():
    quelle = ROUTE.read_text(encoding="utf-8")
    for funktion in ("async def update_article(", "async def delete_variant("):
        rumpf = quelle[quelle.index(funktion):]
        rumpf = rumpf[:rumpf.index("\n@router.")]
        assert '"article": article' in rumpf, funktion


def test_hook_packt_die_antwort_aus():
    quelle = HOOK.read_text(encoding="utf-8")
    speichern = list(re.finditer(r"const (\w+) = await apiClient\.put\(`/articles/\$\{articleId\}`", quelle))
    loeschen = list(re.finditer(
        r"const (\w+) = await apiClient\.delete\(`/articles/\$\{articleId\}/variants/", quelle))
    assert speichern, "saveArticle erwartet"
    assert loeschen, "deleteVariant erwartet"
    aufrufe = speichern + loeschen
    for treffer in aufrufe:
        name = treffer.group(1)
        danach = quelle[treffer.end():treffer.end() + 600]
        abgelegt = re.findall(rf"setArticle\(([^)]*{name}\.data[^)]*)\)", danach)
        direkt = [a for a in abgelegt if a.strip() == f"{name}.data"]
        assert not direkt, f"setArticle({name}.data) legt die Antwort-Huelle als Produkt ab"
