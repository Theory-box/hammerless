"""Headless child-input scope and grouped-preview cancellation regressions."""
import sys,os,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import drawbrush,blockedit
try:
    calls=[];area=object()
    op=SimpleNamespace(workspace_draw=True,workspace_edit='',workspace_drag=False,stage='HEIGHT',area=area,
        tap=('pending',),menu_action=None,_over_view=lambda *args:True,_end=lambda *args:calls.append('end'))
    ctx=SimpleNamespace(mode='OBJECT',area=object(),region=SimpleNamespace(type='WINDOW'))
    for kind in ('LEFTMOUSE','WHEELUPMOUSE','X','RET'):
        event=SimpleNamespace(type=kind,value='PRESS',ctrl=False,alt=False,shift=False,oskey=False)
        assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'PASS_THROUGH'}
        assert op.tap is None and not calls
    ctx.area=area;ctx.region.type='UI'
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'PASS_THROUGH'}
    # Pending menu action is held until its own viewport can consume it.
    op.menu_action='RESET'
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'PASS_THROUGH'} and op.menu_action=='RESET'
    ctx.region.type='WINDOW';op._over_view=lambda *args:False
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'PASS_THROUGH'} and op.menu_action=='RESET'
    op._over_view=lambda *args:True;op.tool='DRAW';op._shapes=lambda:('BLOCK',)
    op.workspace_scope='';op._start_over=lambda:calls.append('reset');op._status=lambda *args:None
    event.type='TIMER'
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'RUNNING_MODAL'} and calls==['reset']
    # Quad-view hover chooses the region under the mouse before hit-testing it.
    op.stage='HOVER';op.menu_action='SHAPE:BLOCK';op._shape_to=lambda *args:None;op._over_view=lambda *args:False
    op._pick_view=lambda *args:setattr(op,'_over_view',lambda *args:True)
    event.type='MOUSEMOVE'
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'RUNNING_MODAL'} and calls==['reset','reset']
    # Direct drag release outside cancels rather than latching or committing.
    op.stage='EDIT';op.workspace_drag=True;ctx.area=object();event.type='LEFTMOUSE';event.value='RELEASE'
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'CANCELLED'} and calls[-1]=='end'
    # Undo of grouped workspace preview exits and forgets captured source/RNA data.
    op.workspace_edit='EXTRUDE';op.workspace_group=[object()];op.group_plans=[object()]
    assert drawbrush.HL_OT_draw_brush._undo(op,ctx,False)=={'CANCELLED'}
    assert op.workspace_group==[] and op.group_plans is None
    # Changing the owning editor ends the child even though its Area survives.
    op.area=SimpleNamespace(type='TEXT_EDITOR');ctx.area=op.area
    assert drawbrush.HL_OT_draw_brush._modal(op,ctx,event)=={'CANCELLED'}
    # A failed grouped commit returns control to selection, never a lone retry.
    old_write=blockedit.write
    try:
        for failure in (ValueError,ReferenceError):
            def fail(*args):raise failure('injected write failure')
            blockedit.write=fail
            editing=SimpleNamespace(ed={'recs':{}},tool='MOVE',upm=1,workspace_edit='MOVE',
                workspace_complete=False,group_plans=[(object(),[],{},[])],
                report=lambda *args:None,_start_over=lambda:calls.append('reset'))
            blockedit.EditTools._edit_apply(editing,ctx)
            assert editing.workspace_complete
    finally:blockedit.write=old_write
    print('INPUT SCOPE PASS: foreign editor, sidebar, pending menu, drag release, grouped undo',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
