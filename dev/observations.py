"""Source-calibrated projections and skin anchors. Only local, uncompressed GLB."""
import json
import math
import struct
from pathlib import Path

from .anatomy import palm_reading, compare_widths, widths, point


def array_index(x,n):
    if type(x) is not int or not 0<=x<n:
        raise ValueError('顶点或缓冲索引无效')
    return x


class Scene:
    """Inspect exported bind coordinates, not Blender names or simulated motion."""
    def __init__(self, path):
        self.raw = Path(path).read_bytes()
        magic,v,size,n,t=struct.unpack_from('<4sIIII', self.raw)
        if (magic,v,size,t)!=(b'glTF',2,len(self.raw),0x4E4F534A):
            raise ValueError('缺少有效的 GLB 2 文件头')
        j=self.j=json.loads(self.raw[20:20+n])
        start=self.start=28+n
        m,t=struct.unpack_from('<II', self.raw,start-8)
        if t!=0x004E4942 or start+m>size or len(j['buffers'])!=1 or j['buffers'][0]['byteLength']>m:
            raise ValueError('需要自包含的 GLB 二进制数据')
        if any('uri' in a for k in ('buffers','images') for a in j.get(k,[])):
            raise ValueError('需要内嵌资源')
        self.table={}
        self.summary=[]
        reachable=set()
        self.mirrored=set()
        scene=j['scenes'][array_index(j.get('scene',0),len(j['scenes']))]
        queue=[(n,1) for n in scene['nodes']]
        while queue:
            n,parent=queue.pop()
            if n in reachable:
                continue
            reachable.add(n)
            node=j['nodes'][array_index(n,len(j['nodes']))]
            orient=parent*handed(node)
            if orient<=0:
                self.mirrored.add(str(n))
            queue.extend((child,orient) for child in node.get('children',[]))
            if 'mesh' not in node:
                continue
            m=node['mesh']
            mesh=j['meshes'][array_index(m,len(j['meshes']))]
            for idx,prim in enumerate(mesh['primitives']):
                key=f'{n}/{idx}'
                attrs=prim['attributes']
                if 'POSITION' not in attrs:
                    continue
                acc=j['accessors'][array_index(attrs['POSITION'],len(j['accessors']))]
                if acc['type']!='VEC3' or acc['componentType']!=5126 or 'sparse' in acc or acc['count']<3:
                    raise ValueError('请用普通浮点坐标导出，不使用压缩网格')
                view=j['bufferViews'][array_index(acc['bufferView'],len(j['bufferViews']))]
                offset=view.get('byteOffset',0)
                inner=acc.get('byteOffset',0)
                stride=view.get('byteStride',12)
                count=acc['count']
                if (view.get('buffer',0)!=0 or min(offset,inner)<0 or stride<12 or
                    inner+(count-1)*stride+12>view['byteLength'] or
                    offset+view['byteLength']>j['buffers'][0]['byteLength']):
                    raise ValueError('坐标越过 GLB 缓冲区')
                self.table[key]=(start+offset+inner,stride,count)
                targets=sum('POSITION' in target for target in prim.get('targets',[]))
                skin=('skin' in node and {'JOINTS_0','WEIGHTS_0'}<=attrs.keys() and
                      bool(j['skins'][array_index(node['skin'],len(j['skins']))].get('joints')))
                self.summary.append(dict(key=key,name=node.get('name',mesh.get('name','')),
                                         vertices=count,skin=skin,shape_targets=targets,orientation=orient))
        if not self.summary:
            raise ValueError('当前场景无可见网格节点')

    def mean(self,key,indices):
        if key not in self.table:
            raise ValueError('手部锚点使用了不存在的图元 '+str(key))
        base,stride,count=self.table[key]
        if not isinstance(indices,list) or not indices or len(set(indices))!=len(indices):
            raise ValueError('每个锚点需一组不重复的顶点索引')
        points=[struct.unpack_from('<fff',self.raw,base+stride*array_index(i,count)) for i in indices]
        return point([math.fsum(v)/len(points) for v in zip(*points)])

    def hand(self,side,inputs):
        primary=inputs['primitive']
        if primary not in self.table:
            raise ValueError('按 evidence/model.json 填节点号/图元号，不用原生对象的顶点号')
        if primary.split('/')[0] in self.mirrored:
            raise ValueError('手所在节点有镜像或退化缩放。在副本应用变换、修正绕序与绑定，再复查。')
        def get(p):
            key=primary
            if isinstance(p,dict):
                key=p['primitive']
                if key.split('/')[0]!=primary.split('/')[0]:
                    raise ValueError('一只手的顶点须在同一节点的局部坐标系。先统一绑定空间。')
                p=p['indices']
            return self.mean(key,p)
        a={n:get(inputs[n]) for n in ('wrist','index','little','thumb_root','thumb_tip','nail','pad')}
        a['rays']={k:[get(group) for group in inputs['rays'][k]]
                   for k in ('index','middle','ring','little')}
        if any(len(q)!=4 for q in a['rays'].values()):
            raise ValueError('每指提供近段两站和末段两站的四组顶点')
        if len({tuple(ray[-1]) for ray in a['rays'].values()})!=4:
            raise ValueError('四个指尖不能重合或复制同一根手指')
        return dict(anchors=a,**palm_reading(side,a))


def handed(node):
    if 'matrix' in node:
        m=node['matrix']
        if len(m)!=16:
            raise ValueError('GLB 节点矩阵需 16 项')
        a,b,c,d,e,f,g,h,i=[m[j] for j in (0,1,2,4,5,6,8,9,10)]
        det=a*(e*i-h*f)-d*(b*i-h*c)+g*(b*f-e*c)
    else:
        det=math.prod(point(node.get('scale',[1,1,1])))
    if not math.isfinite(det) or det==0:
        return 0
    return 1 if det>0 else -1


def evidence_points(sample, size, tag, needs_curve):
    if not isinstance(sample, list) or len(sample)<(3 if needs_curve else 2):
        raise ValueError(tag+' 需要原图上的有序路径，曲线要覆盖起点、转折和终点')
    w,h=size
    for xy in sample:
        if (not isinstance(xy,list) or len(xy)!=2 or
            not all(type(a) in (float,int) and math.isfinite(a) for a in xy)
            or not (0<=xy[0]<w and 0<=xy[1]<h)):
            raise ValueError(tag+' 线超出原图范围')
    if len(set(map(tuple,sample)))<(3 if needs_curve else 2):
        raise ValueError(tag+' 数据退化为重复点')


def profile(record, size):
    w,h=size
    result=widths(record)
    if record['height']>h:
        raise ValueError('标尺超出原图')
    if not (record['shoulder'][-1][0]<record['waist'][0][0] and record['waist'][-1][0]<record['lower'][0][0]):
        raise ValueError('请按从上到下的顺序分别采样三段不同的高度，不要让三段重叠')
    for k in ('shoulder','waist','lower'):
        if any(not(0<=y<h and 0<=x0<x1<=w) for y,x0,x1 in record[k]):
            raise ValueError('横宽区间超出原图 '+k)
    return result


def width_example():
    return dict(height=None,shoulder=[],waist=[],lower=[])


def hand_example():
    return dict(primitive='',wrist=[],index=[],little=[],thumb_root=[],thumb_tip=[],nail=[],pad=[],
                rays={k:[[],[],[],[]] for k in ('index','middle','ring','little')})
