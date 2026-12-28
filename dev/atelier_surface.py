"""Artist-directed surface response for a colour-driven Blender 4.5 Cycles shader.

Call install(material, incoming_socket, profile, gain=1.) and route the returned
colour into the original emission node. No mesh, light, world or texture is
created implicitly. This is a stylized response, not a measured BRDF.
"""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Response:
    # Blend widths and strength in scene-linear colour. Contact distance in m.
    contact: float
    radius: float
    rim: float
    sheen: float
    width: float
    weave: float
    shade: float
    cool: float

PROFILES = {
    'skin':   Response(.48,.020,.055,.019,.50,.005,.116,.051),
    'face':   Response(.38,.019,.031,.013,.43,.003,.048,.033),
    'knit':   Response(.43,.014,.12,.061,.44,.10,.11,.055),
    'velour': Response(.57,.017,.45,.049,.66,.183,.203,.016),
    'silk':   Response(.51,.014,.14,.124,.29,.068,.14,.038),
    'poplin': Response(.46,.016,.094,.045,.40,.048,.14,.062),
    'nylon':  Response(.36,.020,.118,.047,.38,.032,.095,.046),
    'leather':Response(.50,.012,.032,.046,.29,.124,.205,.018),
    'gold':   Response(.44,.009,.092,.49,.09,.015,.21,.09),
    'lacquer':Response(.39,.011,.116,.23,.13,.016,.15,.04),
    'locks':  Response(.31,.012,.09,.046,.50,.0,.042,.018),
    'matte':  Response(.38,.010,.024,.011,.41,.03,.093,.013),
}

class Graph:
    def __init__(self,tree):
        self.tree=tree
        self.ord={}
        self.rows={}
    def node(self,kind,label,*vs,op=None,out=0):
        n=self.tree.nodes.new('ShaderNode'+kind)
        n.label=label
        n.name=label
        if op:
            if kind=='MixRGB':n.blend_type=op
            else:n.operation=op
        column=1
        for i,q in enumerate(vs):
            if q is None:continue
            if hasattr(q,'node'):
                self.tree.links.new(q,n.inputs[i])
                column=max(column,self.ord.get(q.node.name,0)+1)
            else:n.inputs[i].default_value=q
        self.ord[n.name]=column
        row=self.rows.get(column,0)
        n.location=(column*218,300-row*349)
        self.rows[column]=row+1
        return n.outputs[out]
    def gate(self,v,x,y,name='Range'):
        q=self.node('MapRange',name,v,x,y,0.,1.)
        q.node.clamp=True
        q.node.interpolation_type='SMOOTHSTEP'
        return q
    def dot(self,a,b):return self.node('VectorMath','Dot',a,b,op='DOT_PRODUCT',out='Value')
    def norm(self,a):return self.node('VectorMath','Unit',a,op='NORMALIZE')
    def m(self,a,b):return self.node('Math','Strength',a,b,op='MULTIPLY')
    def add(self,a,b):return self.node('Math','Sum',a,b,op='ADD')
    def neg(self,x):return self.node('Math','Invert',1.,x,op='SUBTRACT')
    def power(self,a,b):return self.node('Math','Lobe',a,b,op='POWER')
    def mix(self,x,c,d,name,op='MIX'):return self.node('MixRGB',name,x,c,d,op=op)
    def dark(self,x,c,d,name):return self.mix(x,c,(*d,1.),name,'MULTIPLY')
    def light(self,x,c,d,name):return self.mix(x,c,(*d,1.),name,'SCREEN')

