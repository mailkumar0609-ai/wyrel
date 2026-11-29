BCD digit counter 0-9. On rising clock: rst clears; else if en, count up, wrapping from 9 to 0. carry = en AND digit==9 (combinational), used to cascade digits.
