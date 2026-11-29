4-bit up counter. On each rising clock edge: if `rst` is high, `count` becomes 0; else if `en` is high, `count` increments by 1 (wrapping at 15); otherwise it holds.