def group(tag):
    import bpy
    cfg=PROFILES[tag]
    key='Atelier • '+tag
    if key in bpy.data.node_groups:
        found = bpy.data.node_groups[key]
        if found.get("surface_profile_v1") != tag:
            raise ValueError("unrelated node group already uses " + key)
        return found
    tree=bpy.data.node_groups.new(key,'ShaderNodeTree')
    for name,kind,value in [('Base','NodeSocketColor',(1.,1.,1.,1.)),('Intensity','NodeSocketFloat',1.),
                             ('Softbox','NodeSocketVector',(-.41,-.71,.575)),('Contact','NodeSocketFloat',cfg.contact),
                             ('Reflector','NodeSocketVector',(.93,.29,.22)),
                             ('Sheen','NodeSocketFloat',cfg.sheen),('Grain','NodeSocketFloat',cfg.weave)]:
        entry=tree.interface.new_socket(name=name,in_out='INPUT',socket_type=kind)
        entry.default_value=value
        if kind=='NodeSocketFloat':entry.min_value=0.;entry.max_value=1.5
    tree.interface.new_socket(name='Colour',in_out='OUTPUT',socket_type='NodeSocketColor')
    src=tree.nodes.new('NodeGroupInput');src.location=(-90,460)
    out=tree.nodes.new('NodeGroupOutput')
    q=src.outputs
    g=Graph(tree)
    geo=g.node('NewGeometry','Surface').node
    n,v=geo.outputs['Normal'],geo.outputs['Incoming']
    l=g.norm(q['Softbox'])
    h=g.norm(g.node('VectorMath','Half vector',l,v,op='ADD'))
    nv=g.gate(g.dot(n,v),-.03,.98)
    nl=g.dot(n,l)
    nh=g.dot(n,h)
    r=g.node('VectorMath','View reflection',v,n,op='REFLECT')
    nz=g.dot(n,(0.,0.,1.))
    facing=g.gate(nl,-.83,.92,'Diffuse wrap')
    rim=g.power(g.neg(nv),1.45)
    side=g.norm(q['Reflector'])
    rear=g.gate(g.dot(n,side),-.09,.93,'Cool bounce')
    c=q['Base']
    c=g.dark(g.m(cfg.shade,g.neg(facing)),c,(.36,.33,.47),'Form')
    c=g.light(g.m(cfg.cool,rear),c,(.61,.76,.98) if tag not in ['skin','face'] else (.81,.79,.88),'Fill')
    if cfg.weave>0.:
        # A stable mesh-space coordinate, including for deformed surfaces.
        tc=g.node('TexCoord','Rest coordinates',out='Generated')
        noise=g.node('TexNoise','Surface grain',tc,None,120.,2.0,.53)
        noise.node.inputs['Scale'].default_value=162. if tag!='leather' else 100.
        c=g.dark(g.m(q['Grain'],g.gate(noise,.27,.69)),c,(.45,.34,.42),'Micro variation')
    if tag=='gold':
        # A warm metal with several shaped reflection panels.
        elev=g.dot(r,(0.,0.,-1.))
        k=g.dot(r,(-.74,.61,-.25))
        c=g.dark(g.m(.79,g.gate(elev,.07,-.32)),c,(.41,.30,.25),'Lower hemisphere')
        c=g.dark(g.m(.61,g.m(g.gate(elev,.22,.30),g.gate(elev,.5,.38))),c,(.41,.28,.17),'Flag')
        c=g.light(g.m(.49,g.gate(elev,.55,.75)),c,(.99,.86,.58),'Softbox')
        c=g.light(g.m(q['Sheen'],g.gate(k,.72,.89)),c,(1.,.96,.87),'Reflector')
        c=g.light(g.m(.45,g.gate(nh,.941,.987)),c,(1.,.91,.66),'Specular')
        c=g.light(g.m(.21,rim),c,(1.,.9,.72),'Glancing')
    elif tag in ['velour','knit']:
        # A broad lobe for fibres seen against the light, a separate return at grazing incidence.
        slope=g.neg(g.m(nh,nh))
        shoulder=g.power(g.node('Math','Nonnegative',slope,0.,op='MAXIMUM'),1.4)
        sheen=g.m(q['Sheen'],g.add(g.m(.57,g.m(shoulder,facing)),g.m(.76,rim)))
        c=g.light(sheen,c,(.66,.57,.60),'Fibre loft')
        c=g.light(g.m(.012,g.gate(nh,.56,.96)),c,(.8,.65,.54),'Nap')
    else:
        glossy=g.gate(nh,1.-cfg.width,1.,'Feather')
        if tag=='silk':
            # Elongate the lobe across the drape. Avoid harsh thin highlights.
            vertical=g.dot(h,(0.,0.,1.))
            distance=g.node('Math','Direction',g.add(nz,g.m(-1.,vertical)),op='ABSOLUTE')
            band=g.m(g.gate(distance,.3,.015),g.gate(nh,.28,.87))
            glossy=g.add(g.m(.34,glossy),g.m(.92,band))
        if tag in ('skin','face'):
            tint=(.99,.79,.67)
            c=g.dark(g.m(.077,g.gate(nz,.16,-.64)),c,(.81,.26,.21),'Reflected warmth')
            c=g.light(g.m(.031,g.gate(nz,-.05,.80)),c,(.99,.77,.62),'Upper planes')
            if tag=='skin':
                over=g.gate(g.dot(n,(0.,1.,0.)),-.15,.56,'Turn')
                bounced=g.gate(g.dot(n,side),.045,.58,'Side reflector')
                c=g.light(g.m(.142,g.m(over,bounced)),c,(.96,.81,.80),'Raking fill')
        else:
            tint=(.85,.76,.82) if tag!='silk' else (.98,.53,.48)
        c=g.light(g.m(cfg.rim,g.m(rim,g.add(.33,g.m(.67,rear)))),c,tint,'Soft edge')
        c=g.light(g.m(q['Sheen'],glossy),c,tint,'Specular')
    ao=g.node('AmbientOcclusion','Nearby surfaces',None,cfg.radius,n,out='AO')
    ao.node.samples=6
    ao.node.only_local=False
    occ=g.m(q['Contact'],g.neg(ao))
    tint=(.37,.14,.14) if tag in ('face','skin') else ((.41,.13,.18) if tag=='locks' else (.145,.12,.22))
    c=g.dark(occ,c,tint,'Contact')
    c=g.mix(q['Intensity'],q['Base'],c,'Amount')
    out.location=(218*(1+max(g.ord.values())),245)
    tree.links.new(c,out.inputs['Colour'])
    tree["surface_profile_v1"] = tag
    return tree

def install(material,incoming_socket,profile,gain=1.):
    if profile not in PROFILES:raise ValueError('unknown finish '+profile)
    if not math.isfinite(gain) or not 0 <= gain <= 1:
        raise ValueError('require gain in [0, 1]')
    if not getattr(material, 'use_nodes', False):
        raise ValueError('expected a material with a node tree')
    tree=material.node_tree
    if tree.nodes.get('Atelier response'):raise ValueError('response already installed')
    if not getattr(incoming_socket,'is_output',False) or incoming_socket.type not in ('RGBA','VECTOR') or incoming_socket.node.id_data!=tree:
        raise ValueError('expected a local colour socket')
    node=tree.nodes.new('ShaderNodeGroup')
    node.name='Atelier response'
    node.label=profile
    node.node_tree=group(profile)
    node.location=incoming_socket.node.location+(type(incoming_socket.node.location)((240.,0.)))
    node.width=206
    node.inputs['Intensity'].default_value=gain
    tree.links.new(incoming_socket,node.inputs['Base'])
    material['Atelier surface']=profile
    return node.outputs['Colour']
