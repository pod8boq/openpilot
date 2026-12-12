"""V4.1 experimental visual advisory; no IPC writes or persistent state."""
import math

# Enabled in the isolated V4.1 engineering release candidate; hardware UI validation pending.
V41_VISUAL_ENABLED = True
DISPLAY_SECONDS = 2.0

class VisualState:
  def __init__(self):
    self.clear()

  def clear(self):
    self.side = None
    self.until = 0.0

  def update(self, now, event=None, permitted=True):
    if not permitted or not math.isfinite(now):
      self.clear()
      return None
    if event in ("left", "right"):
      self.side = event
      self.until = now + DISPLAY_SECONDS
    if now >= self.until:
      self.clear()
    return self.side

def label_for(side):
  return {"left": "CUT-IN LEFT  >", "right": "<  CUT-IN RIGHT"}.get(side)

class VisualAdvisory:
  def __init__(self):
    from openpilot.selfdrive.ui.cutin_advisory import Gate, candidate
    self.gate = Gate()
    self.candidate = candidate
    self.state = VisualState()

  def render(self, rect, ui, native_alert):
    """Draft independent UI consumer of V4.0 detector; not audio-event synchronized."""
    import time
    import pyray as rl
    try:
      now = time.monotonic()
      sm = ui.sm
      fresh = all(sm.seen[k] and sm.valid[k] and
                  0 <= now - sm.recv_time[k] <= age
                  for k, age in (("selfdriveState", .3), ("modelV2", .3),
                                 ("carState", .2), ("deviceState", 1.5)))
      ss, cs, m = sm["selfdriveState"], sm["carState"], sm["modelV2"]
      permitted = (ui.started and not native_alert and fresh and cs.canValid
                   and not cs.canTimeout and math.isfinite(cs.vEgo) and cs.vEgo >= 5
                   and ss.alertSound.raw == 0 and ss.alertStatus.raw == 0
                   and ss.alertSize.raw == 0 and m.frameAge <= 2
                   and math.isfinite(m.frameDropPerc) and m.frameDropPerc <= 10)
      if not permitted:
        self.gate.reset()
        self.state.clear()
        return
      event = None
      if sm.updated["modelV2"]:
        event = self.gate.update(now, int(m.frameId), self.candidate(m), True)
      side = self.state.update(now, event, permitted)
      label = label_for(side)
      if not label or rect.width < 300 or rect.height < 200:
        return
      font_size = max(14, min(48, int(rect.height * .05)))
      text_width = rl.measure_text(label, font_size)
      width = text_width + 2 * font_size
      height = int(font_size * 1.8)
      if width > rect.width * .6:
        return
      margin = font_size
      x = rect.x + margin if side == "left" else rect.x + rect.width - margin - width
      y = rect.y + rect.height * .57
      rl.draw_rectangle_rounded(rl.Rectangle(x,y,width,height), .22, 8,
                                rl.Color(239, 179, 67, 255))
      rl.draw_text(label, int(x+font_size), int(y+(height-font_size)/2),
                   font_size, rl.Color(25,25,25,255))
    except Exception:
      self.gate.reset()
      self.state.clear()

def make_visual():
  if not V41_VISUAL_ENABLED:
    return None
  try:
    return VisualAdvisory()
  except Exception:
    return None
