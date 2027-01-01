#!/usr/bin/env python3
"""build.py COMPILER LIBRARY SOURCE OUTPUT LEVEL...: builds a program as check_native.py does, with this library."""
import subprocess as sp
import sys

compiler, lib, source, output, *level = sys.argv[1:]
crates = {'core': '', 'os': ',core', 'global': ',core', 'access': ',core,os',
          'alloc': ',core,global', 'heap': ',core,os,access,alloc',
          'std': ',core,os,access,heap,global,alloc'}
sp.run([compiler, 'build', '--unproved', '--target', 'arm64-macos', *level,
        '--crate-name', 'app', '--output', output, '--library-crates', ','.join(crates),
        *(f'{name}={lib}/{name}/src/lib.rt{uses}' for name, uses in crates.items()),
        f'app={source},core,os,std'], check=True, timeout=120)
