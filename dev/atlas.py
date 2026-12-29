"""Routes a maker to a concrete, original, annotated study. No user data."""
from functools import lru_cache
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
PLATES = HOME/'examples'/'plates'
# The first plate is the entry point. Look at the companion views before deciding.
NOTES = {
    'copper-body': ('同一层的横宽', '沿同一条腰线分开两袖和腰身。在哪三段取中位宽，哪一段会误收进手臂？'),
    'copper-stance': ('重力线和体块', '先立肩髋踝，区分体块和倾角。再沿两侧胸壁和胸前下缘走到肋腹、腰背和髋，哪里衣物跨空？'),
    'copper-contour': ('额颊、发宽与收窄速度', '独立描左右颊颌。在哪里转向，进入和离开时各往哪走，怎样收进颏底？头发接手时停笔。'),
    'copper-turn': ('轮廓换边与同高截面', '追踪同一高度的可见边，哪一个角度由另一块表面接管？投影相遇后，用剖面检查深度。'),
    'copper-variables': ('一次只改一个因素', '缩小后区分眼裂、鬓束、发顶与颌宽的贡献。先做哪组单项对照，组合后要保住哪里？'),
    'copper-head': ('同眼高的正斜侧', '撤掉遮挡再比下颌角到颏底的弧。正面改善时，哪一段在侧面反而变平了？'),
    'copper-eye': ('上睫带逐列复测', '用原坐标分开睫尾、主弧、眼裂与折线。在哪两列变化反向？哪段因遮挡必须换角？'),
    'copper-iris': ('瞳孔、虹膜与反光', '只关反光，查色层边缘与瞳形。恢复反光和转面后，远眼哪一层先消失？'),
    'copper-lash': ('睫束的近看与整脸', '从外眦沿睫根追到束尖，再缩回整脸。远眼还有分叉吗，眼裂是否连着变化？'),
    'copper-hair': ('发区与遮眼', '定眼线和采样列，按列记录发下缘。转面后哪一束先挡住眼尾，根向与后颈怎样衔接？'),
    'copper-nape': ('从耳后到发髻', '沿耳轮、发底和颈线追一圈。补底发后哪个角度最容易多出一块尖角？'),
    'copper-collar': ('衣服的内外层与承托', '沿领缘追一整圈，分清开口、翻边与穿出。换装或转头要让哪两层分开检查？'),
    'copper-surface': ('固定几何看亮带', '分开色块、光带、材质响应和体积。图中只换颜色，针对本题还需要哪次换光？'),
    'hand-frame': ('角色左右与掌向', '跟着同一只手从腕到拇根、食小指根、甲面和指腹。轻屈时怎样识别整掌翻转与单指偏转？'),
    'woven-clasp': ('逐股、负形和挂点', '逐股记端点、孔洞和每一次上下交错。背面未知时，哪个支承是假设，怎样翻面检查？'),
    'control-response': ('中间态、延迟与复位', '锁定同一截线或挂点。输入归零时实际读数归零了吗？在哪一帧核对穿插、滞后与导出差异？')
}
ROUTES = {
    'whole': ('copper-body','copper-stance','copper-variables'),
    'body': ('copper-stance','copper-body','copper-collar'),
    'hands': ('hand-frame','control-response'),
    'face': ('copper-contour','copper-turn','copper-head','copper-variables'),
    'eyes': ('copper-eye','copper-iris','copper-lash','copper-turn'),
    'hair': ('copper-hair','copper-nape','copper-surface'),
    'outfit': ('copper-collar','woven-clasp','copper-body'),
    'skin': ('copper-surface','copper-iris','copper-eye'),
    'expression': ('control-response','copper-iris','copper-lash'),
    'motion': ('control-response','hand-frame','copper-stance'),
    'badge': ('woven-clasp','copper-collar'),
    'wing': ('woven-clasp','control-response','copper-body'),
    'tail': ('control-response','copper-turn','copper-hair'),
    'horn': ('copper-turn','copper-hair','woven-clasp')
}
ALIASES = {
    'whole':'整角 全身 比例 肩宽 测绘 身材 头身 体型 设计 肩腰',
    'hands':'手掌 拇指 指甲 掌向 手部 手指 掌背 桡侧 腕口 手腕',
    'body':'身体 躯干 膝盖 站姿 背脊 肩膀 腿部 侧胸 胸形',
    'face':'颏尖 下巴 下颌 颊 脸型 头型 正脸 面部 侧脸 眼眶 口角 唇 齿白 牙 嘴',
    'eyes':'眼睛 睫毛 眼裂 虹膜 瞳孔 眼尾 眼角 眼皮 双眼皮 眼睑 外眦',
    'hair':'头发 刘海 发丝 发际 发量 鬓角 后脑 发型 发冠 额发 发梢',
    'outfit':'服装 袖口 领口 纸样 衣服 鞋子',
    'badge':'标志 纹章 扣饰 花纹 标识 徽章 编结',
    'skin':'妆容 皮肤 材质 亮带 反光 肤色 高光',
    'expression':'表情 眨眼 口型 闭眼 眼动',
    'motion':'运动 绑定 动作 物理 随动 回稳 动捕 行走 步态 重定向'}

PRACTICE={
    'eyes':('01-lash.png',),
    'face':('02-mouth.png',),
    'hair':('03-crown.png','05-layers.png'),
    'body':('04-profile.png',)}


def lookup(text, ids=()):
    from .assignments import TASKS
    if not text:
        return list(ROUTES)
    q=text.lower().strip()
    if q in ROUTES:
        return [q]
    keys=[k for k,v in ALIASES.items() if any(word in q for word in v.split())]
    ids=set(ids)
    for k,rows in TASKS.items():
        if any(code in ids or code==q for code,_ in rows):
            keys.append(k)
    mapping={'head':'face','face':'face','eye':'eyes','body':'body','hair':'hair',
             'look':'skin','rig':'motion','design':'whole','garment':'outfit',
             'eyewear':'eyes','tether':'badge'}
    for prefix,k in mapping.items():
        if q==prefix or any(code.startswith(prefix+'.') for code in ids):
            keys.append(k)
    return list(dict.fromkeys(keys)) or ['whole']


def for_part(k):
    route=ROUTES.get(k,('woven-clasp','copper-turn','control-response'))
    return [dict(id=i,image='examples/plates/'+i+'.png',title=NOTES[i][0],
                 ask=NOTES[i][1],kind='实作' if i.startswith('copper-') else '构造示意') for i in route]


def show(k):
    if k and k not in ROUTES:
        keys=lookup(k)
    else:
        keys=[k] if k else list(ROUTES)
    print('从仓库根打开原图，首图看方法，辅图看它漏掉的角度。只迁移方法，不沿用人物、数值或图像。')
    if any(name in PRACTICE for name in keys):
        print('另看 plan 生成的 practice/ 对应构造示意。独立练习用 python -m examples.measurements work/lessons，输出到新目录。')
    seen=set()
    for name in keys:
        for item in for_part(name):
            if item['id'] in seen:
                continue
            seen.add(item['id'])
            print(name,item['image'],item['title'],'·',item['ask'])


@lru_cache(maxsize=1)
def gallery_signatures():
    import cw
    return frozenset(cw.image_signature(PLATES/(name+'.png')) for name in NOTES)
