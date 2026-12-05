"""按状态变化记录停留诊断；不会逐帧记录光标。"""
import math
import os
import sys

class DwellDiagnostics:
    def __init__(self):
        self.enabled = os.environ.get('HANDS_FREE_DWELL_DIAGNOSTICS') == '1'
        self.previous = None

    def observe(self, dwell, position, drag, output, adapter=None):
        if not self.enabled:
            return
        dragging = bool(drag and drag.dragging)
        releasing = bool(drag and drag.wait_release)
        signature = (dwell.state.value, dwell.enabled, dwell.reason, dragging, releasing,
                     output.locked, output.last_error, getattr(adapter, 'last_send_result', None))
        if signature == self.previous:
            return
        old = self.previous[0] if self.previous else 'START'
        anchor = dwell.click_anchor
        distance = math.dist(position, anchor) if anchor is not None else None
        print(f'[dwell] {old}->{dwell.state.value} pos={position} click_anchor={anchor} '
              f'distance={distance} rearm_distance={dwell.config.rearm_distance} '
              f'rearmed={anchor is None or distance >= dwell.config.rearm_distance} '
              f'remaining={dwell.remaining:.2f} dragging={dragging} wait_release={releasing} '
              f'enabled={dwell.enabled} mouse_locked={output.locked} '
              f'sendinput={getattr(adapter, "last_send_result", None)} '
              f'reason={dwell.reason!r} output_error={output.last_error!r}', file=sys.stderr, flush=True)
        self.previous = signature
