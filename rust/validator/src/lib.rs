use pyo3::prelude::*;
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

#[pyfunction]
#[pyo3(name = "is_valid_gstin")]
fn py_is_valid_gstin(gstin: &str) -> bool {
    is_valid_gstin(gstin)
}

#[pymodule]
fn invoiceguard_validator(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(py_is_valid_gstin, m)?)?;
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
}