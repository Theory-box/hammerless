"""Inset partitions preserve volume, convexity, materials, and editable borders."""
import sys, os, traceback, math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bpy
from mathutils import Vector
import hammerless
hammerless.register()
from hammerless.blender import blockedit as edit, blockcut
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for
from hammerless.blender.brushtools import CUTTER_TAG
from hammerless.core import csg

def run():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    for normal in ((0,0,1),(0,-1,0),(1,2,3)):
        n,u,v=frame_for(Vector(normal).normalized())
        obj=add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,0,0,128,64,16,32))
        bpy.context.view_layer.update()
        parts,recs=blockcut.read(obj,32)
        loc=u*64+v*32+n*16
        found=edit.find_piece(parts,n,16,loc)
        assert found is not None
        result=edit.plan_inset(parts,found,n,8,CUTTER_TAG+1)
        assert result is not None,normal
        out,changed=result
        assert len(changed)==5,len(changed)
        assert math.isclose(sum(abs(p.volume()) for p in out),128*64*16,rel_tol=1e-4,abs_tol=1)
        for i,p in enumerate(changed):
            assert all(Vector(nn).dot(Vector(q))-d<.06 for nn,d,_ in p.sides for f in p.faces for q in f)
            for other in changed[i+1:]:
                overlap=csg.intersect(p.sides,other.sides)
                assert overlap is None or abs(overlap.volume())<.01
        assert abs(abs(changed[-1].volume())-112*48*16)<1
        for width in (0,-1,32,64,float('nan'),float('inf')):
            assert edit.plan_inset(parts,found,n,width,CUTTER_TAG+1) is None,width
        # Each border top remains an extrudable convex face.
        split_parts=[(p.sides,True,p) for p in out]
        for border in changed[:-1]:
            side,face=next((s,f) for s,f in zip(border.sides,border.faces) if edit._match(s,n,16))
            assert edit.plan_extrude(split_parts,face,n,16,64,CUTTER_TAG+1) is not None
        recs[CUTTER_TAG+1]=recs[found[1][2]]
        edit.write(obj,out,recs,32)
        reread,_=blockcut.read(obj,32)
        assert len(reread)==5 and all(convex for _,convex,_ in reread)
        print('INSET geometry PASS',normal,flush=True)
    # A convex polygon floor has a genuine inset center, not a rectangular proxy.
    n,u,v=frame_for(Vector((0,0,1)))
    obj=add_shape(bpy.context,Drawn('POLYGON',n,u,v,0,0,0,128,96,16,32,
        poly=[(0,0),(128,0),(128,64),(64,96),(0,64)]))
    parts,recs=blockcut.read(obj,32)
    assert len(parts)==1
    found=edit.find_piece(parts,n,16,Vector((64,40,16)))
    result=edit.plan_inset(parts,found,n,8,CUTTER_TAG+1)
    assert result is not None and len(result[1])==6
    assert math.isclose(sum(abs(p.volume()) for p in result[0]),abs(parts[0][2].volume()),rel_tol=1e-4)
    assert edit.plan_inset(parts,found,n,100,CUTTER_TAG+1) is None
    print('INSET polygon PASS',flush=True)
    print('INSET PASS',flush=True)
try:run()
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)




