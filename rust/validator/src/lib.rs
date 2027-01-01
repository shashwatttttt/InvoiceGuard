use pyo3::prelude::*;
mod guard;

const CHARSET: &str = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

/// Compute the 15th character of a GSTIN from its first 14 characters.
fn checksum_char(first14: &str) -> Option<char> {
    let mut total: usize = 0;
    for (i, c) in first14.chars().enumerate() {
        let value = CHARSET.find(c)?;
        let factor = if i % 2 == 0 { 1 } else { 2 };
        let product = value * factor;
        total += product / 36 + product % 36;
    }
    CHARSET.chars().nth((36 - total % 36) % 36)
}

/// True if the text is a structurally valid GSTIN with a correct checksum.
pub fn is_valid_gstin(gstin: &str) -> bool {
    let gstin = gstin.trim().to_uppercase();
    let chars: Vec<char> = gstin.chars().collect();
    if chars.len() != 15 {
        return false;
    }

    let digit = |i: usize| chars[i].is_ascii_digit();
    let letter = |i: usize| chars[i].is_ascii_uppercase();

    let state_ok = digit(0) && digit(1);
    let pan_ok = (2..7).all(letter) && (7..11).all(digit) && letter(11);
    let entity_ok = matches!(chars[12], '1'..='9' | 'A'..='Z');
    let z_ok = chars[13] == 'Z';
    if !(state_ok && pan_ok && entity_ok && z_ok) {
        return false;
    }

    let first14: String = chars[..14].iter().collect();
    checksum_char(&first14) == Some(chars[14])
}

// ---------- Tax math ----------

const TOLERANCE: f64 = 0.01; // for values that should match exactly
const TAX_TOLERANCE: f64 = 0.02; // for halved or rounded tax amounts

pub struct LineItem {
    pub quantity: f64,
    pub rate: f64,
    pub tax_rate: f64,
    pub amount: f64,
    /// Discount on the line, already deducted from `amount`.
    pub discount: f64,
}

pub struct Totals {
    pub taxable_value: f64,
    pub cgst: f64,
    pub sgst: f64,
    pub igst: f64,
    pub total: f64,
    /// Compensation cess, if charged.
    pub cess: f64,
    /// Rounding adjustment added to (or subtracted from) the invoice total.
    pub round_off: f64,
}

fn close(a: f64, b: f64, tolerance: f64) -> bool {
    (a - b).abs() <= tolerance
}

/// Returns a list of problems. An empty list means the math is consistent.
pub fn check_tax_math(items: &[LineItem], totals: &Totals, same_state: bool) -> Vec<String> {
    let mut problems = Vec::new();

    for (i, item) in items.iter().enumerate() {
        let expected = item.quantity * item.rate - item.discount;
        if !close(expected, item.amount, TOLERANCE) {
            if item.discount.abs() <= TOLERANCE {
                problems.push(format!(
                    "line {}: quantity x rate is {:.2} but the amount is {:.2}",
                    i + 1,
                    expected,
                    item.amount
                ));
            } else {
                problems.push(format!(
                    "line {}: quantity x rate minus discount is {:.2} but the amount is {:.2}",
                    i + 1,
                    expected,
                    item.amount
                ));
            }
        }
    }

    let sum_amounts: f64 = items.iter().map(|item| item.amount).sum();
    if !close(sum_amounts, totals.taxable_value, TOLERANCE) {
        problems.push(format!(
            "taxable value {:.2} does not match the sum of line amounts {:.2}",
            totals.taxable_value, sum_amounts
        ));
    }

    let expected_tax: f64 = items
        .iter()
        .map(|item| item.amount * item.tax_rate / 100.0)
        .sum();

    if same_state {
        if !close(totals.igst, 0.0, TOLERANCE) {
            problems.push("IGST is charged on a same-state invoice".to_string());
        }
        if !close(totals.cgst, totals.sgst, TOLERANCE) {
            problems.push(format!(
                "CGST {:.2} and SGST {:.2} should be equal",
                totals.cgst, totals.sgst
            ));
        }
        if !close(totals.cgst + totals.sgst, expected_tax, TAX_TOLERANCE) {
            problems.push(format!(
                "CGST + SGST is {:.2} but the line items imply {:.2}",
                totals.cgst + totals.sgst,
                expected_tax
            ));
        }
    } else {
        if !close(totals.cgst, 0.0, TOLERANCE) || !close(totals.sgst, 0.0, TOLERANCE) {
            problems.push("CGST or SGST is charged on an inter-state invoice".to_string());
        }
        if !close(totals.igst, expected_tax, TAX_TOLERANCE) {
            problems.push(format!(
                "IGST is {:.2} but the line items imply {:.2}",
                totals.igst, expected_tax
            ));
        }
    }

    let expected_total =
        totals.taxable_value + totals.cgst + totals.sgst + totals.igst + totals.cess + totals.round_off;
    if !close(totals.total, expected_total, TAX_TOLERANCE) {
        problems.push(format!(
            "total {:.2} does not match taxable value plus taxes {:.2}",
            totals.total, expected_total
        ));
    }

    problems
}

// ---------- Python bindings ----------

#[pyfunction]
#[pyo3(name = "is_valid_gstin")]
fn py_is_valid_gstin(gstin: &str) -> bool {
    is_valid_gstin(gstin)
}

