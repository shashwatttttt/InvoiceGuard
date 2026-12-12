
import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from python.invoiceguard.export import to_csv, to_json, to_tally_xml

CLEAN = json.loads(Path("evals/labels/invoice_015.json").read_text(encoding="utf-8"))


def item(mutate=None):
    data = copy.deepcopy(CLEAN)
    if mutate:
        mutate(data)
    return {"name": "invoice_015", "decision": "approved", "data": data}


def test_csv_neutralises_formulas():
    out = to_csv([item(lambda d: d["supplier"].update(name='=HYPERLINK("http://evil")'))])
    assert "'=HYPERLINK" in out


def test_json_round_trips():
    parsed = json.loads(to_json([item()]))
    assert parsed[0]["invoice"]["invoice_number"] == CLEAN["invoice_number"]


def test_tally_entries_balance_to_zero():
    xml, skipped = to_tally_xml([item()])
    amounts = [float(a.text) for a in ET.fromstring(xml).iter("AMOUNT")]
    assert abs(sum(amounts)) < 0.005
    assert skipped == []


def test_tally_xml_escapes_untrusted_text():
    xml, _ = to_tally_xml([item(lambda d: d["supplier"].update(name="A & B <x>"))])
    names = [e.text for e in ET.fromstring(xml).iter("PARTYLEDGERNAME")]
    assert "A & B <x>" in names


def test_unreadable_date_is_skipped():
    _, skipped = to_tally_xml([item(lambda d: d.update(invoice_date="someday"))])
    assert skipped == ["invoice_015"]