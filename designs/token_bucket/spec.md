Token-bucket rate limiter. All registers update on the rising clock edge; synchronous reset sets tokens = 0, dropped = 0 and the internal refill counter tick_cnt = 0.

- Refill: an internal 4-bit counter tick_cnt counts 0, 1, ..., period, 0, ... (it wraps to 0 on the edge where tick_cnt == period, otherwise increments). A refill happens on every edge where tick_cnt == period (so one token per period+1 cycles; period = 0 refills every cycle). The comparison uses the current period input.
- grant (combinational) = req AND tokens != 0.
- On each edge: tokens_next = tokens - grant + refill, then clamped to at most burst (using the current burst input, so lowering burst immediately clamps tokens down on the next edge).
- dropped counts edges where req = 1 and grant = 0; it saturates at 255.
