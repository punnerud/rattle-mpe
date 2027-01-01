#!/usr/bin/env python3
"""maps.py PROGRAM: once it prints `done`, shows what vmmap says is mapped."""
import subprocess as sp
import sys

process = sp.Popen([sys.argv[1]], stdin=sp.PIPE, stdout=sp.PIPE, text=True)
try:
    if process.stdout.readline().strip() != 'done':
        raise SystemExit('the program did not finish')
    print(sp.run(['vmmap', '-summary', str(process.pid)], capture_output=True, text=True, timeout=120).stdout)
    process.stdin.write('\n')
    process.stdin.close()
    if process.wait(timeout=60) != 42:
        raise SystemExit(f'exit {process.returncode}')
finally:
    process.kill()
