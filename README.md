# failed-log-analyzer

**A morning report for hardware regressions: which failures share one cause, which ones are real, and what to rerun first.**

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB) ![Core uses the standard library only](https://img.shields.io/badge/core-stdlib%20only-2EA44F) ![Prototype](https://img.shields.io/badge/status-prototype-orange)

> [!NOTE]
> This is a small prototype I built after an interview. All logs are synthetic.

**On the sample data: 24 runs → 14 failed → 4 failure groups → 1 clear place to start.**

## Problem

After a regression, engineers face a wall of failed logs, and most of them are the same few bugs repeated.
Where do you start, and what do you rerun to find the real problem?

## Approach

```text
┌────────────┐   ┌─────────────┐   ┌──────────────┐   ┌─────────────┐
│ Read logs  │──>│ First error │──>│  Normalize   │──>│  Group by   │
│ and reruns │   │ in each run │   │ to signature │   │  signature  │
└────────────┘   └─────────────┘   └──────────────┘   └──────┬──────┘
                                                             │
┌────────────┐   ┌─────────────┐   ┌──────────────┐          │
│ report.md  │<──│    Rank     │<──│ Flaky check  │<─────────┘
│ + AI note* │   │ High/Med/Low│   │ (same seed)  │
└────────────┘   └─────────────┘   └──────────────┘             * optional, off by default

ERROR [t=1532ns] i2s_rx: FIFO overflow at 0x4000_1A2C ─┐
ERROR [t=9981ns] i2s_rx: FIFO overflow at 0x4000_3F10 ─┴─> ERROR i2s_rx: FIFO overflow at <HEX>

score = distinct tests × consistency (consistent 1.0, flaky 0.4) × severity (FATAL 2, ERROR 1)
High: score ≥ 3     Medium: 1 ≤ score < 3     Low: score < 1
```

## How to run

```bash
python analyze.py sample_logs/ [--out report.md] [--ai]
python -m unittest
```

The core needs only Python 3.10+. `--ai` also needs `pip install -r requirements.txt` and `ANTHROPIC_API_KEY`. Without them it is skipped and everything else runs as normal.

## Ask it from an AI assistant (optional)

`mcp_server.py` is an [MCP](https://modelcontextprotocol.io) server, so an engineer's AI assistant can query the same deterministic ranking as `report.md`. Any MCP client works. For Claude Code:

```bash
pip install -r requirements.txt
claude mcp add failed-logs -- python /path/to/mcp_server.py /path/to/sample_logs
```

| Tool | Question it answers |
| --- | --- |
| `triage` | Where do I start? Ranked failure groups with next steps. |
| `get_group` | Why is this ranked here? Fail rate per test and seed, example errors, log names. |
| `read_log` | What does the log say? One log from the folder. |

All three are read-only and locked to the folder given at startup.

## Design choices

- **Group by the first error.** Later errors are usually cascades. In the sample logs, one FIFO overflow sets off 5 different follow-on errors, including a later FATAL, and they all stay in one group.
- **Rerun with the same seed.** Same seed means same stimulus. Fails every time: a real bug you can reproduce. Fails sometimes: look outside the stimulus, at races, timing or the environment.
- **Code decides, AI only explains.** Engineers need repeatable results, so grouping and ranking are plain Python. The AI sees only first-error lines, and its output is a labeled suggestion that links back to the log.

## Example output

Condensed from [report.md](report.md):

> **24 runs, 14 failed, 4 failure groups.**
>
> **Start here:** `ERROR i2s_rx: FIFO overflow at <HEX>`. Reproduce `i2s_loopback` with seed 1234 and debug.

| Priority | Signature | Tests | Consistency | Suggested next step |
| --- | --- | --- | --- | --- |
| 🔴&nbsp;High | `ERROR i2s_rx: FIFO overflow at <HEX>` | 3 | consistent (9/9 runs) | Reproduce `i2s_loopback` with seed 1234 and debug |
| 🟡&nbsp;Medium | `FATAL pwr_ctrl: wakeup handshake timeout after <N> (pwr_fsm.sv:<N>)` | 1 | consistent (2/2 runs) | Reproduce `pwr_sleep_wakeup` with seed 7001 and debug |
| 🟡&nbsp;Medium | `ERROR spi_flash: CRC mismatch at <HEX>, expected <HEX> got <HEX>` | 1 | consistent (1/1 runs) | Rerun `spi_flash_read` seed 9090 to confirm, then debug |
| 🟢&nbsp;Low | `ERROR uart_rx: framing error on byte <N>, stop bit low` | 1 | flaky (2/4 runs) | Rerun `uart_tx_rx` seed 4242 10 times, check timing/race conditions |

## Limitations and next steps

- **Real log formats vary,** so the parsing rules need adapting to each simulator and testbench.
- **One run proves little.** A failure with no reruns shows as `1/1` with "rerun to confirm". The tool reads reruns but does not launch them.
- **Next:** link each failure group to the commits since its last passing run.
- **Next:** run it nightly so the report is waiting each morning.
- **Next:** cache parsed results, because the MCP server re-reads every log on each call.
