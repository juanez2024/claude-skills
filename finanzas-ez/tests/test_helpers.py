import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _common as cm  # noqa: E402


def test_alias_for():
    assert cm.alias_for("Eliana Marina Zaia Silva") == "EZ"
    assert cm.alias_for("Alimentos Tradición Artesanal S.A.S.") == "ATA"
    assert cm.alias_for("Tutti Alimentos S.A.S.") == "TUTTI"
    assert cm.alias_for("Lazza S.A.S.") == "LAZZA"
    assert cm.alias_for("Otra Empresa SAS") == "OTRA"
    assert cm.alias_for("EZ TREATS PERU S.A.C.") == "EZPERU"  # no debe colisionar con EZ


def test_pick_companies_by_alias_and_substring():
    cos = [{"id": 1, "name": "Lazza S.A.S.", "alias": "LAZZA", "partner_id": 9},
           {"id": 2, "name": "Tutti Alimentos S.A.S.", "alias": "TUTTI", "partner_id": 8}]
    assert [c["id"] for c in cm.pick_companies(cos, "tutti")] == [2]
    assert [c["id"] for c in cm.pick_companies(cos, "LAZZA,TUTTI")] == [1, 2]
    assert cm.pick_companies(cos, None) == cos  # ambas activas
    cos2 = cos + [{"id": 7, "name": "RADICI SAS", "alias": "RADICI", "partner_id": 1}]
    assert [c["id"] for c in cm.pick_companies(cos2, None)] == [1, 2]  # inactivas fuera por defecto


def test_pick_companies_alias_exact_beats_substring():
    cos = [{"id": 1, "name": "ELIANA MARINA ZAIA SILVA", "alias": "EZ", "partner_id": 1},
           {"id": 5, "name": "EZ TREATS PERU S.A.C.", "alias": "EZPERU", "partner_id": 2}]
    assert [c["id"] for c in cm.pick_companies(cos, "EZ")] == [1]
    assert [c["id"] for c in cm.pick_companies(cos, "peru")] == [5]


def test_bimestre():
    assert [cm.bimestre(m) for m in range(1, 13)] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]
    assert cm.bimestre_label(1) == "ene-feb" and cm.bimestre_label(6) == "nov-dic"


def test_month_from_group():
    assert cm.month_from_group({"__range": {"date:month": {"from": "2026-05-01", "to": "2026-06-01"}}}) == 5
    assert cm.month_from_group({"__range": {}}) is None


def test_year_domain_last_day():
    d = cm.year_domain(2026, 3, hasta_mes=6)
    assert ["date", "<=", "2026-06-30"] in d and ["company_id", "=", 3] in d


def test_fmt_and_pct():
    assert cm.fmt(1234567.4) == "1.234.567"
    assert cm.pct(0.0338) == "3.38%"


def test_load_config_does_not_override(tmp_path, monkeypatch):
    f = tmp_path / "config.env"
    f.write_text("# c\nexport ODOO_URL=\"https://x\"\nODOO_DB='db'\nBAD LINE\n")
    monkeypatch.setenv("ODOO_DB", "keep")
    monkeypatch.delenv("ODOO_URL", raising=False)
    cm.load_config(f)
    import os
    assert os.environ["ODOO_URL"] == "https://x" and os.environ["ODOO_DB"] == "keep"


def test_has_bank_credit_and_acc_code():
    lines = [{"account_id": [1, "11200545 Pagos Pendientes"], "debit": 0, "credit": 100},
             {"account_id": [2, "24950205 Impuesto RST"], "debit": 100, "credit": 0}]
    assert cm.acc_code(lines[1]) == "24950205"
    assert cm.has_bank_credit(lines) == 100
