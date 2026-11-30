# Wyrel leaderboard


## debug

| model | mean | by difficulty | alu | bcd_counter | combo_lock | counter | crc8 | debounce | dm_cache | dma_engine | edge_detect | fifo | frame_sync | gray_counter | i2c_master | intr_ctrl | lfsr8 | packet_parser | pipe_cpu | priority_enc | pulse_gen | pwm | cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private/mock_costly | **1.00** | E 100% / M 100% / H 100% | 1.00 | 1.00 | 1.00 | 1.00 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | $1.60 |
| private/mock_flaky | **1.00** | E 100% / M 100% / H 100% | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | $0.02 |
| private/mock_perfect | **1.00** | E 100% / M 100% / H 100% | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | $0.06 |
| private/mock_lazy | **0.10** | E 10% / M 10% / H 10% | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | $0.02 |

## verif

| model | mean | by difficulty | combo_lock | dma_engine | i2c_master | intr_ctrl | packet_parser | spi_core | timer | token_bucket | uart16550 | watchdog | cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private/hard_speconly_budgetauto_mock_perfect | **1.00** | H 100% | 13/13 | 32/32 | 35/35 | 1/1 | 17/17 | 1/1 | 4/4 | 2/2 | 66/66 | 6/6 | $0.03 |
| private/hard_speconly_budgetauto_mock_lazy | **0.00** | H 0% | 0/13 | 0/32 | 0/35 | 0/1 | 0/17 | 0/1 | 0/4 | 0/2 | 0/66 | 0/6 | $0.01 |
