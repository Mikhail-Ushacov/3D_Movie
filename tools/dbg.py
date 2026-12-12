import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
import runpy
os.environ["WF_SCENES"]="1"
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = bpy.data.scenes["01_China_Street"]
print("WORLD", sc.world, [ (n.bl_idname) for n in sc.world.node_tree.nodes])
ng = sc.compositing_node_group
print("COMP", ng)
for n in ng.nodes:
    print(" node", n.bl_idname, n.name)
    for i in n.inputs: print("   in", i.name, getattr(i,"default_value",None) if i.type!='GEOMETRY' else '')
    for k in ("glare_type","quality"): print("   ", k, getattr(n,k,None))
print(sc.eevee.bl_rna.properties.keys())
print("LINKS", [(l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name) for l in ng.links])
print("GLARE type", [i.default_value for i in ng.nodes['Glare'].inputs if i.name=='Type'])
print("iface", [(i.name,i.in_out,i.socket_type) for i in ng.interface.items_tree])
print("use_compositing", getattr(sc.render,'use_compositing',None))
