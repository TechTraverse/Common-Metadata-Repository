#!/usr/bin/env python3
"""Minimal nREPL client: evaluate Clojure code in the running dev-system REPL.

usage: nrepl.py [-p PORT] [-t TIMEOUT_S] 'code'      (or code on stdin with '-')
Prints stdout/stderr output as it arrives and the final value(s). Exit 1 on an exception.
"""
import socket, sys, uuid, argparse


def benc(o):
    if isinstance(o, int):
        return b"i%de" % o
    if isinstance(o, str):
        o = o.encode()
    if isinstance(o, bytes):
        return b"%d:%s" % (len(o), o)
    if isinstance(o, list):
        return b"l" + b"".join(benc(x) for x in o) + b"e"
    if isinstance(o, dict):
        return b"d" + b"".join(benc(k) + benc(v) for k, v in sorted(o.items())) + b"e"
    raise TypeError(o)


class Reader:
    def __init__(self, sock):
        self.f = sock.makefile("rb")

    def read(self):
        c = self.f.read(1)
        if not c:
            raise EOFError
        if c == b"i":
            n = b""
            while (ch := self.f.read(1)) != b"e":
                n += ch
            return int(n)
        if c == b"l":
            out = []
            while (x := self.read()) is not StopIteration:
                out.append(x)
            return out
        if c == b"d":
            out = {}
            while (k := self.read()) is not StopIteration:
                out[k] = self.read()
            return out
        if c == b"e":
            return StopIteration
        n = c
        while (ch := self.f.read(1)) != b":":
            n += ch
        return self.f.read(int(n)).decode("utf-8", "replace")


def evaluate(code, port=7888, timeout=None, quiet=False):
    s = socket.create_connection(("127.0.0.1", port))
    s.settimeout(timeout)
    mid = str(uuid.uuid4())
    s.sendall(benc({"op": "eval", "code": code, "id": mid}))
    r = Reader(s)
    values, failed = [], False
    while True:
        m = r.read()
        if m.get("id") != mid:
            continue
        if "out" in m and not quiet:
            sys.stdout.write(m["out"]); sys.stdout.flush()
        if "err" in m:
            sys.stderr.write(m["err"]); sys.stderr.flush()
        if "value" in m:
            values.append(m["value"])
        if "ex" in m:
            failed = True
        if "done" in m.get("status", []):
            break
    s.close()
    return values, failed


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--port", type=int, default=7888)
    ap.add_argument("-t", "--timeout", type=float, default=None)
    ap.add_argument("code")
    a = ap.parse_args()
    code = sys.stdin.read() if a.code == "-" else a.code
    vals, failed = evaluate(code, a.port, a.timeout)
    for v in vals:
        print(v)
    sys.exit(1 if failed else 0)
