#!/usr/bin/env python3
"""TapeOut DevKit — NANDscript compiler + circuit testbench.

NANDscript compiles a small text language down to a netlist of nothing but
NAND gates and LATCH cells — the two primitives TapeOut circuits are built
from (ERC-1155 NAND / LATCH tokens wired into an on-chain circuit).

    input a b
    output y
    y = !(a & b)

Usage:
    python3 devkit.py compile examples/full_adder.ns -o build/full_adder.json
    python3 devkit.py test    build/full_adder.json tests/full_adder.json
    python3 devkit.py sim     build/full_adder.json a=1 b=1 cin=0

No dependencies. Python 3.9+.
"""
import argparse
import json
import re
import sys

# --------------------------------------------------------------------------
# Lexer
# --------------------------------------------------------------------------

TOKEN_RE = re.compile(r"\s*(?:([A-Za-z_][A-Za-z0-9_]*)|([()&,|^!=]))")


def tokenize(src):
    src = "\n".join(line.split("#", 1)[0] for line in src.splitlines())
    tokens, pos = [], 0
    while pos < len(src):
        if src[pos].isspace():
            pos += 1
            continue
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise SyntaxError(f"unexpected character {src[pos]!r} at offset {pos}")
        pos = m.end()
        tokens.append(m.group(1) or m.group(2))
    tokens.append("<eof>")
    return tokens


# --------------------------------------------------------------------------
# Parser  (AST nodes are tuples: ('var',n) ('not',e) ('and'|'or'|'xor'|'nand',a,b)
#          ('latch', d, en))
# --------------------------------------------------------------------------

class Parser:
    def __init__(self, tokens):
        self.toks, self.i = tokens, 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, t):
        got = self.next()
        if got != t:
            raise SyntaxError(f"expected {t!r}, got {got!r}")

    def parse_program(self):
        inputs, outputs, assigns = [], [], []
        while self.peek() != "<eof>":
            kw = self.next()
            if kw in ("input", "output"):
                names = []
                while self.peek() not in ("input", "output", "<eof>") and not self._at_assign_start():
                    names.append(self.next())
                (inputs if kw == "input" else outputs).extend(names)
            else:  # assignment: NAME = expr
                name = kw
                self.expect("=")
                assigns.append((name, self.parse_expr()))
        return inputs, outputs, assigns

    def _at_assign_start(self):
        # lookahead: IDENT '=' starts a new statement
        return self.toks[self.i + 1] == "=" if self.i + 1 < len(self.toks) else False

    def parse_expr(self):
        return self.parse_or()

    def parse_or(self):
        node = self.parse_xor()
        while self.peek() == "|":
            self.next()
            node = ("or", node, self.parse_xor())
        return node

    def parse_xor(self):
        node = self.parse_and()
        while self.peek() == "^":
            self.next()
            node = ("xor", node, self.parse_and())
        return node

    def parse_and(self):
        node = self.parse_unary()
        while self.peek() == "&":
            self.next()
            node = ("and", node, self.parse_unary())
        return node

    def parse_unary(self):
        if self.peek() == "!":
            self.next()
            return ("not", self.parse_unary())
        return self.parse_primary()

    def parse_primary(self):
        t = self.next()
        if t == "(":
            node = self.parse_expr()
            self.expect(")")
            return node
        if t in ("nand", "latch"):
            self.expect("(")
            a = self.parse_expr()
            self.expect(",")
            b = self.parse_expr()
            self.expect(")")
            return (t, a, b)
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", t or ""):
            return ("var", t)
        raise SyntaxError(f"unexpected token {t!r}")


# --------------------------------------------------------------------------
# Compiler: AST -> NAND/LATCH netlist
# --------------------------------------------------------------------------

class Compiler:
    def __init__(self, name):
        self.name = name
        self.gates = []          # {"id","type":"NAND","inputs":[a,b],"output":net}
        self.latches = []        # {"id","d","en","q"}
        self.env = {}            # source name -> net name
        self.depth = {}          # net -> logic depth
        self.counter = 0

    def fresh(self):
        self.counter += 1
        return f"n{self.counter}"

    def nand(self, a, b):
        out = self.fresh()
        self.gates.append({"id": f"g{len(self.gates) + 1}", "type": "NAND",
                           "inputs": [a, b], "output": out})
        self.depth[out] = 1 + max(self.depth.get(a, 0), self.depth.get(b, 0))
        return out

    def compile_expr(self, node):
        kind = node[0]
        if kind == "var":
            if node[1] not in self.env:
                raise NameError(f"undefined name {node[1]!r}")
            return self.env[node[1]]
        if kind == "not":
            x = self.compile_expr(node[1])
            return self.nand(x, x)
        if kind == "nand":
            return self.nand(self.compile_expr(node[1]), self.compile_expr(node[2]))
        if kind == "and":
            a, b = self.compile_expr(node[1]), self.compile_expr(node[2])
            return self._not(self.nand(a, b))
        if kind == "or":
            a, b = self.compile_expr(node[1]), self.compile_expr(node[2])
            return self.nand(self._not(a), self._not(b))
        if kind == "xor":
            a, b = self.compile_expr(node[1]), self.compile_expr(node[2])
            d = self.nand(a, b)
            return self.nand(self.nand(a, d), self.nand(b, d))
        if kind == "latch":
            raise SyntaxError("latch(...) is only allowed as a full assignment:  q = latch(d, en)")
        raise ValueError(f"bad node {node!r}")

    def _not(self, x):
        return self.nand(x, x)

    def compile(self, inputs, outputs, assigns):
        for n in inputs:
            self.env[n] = n
            self.depth[n] = 0
        # pre-register latch outputs so expressions may reference them (feedback)
        for name, ast in assigns:
            if ast[0] == "latch":
                self.env[name] = name
                self.depth[name] = 0
        for name, ast in assigns:
            if ast[0] == "latch":
                d = self.compile_expr(ast[1])
                en = self.compile_expr(ast[2])
                self.latches.append({"id": f"l{len(self.latches) + 1}",
                                     "d": d, "en": en, "q": name})
            else:
                self.env[name] = self.compile_expr(ast)
        missing = [o for o in outputs if o not in self.env]
        if missing:
            raise NameError(f"outputs never assigned: {missing}")
        latch_d = {l["q"]: l["d"] for l in self.latches}

        def out_depth(o):
            net = self.env[o]
            if o in latch_d:
                return self.depth.get(latch_d[o], 0) + 1
            return self.depth.get(net, 0)

        return {
            "name": self.name,
            "format": "tapeout-netlist/1",
            "inputs": inputs,
            "outputs": outputs,
            "output_map": {o: self.env[o] for o in outputs},
            "gates": self.gates,
            "latches": self.latches,
            "stats": {
                "nand_gates": len(self.gates),
                "latches": len(self.latches),
                "depth": max((out_depth(o) for o in outputs), default=0),
            },
        }


