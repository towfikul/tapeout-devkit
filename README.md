# TapeOut DevKit

**Write circuits in code. Test them like software.**

TapeOut lets anyone design circuits from two primitives — the NAND gate and
the LATCH — wire them on-chain, and mint the result as a circuit whose full
netlist is public, executable and verifiable. A working 4-bit computer
(Behemoth, ~2,300 gates) already ticks on the protocol.

But every one of the 93,000+ circuits taped out so far was drawn by hand in a
browser and checked by eye. There is no compiler. There are no tests. This
repo is the start of both.

## What's inside

### 1. NANDscript — a compiler from text to NAND/LATCH netlists

```text
# examples/full_adder.ns
input a b cin
output sum cout

t = a ^ b
sum = t ^ cin
cout = (a & b) | (t & cin)
```

```console
$ python3 devkit.py compile examples/full_adder.ns -o build/full_adder.json
full_adder: 15 NAND gates, 0 latches, depth 7 -> build/full_adder.json
```

Everything lowers to NAND gates only (plus LATCH cells for memory) — exactly
the primitives a TapeOut circuit is built from. The output is a documented
JSON netlist (`tapeout-netlist/1`): inputs, outputs, gate list, latch list,
and stats (gate count, logic depth).

Operators: `!` NOT, `&` AND, `|` OR, `^` XOR, and the primitive
`nand(x, y)`. Memory is one assignment away:

```text
# examples/sr_latch.ns — an SR latch from a single LATCH cell
input s r en
output q

d = s | (q & !r)
q = latch(d, en)
```

### 2. tapeout-test — a testbench for circuits

Circuits deserve unit tests. A suite is plain JSON — input vectors and the
outputs they must produce (multi-step sequences for sequential circuits):

```console
$ python3 devkit.py test build/full_adder.json tests/full_adder.json
PASS  0+0+0
...
16/16 checks passed across 8 cases
```

Exit code is CI-friendly: `0` when every check passes, `1` otherwise. The
included GitHub Actions workflow compiles and tests every example on each
push. Try a single vector by hand:

```console
$ python3 devkit.py sim build/full_adder.json a=1 b=1 cin=1
sum=1  cout=1
```

## Examples

| Circuit        | NAND gates | Latches | Depth | What it proves                     |
|----------------|-----------:|--------:|------:|------------------------------------|
| `half_adder`   |          6 |       0 |     3 | XOR/AND lowering                   |
| `full_adder`   |         15 |       0 |     7 | expression reuse                   |
| `adder4`       |         51 |       0 |    15 | a real 4-bit ripple-carry adder    |
| `sr_latch`     |          6 |       1 |     6 | memory from one LATCH cell         |

69 checks, all passing. No dependencies — Python 3.9+ only.

## Why this matters for TapeOut × X Layer

- **Circuits become software.** Source in git, reviews in pull requests,
  regressions caught by CI — the workflow every other kind of engineering
  already has, applied to on-chain machines.
- **Verification starts before tape-out.** A circuit that passes its
  testbench locally is a circuit whose on-chain behaviour is predictable —
  the same "the machine cannot lie" property, moved one step earlier.
- **A bridge to DeWEB.** Netlists are JSON; a DeWEB page can load, simulate
  and display a circuit designed and tested here. The roadmap below takes
  the DevKit there.

## Roadmap

- [ ] Import: read a live TapeOut circuit's on-chain netlist into the
      testbench, so existing circuits can be regression-tested
- [ ] `devkit serve`: step-through visual debugger (gate-by-gate replay)
- [ ] DeWEB viewer: load a netlist JSON, simulate in the browser
- [ ] X Layer: publish test reports / tape-out proofs against BEM on X Layer
- [ ] Optimiser: shared-subexpression elimination, gate-count minimisation

## Netlist format (`tapeout-netlist/1`)

```json
{
  "name": "full_adder",
  "format": "tapeout-netlist/1",
  "inputs": ["a", "b", "cin"],
  "outputs": ["sum", "cout"],
  "output_map": {"sum": "n14", "cout": "n15"},
  "gates": [{"id": "g1", "type": "NAND", "inputs": ["a", "b"], "output": "n1"}],
  "latches": [{"id": "l1", "d": "n5", "en": "en", "q": "q"}],
  "stats": {"nand_gates": 15, "latches": 0, "depth": 7}
}
```

## License

MIT — see `LICENSE`.

Built for the X Layer × TapeOut Accelerate hackathon.
