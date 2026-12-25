# tests

Host-side tests that run without the board.

| File | Checks |
| --- | --- |
| `test_vita49.py` | builds the VITA 49 emitter (`host/stream/iq-vita49.c`), sends a known IQ pattern as VRT over loopback, and verifies what a receiver decodes: the IF-Context fields (centre frequency, sample rate, data format) and a value-exact sample round-trip, for both Ci8 and Ci16, with a contiguous packet sequence. |
| `test_producer_blob.py` | `producer.bin` is what `window_dma.S` assembles to (needs the nds32 binutils in `tools/`; skipped without them), and `apply-producer.py` loads from the release bundle layout. |

## Run

```sh
python3 tests/test_vita49.py        # prints PASS, exits 0 on success
```

Needs a C compiler (for the emitter) and Python 3. More coverage — the bridge's
shared-memory round-trip and the 14-bit packing math — is open work.
