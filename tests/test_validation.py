from invoiceguard_validator import check_tax_math, is_valid_gstin

ITEMS = [(2.0, 100.0, 18.0, 200.0), (1.0, 50.0, 5.0, 50.0)]


def test_valid_gstin():
    assert is_valid_gstin("27AAPFU0939F1ZV")


def test_wrong_checksum_is_rejected():
    assert not is_valid_gstin("27AAPFU0939F1ZA")


def test_bad_length_and_structure_are_rejected():
    assert not is_valid_gstin("27AAPFU0939F1Z")
    assert not is_valid_gstin("ABAAPFU0939F1ZV")
    assert not is_valid_gstin("")


def test_consistent_same_state_invoice_passes():
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 288.5, True) == []


def test_consistent_inter_state_invoice_passes():
    assert check_tax_math(ITEMS, 250.0, 0.0, 0.0, 38.5, 288.5, False) == []


def test_wrong_total_is_caught():
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 298.5, True)


def test_igst_on_same_state_invoice_is_caught():
    assert check_tax_math(ITEMS, 250.0, 0.0, 0.0, 38.5, 288.5, True)