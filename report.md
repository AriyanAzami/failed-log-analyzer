# Morning Regression Report

**24 runs, 14 failed, 4 failure groups.**

**Start here:** `ERROR i2s_rx: FIFO overflow at <HEX>`. Reproduce `i2s_loopback` with seed 1234 and debug.

## 🔴 High priority (score ≥ 3)

| Signature | Tests affected | Consistency | Score | Example log | Suggested next step |
| --- | --- | --- | --- | --- | --- |
| `ERROR i2s_rx: FIFO overflow at <HEX>` | 3: dma_audio_buffer, i2s_loopback, npu_kws_inference | consistent (9/9 runs) | 3.0 | [seed 1234 log](sample_logs/i2s_loopback__seed1234__run1.log) | Reproduce `i2s_loopback` with seed 1234 and debug |

## 🟡 Medium priority (1 ≤ score < 3)

| Signature | Tests affected | Consistency | Score | Example log | Suggested next step |
| --- | --- | --- | --- | --- | --- |
| `FATAL pwr_ctrl: wakeup handshake timeout after <N> (pwr_fsm.sv:<N>)` | 1: pwr_sleep_wakeup | consistent (2/2 runs) | 2.0 | [seed 7001 log](sample_logs/pwr_sleep_wakeup__seed7001__run1.log) | Reproduce `pwr_sleep_wakeup` with seed 7001 and debug |
| `ERROR spi_flash: CRC mismatch at <HEX>, expected <HEX> got <HEX>` | 1: spi_flash_read | consistent (1/1 runs) | 1.0 | [seed 9090 log](sample_logs/spi_flash_read__seed9090__run1.log) | Rerun `spi_flash_read` seed 9090 to confirm, then debug |

## 🟢 Low priority (score < 1)

| Signature | Tests affected | Consistency | Score | Example log | Suggested next step |
| --- | --- | --- | --- | --- | --- |
| `ERROR uart_rx: framing error on byte <N>, stop bit low` | 1: uart_tx_rx | flaky (2/4 runs) | 0.4 | [seed 4242 log](sample_logs/uart_tx_rx__seed4242__run1.log) | Rerun `uart_tx_rx` seed 4242 10 times, check timing/race conditions |
