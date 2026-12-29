#!/usr/bin/env python3
# How long a schedule of turns of a built program would have to be to reach a thread's start and go on.
#   python3 count.py PROGRAM
# PROGRAM is thread.rt beside this file, built with the baseline generator (rattle-prove --baseline). It runs the
# file's words in emulate.py, which answers libSystem's calls itself, and counts the steps. A measurement, no proof.
import os, sys, tempfile
import emulate

def main():
    path = sys.argv[1]
    start = emulate.Machine(path).file.segments
    text = [s for s in start if s[0] == '__RATTLE_TEXT'][0][1]
    with tempfile.TemporaryDirectory() as folder:
        trace = os.path.join(folder, 'trace')
        emulate.run(path, trace)
        entered = spawned = False
        steps, thread, words = 0, 0, set()
        for line in open(trace):
            p = line.split()
            if p[0] == 'END':
                continue
            if p[1] == 'SPAWN':
                spawned = True
            if p[1] in ('CALL', 'SPAWN', 'SWITCH', 'EXIT', 'RETURNED'):
                continue
            if p[0] != '0':
                thread += 1
                continue
            entered = entered or int(p[1], 16) == text
            if entered and not spawned:
                steps += 1
                words.add(p[1])
    print('main: %d steps from the first word of the text to the call of pthread_create, over %d words' % (steps, len(words)))
    print('the new thread: %d steps to its end' % thread)

if __name__ == '__main__':
    main()
