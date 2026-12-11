# TapeRelay example: the 8-bit subtractor inside TapeCode-Test1 #683

A runnable open-source example for TapeRelay, built from a real on-chain
circuit: TapeCode-Test1 #683 (X Layer), owned by @towfikulislam13.

## What #683 actually is

- View it live: https://nft.taperelay.com/tct1/view/#683
- Netlist: **100 NAND, 0 LATCH, 17 inputs, 9 outputs**
- Fingerprint: `0xd65170e741545467fda3c15288f6000521f0ba9b4c15cf1136b2f9df3ba47bb6`
- Proven function (read live and simulated in full, 2026-12-07):
  **8-bit subtractor with borrow-in** — `Out = A - B - borrow`,
  `A = I0–I7`, `B = I8–I15`, `borrow-in = I16`, 9-bit two's-complement output.
  Check vector: `17 - 25 = 504` (= -8 mod 512).
- Rarity note: 2,443 of 7,000 valid TapeCode-Test1 NFTs share this same
  netlist; #683 is the 264th of those — a common netlist, not a rare one.
  The value here is the function, not the rarity.

## What this repo contains

- `subtractor8.ns` — the subtractor written in NANDscript (TapeOut DevKit
  language). Construction: `A - B - bin = A + ~B + (1 - bin)`, a
  ripple-carry adder; the 9th output bit is 1 exactly when the result is
  negative. Compiles with the DevKit to **130 NAND gates, 0 latches,
  depth 37** — same function as the on-chain 100-gate netlist, a different
  gate layout (the on-chain netlist is tighter; this one is written for
  readability, one full-adder stage per bit).
- `build/subtractor8.json` — the compiled netlist (`tapeout-netlist/1`).
- `tests/subtractor8.json` — 15 test vectors, including `17-25=504`.

## Run it

Requires the TapeOut DevKit (`https://github.com/towfikul/tapeout-devkit`):

```console
$ python3 devkit.py compile subtractor8.ns -o build/subtractor8.json
subtractor8: 130 NAND gates, 0 latches, depth 37 -> build/subtractor8.json

$ python3 devkit.py test build/subtractor8.json tests/subtractor8.json
135/135 checks passed across 15 cases

$ python3 devkit.py sim build/subtractor8.json a0=1 a4=1 b0=1 b3=1 b4=1 bin=0
s0=0 s1=0 s2=0 s3=1 s4=1 s5=1 s6=1 s7=1 bout=1   # 17 - 25 = 504
```

No wallet, no gas, no sign-in — pure simulation.

## Why this is a TapeRelay example

TapeRelay is the X Layer file/messaging layer where TapeCode-Test1 lives.
This example shows the full loop a new developer needs: take a real
on-chain TapeCode netlist, state its proven function, rebuild it in code
(NANDscript), and verify it with tests — instead of trusting a screenshot.

## Submission

Built for the TapeOut Community Foundation's TapeRelay example incentive
(100 BEM, deadline 14 Dec 2026, per the Foundation's 23 Nov post quoted
by @TapeOutCF on 7 Dec 2026). Submission route was not stated in the
quoted post — submit by replying/quoting the @TapeOutCF post with the
repo link, and confirm the route before the deadline.
