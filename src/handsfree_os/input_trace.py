"""Opt-in event diagnostics; logs individual key selections, never composed text."""
import itertools
import os
import sys

_counter = itertools.count(1)

def new_trace():
    return next(_counter)

def trace(trace_id, source, stage, **fields):
    if os.environ.get('HANDS_FREE_KEYBOARD_DIAGNOSTICS') == '1':
        details = ' '.join(f'{key}={value}' for key, value in fields.items())
        print(f'[input trace] id={trace_id} source={source} stage={stage} {details}', file=sys.stderr, flush=True)