def compile_source(src, name):
    inputs, outputs, assigns = Parser(tokenize(src)).parse_program()
    return Compiler(name).compile(inputs, outputs, assigns)


# --------------------------------------------------------------------------
# Simulator (combinational settle + transparent latches, step based)
# --------------------------------------------------------------------------

def simulate(netlist, steps):
    """steps: list of input dicts. Returns list of full value dicts, one per step."""
    state = {l["q"]: 0 for l in netlist.get("latches", [])}
    results = []
    for inputs in steps:
        values = dict(state)
        values.update({k: int(v) & 1 for k, v in inputs.items()})
        for _ in range(500):
            changed = False
            for g in netlist["gates"]:
                a, b = (values.get(g["inputs"][0]), values.get(g["inputs"][1]))
                if a is None or b is None:
                    continue
                v = 0 if (a and b) else 1
                if values.get(g["output"]) != v:
                    values[g["output"]] = v
                    changed = True
            for l in netlist.get("latches", []):
                d, en = values.get(l["d"]), values.get(l["en"])
                if d is None or en is None:
                    continue
                v = d if en else state[l["q"]]
                if values.get(l["q"]) != v:
                    values[l["q"]] = v
                    changed = True
            if not changed:
                break
        else:
            raise RuntimeError("circuit did not settle (combinational loop?)")
        state = {l["q"]: values[l["q"]] for l in netlist.get("latches", [])}
        results.append(values)
    return results


# --------------------------------------------------------------------------
# Testbench
# --------------------------------------------------------------------------

def run_tests(netlist, suite):
    omap = netlist.get("output_map", {})
    total = passed = 0
    failures = []
    for case in suite["cases"]:
        steps = case.get("steps") or [{"inputs": case["inputs"], "expect": case.get("expect", {})}]
        got_steps = simulate(netlist, [s["inputs"] for s in steps])
        ok = True
        for step, got in zip(steps, got_steps):
            for net, want in step.get("expect", {}).items():
                total += 1
                value = got.get(omap.get(net, net))
                if value == want:
                    passed += 1
                else:
                    ok = False
                    failures.append(
                        f"  case {case['name']!r}: {net} = {value}, expected {want} "
                        f"(inputs {step['inputs']})")
        print(f"{'PASS' if ok else 'FAIL'}  {case['name']}")
    for f in failures:
        print(f)
    print(f"\n{passed}/{total} checks passed across {len(suite['cases'])} cases")
    return passed == total


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="devkit", description="TapeOut DevKit — NANDscript compiler + testbench")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("compile", help="compile .ns source to a netlist JSON")
    c.add_argument("source")
    c.add_argument("-o", "--out", required=True)

    t = sub.add_parser("test", help="run a test suite against a netlist")
    t.add_argument("netlist")
    t.add_argument("suite")

    s = sub.add_parser("sim", help="simulate one input vector, e.g. sim c.json a=1 b=0")
    s.add_argument("netlist")
    s.add_argument("pairs", nargs="*")

    args = ap.parse_args(argv)

    if args.cmd == "compile":
        with open(args.source) as f:
            src = f.read()
        name = args.source.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        netlist = compile_source(src, name)
        with open(args.out, "w") as f:
            json.dump(netlist, f, indent=2)
        st = netlist["stats"]
        print(f"{name}: {st['nand_gates']} NAND gates, {st['latches']} latches, "
              f"depth {st['depth']}  ->  {args.out}")
        return 0

    if args.cmd == "test":
        netlist = json.load(open(args.netlist))
        suite = json.load(open(args.suite))
        return 0 if run_tests(netlist, suite) else 1

    if args.cmd == "sim":
        netlist = json.load(open(args.netlist))
        inputs = {}
        for p in args.pairs:
            k, v = p.split("=")
            inputs[k] = int(v)
        [values] = simulate(netlist, [inputs])
        omap = netlist.get("output_map", {})
        print("  ".join(f"{o}={values.get(omap.get(o, o))}" for o in netlist["outputs"]))
        return 0


if __name__ == "__main__":
    sys.exit(main())
