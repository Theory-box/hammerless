"""Selection workspace, nested draw cancellation and actual context popup smoke test."""
import sys, os, traceback
from pathlib import Path
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws, drawbrush
win = bpy.context.window_manager.windows[0]
area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
x, y = region.x + region.width//2, region.y + region.height//2

def key(k):
    win.event_simulate(k, 'PRESS', x=x, y=y)
    win.event_simulate(k, 'RELEASE', x=x, y=y)

def start():
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def check_select():
    assert ws.active is not None and drawbrush._draw['op'] is None

def check_draw():
    assert ws.active is not None and drawbrush._draw['op'] is not None
    assert drawbrush._draw['op'].workspace_draw

def check_menu():
    assert ws.menu_draws > 0, 'Actual popup draw callback was not called'

def action():
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.shape_action(action='DRAW')

def finish():
    assert ws.active is None
    assert drawbrush._draw['op'] is None
    print('WORKSPACE PASS: selection, D, Esc, real popup, menu action, cleanup', flush=True)
    os._exit(0)

steps = [start, check_select, lambda:key('D'), check_draw, lambda:key('ESC'), check_select,
         lambda:key('RIGHTMOUSE'), check_menu, lambda:key('ESC'), check_select, action,
         check_draw, lambda:key('ESC'), check_select, lambda:key('ESC'), finish]
i=0
def tick():
    global i
    try:
        steps[i]();i+=1
    except Exception:
        traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .35
bpy.app.timers.register(tick, first_interval=2)
