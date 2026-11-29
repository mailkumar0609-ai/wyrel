Serial CRC-8 (poly 0x07). Reset clears crc. When en: fb = crc[7] XOR din; crc = (crc << 1) XOR (fb ? 0x07 : 0).