#[pyfunction]
#[pyo3(name = "check_tax_math")]
#[pyo3(signature = (items, taxable_value, cgst, sgst, igst, total, same_state, cess=0.0, round_off=0.0))]
#[allow(clippy::too_many_arguments)]
fn py_check_tax_math(
    items: Vec<(f64, f64, f64, f64, f64)>, // (quantity, rate, tax_rate, amount, discount)
    taxable_value: f64,
    cgst: f64,
    sgst: f64,
    igst: f64,
    total: f64,
    same_state: bool,
    cess: f64,
    round_off: f64,
) -> Vec<String> {
    let items: Vec<LineItem> = items
        .into_iter()
        .map(|(quantity, rate, tax_rate, amount, discount)| LineItem {
            quantity,
            rate,
            tax_rate,
            amount,
            discount,
        })
        .collect();
    let totals = Totals {
        taxable_value,
        cgst,
        sgst,
        igst,
        total,
        cess,
        round_off,
    };
    check_tax_math(&items, &totals, same_state)
}

#[pyfunction]
#[pyo3(name = "scan_text")]
fn py_scan_text(text: &str) -> Vec<String> {
    guard::scan_text(text)
}

#[pymodule]
fn invoiceguard_validator(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(py_is_valid_gstin, m)?)?;
    m.add_function(wrap_pyfunction!(py_check_tax_math, m)?)?;
    m.add_function(wrap_pyfunction!(py_scan_text, m)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_a_valid_gstin() {
        assert!(is_valid_gstin("27AAPFU0939F1ZV"));
    }

    #[test]
    fn rejects_a_wrong_checksum() {
        assert!(!is_valid_gstin("27AAPFU0939F1ZA"));
    }

    #[test]
    fn rejects_wrong_length_and_structure() {
        assert!(!is_valid_gstin("27AAPFU0939F1Z"));
        assert!(!is_valid_gstin("ABAAPFU0939F1ZV"));
        assert!(!is_valid_gstin(""));
    }

    fn sample_items() -> Vec<LineItem> {
        vec![
            LineItem {
                quantity: 2.0,
                rate: 100.0,
                tax_rate: 18.0,
                amount: 200.0,
                discount: 0.0,
            },
            LineItem {
                quantity: 1.0,
                rate: 50.0,
                tax_rate: 5.0,
                amount: 50.0,
                discount: 0.0,
            },
        ]
    }

    fn totals(taxable: f64, cgst: f64, sgst: f64, igst: f64, total: f64) -> Totals {
        Totals {
            taxable_value: taxable,
            cgst,
            sgst,
            igst,
            total,
            cess: 0.0,
            round_off: 0.0,
        }
    }

    #[test]
    fn accepts_consistent_same_state_invoice() {
        let totals = totals(250.0, 19.25, 19.25, 0.0, 288.5);
        assert!(check_tax_math(&sample_items(), &totals, true).is_empty());
    }

    #[test]
    fn accepts_consistent_inter_state_invoice() {
        let totals = totals(250.0, 0.0, 0.0, 38.5, 288.5);
        assert!(check_tax_math(&sample_items(), &totals, false).is_empty());
    }

    #[test]
    fn catches_a_wrong_total() {
        let totals = totals(250.0, 19.25, 19.25, 0.0, 298.5);
        assert!(!check_tax_math(&sample_items(), &totals, true).is_empty());
    }

    #[test]
    fn catches_igst_on_a_same_state_invoice() {
        let totals = totals(250.0, 0.0, 0.0, 38.5, 288.5);
        assert!(!check_tax_math(&sample_items(), &totals, true).is_empty());
    }

    #[test]
    fn catches_a_bad_line_item() {
        let mut items = sample_items();
        items[0].amount = 210.0;
        let totals = totals(260.0, 19.25, 19.25, 0.0, 298.5);
        assert!(!check_tax_math(&items, &totals, true).is_empty());
    }

    #[test]
    fn accepts_a_round_off_adjustment() {
        let mut totals = totals(250.0, 19.25, 19.25, 0.0, 288.47);
        totals.round_off = -0.03;
        assert!(check_tax_math(&sample_items(), &totals, true).is_empty());
        totals.total = 288.5; // unaccounted difference is still caught
        assert!(!check_tax_math(&sample_items(), &totals, true).is_empty());
    }

    #[test]
    fn accepts_a_line_discount() {
        let items = vec![LineItem {
            quantity: 2.0,
            rate: 100.0,
            tax_rate: 18.0,
            amount: 180.0,
            discount: 20.0,
        }];
        let totals = Totals {
            taxable_value: 180.0,
            cgst: 16.2,
            sgst: 16.2,
            igst: 0.0,
            total: 212.4,
            cess: 0.0,
            round_off: 0.0,
        };
        assert!(check_tax_math(&items, &totals, true).is_empty());

        let wrong = vec![LineItem {
            quantity: 2.0,
            rate: 100.0,
            tax_rate: 18.0,
            amount: 200.0,
            discount: 20.0,
        }];
        assert!(!check_tax_math(&wrong, &totals, true).is_empty());
    }

    #[test]
    fn accepts_cess_in_the_total() {
        let mut totals = totals(250.0, 19.25, 19.25, 0.0, 300.5);
        totals.cess = 12.0;
        assert!(check_tax_math(&sample_items(), &totals, true).is_empty());
        totals.total = 288.5; // cess omitted from total is caught
        assert!(!check_tax_math(&sample_items(), &totals, true).is_empty());
    }
}
