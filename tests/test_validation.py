from invoiceguard_validator import check_tax_math, is_valid_gstin

# (quantity, rate, tax_rate, amount, discount)
ITEMS = [(2.0, 100.0, 18.0, 200.0, 0.0), (1.0, 50.0, 5.0, 50.0, 0.0)]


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


def test_round_off_is_allowed_in_total():
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 288.47, True, 0.0, -0.03) == []
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 288.47, True)  # unexplained gap still caught


def test_cess_is_included_in_total():
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 300.5, True, 12.0, 0.0) == []
    assert check_tax_math(ITEMS, 250.0, 19.25, 19.25, 0.0, 288.5, True, 12.0, 0.0)


def test_discount_reduces_the_taxable_line_amount():
    discounted = [(2.0, 100.0, 18.0, 180.0, 20.0)]
    assert check_tax_math(discounted, 180.0, 16.2, 16.2, 0.0, 212.4, True) == []
    wrong = [(2.0, 100.0, 18.0, 200.0, 20.0)]  # discount not applied to the amount
    assert check_tax_math(wrong, 180.0, 16.2, 16.2, 0.0, 212.4, True)
