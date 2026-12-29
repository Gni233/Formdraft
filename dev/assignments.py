"""First-build obligations. Keys describe regions, not file counts or style scores."""
import csv
import re
from pathlib import Path

# Each line has one question that changes the first construction decision.
# The support cards contain parameter, manufacture, joint and return evidence.
TASKS = {
    'whole': [
        ('design.intent','交付尺度下什么决定角色身份？分出主要形状、特殊构件与识别符号。'),
        ('design.reference','哪些是原图、补图和自定设计？检查朝向、镜头、生成输入和矛盾。'),
        ('look.stroke','先不看模型，放大原图检查脸、肤内、发外沿、发内和衣边，确定用线方法和禁画区。保持实际线宽、断续和深浅，重开交换件复查。见 LINEWORK.md。'),
        ('body.ratio','量同身高的肩袖、腰与下段横宽，另记肩峰可见性、头身与肩髋位置。')],
    'body': [
        ('body.stance','足底、膝髋、胸廓、耳点沿重力线怎样排列？'),
        ('body.neck','颈根怎样接胸锁关节、颈侧与枕下？藏发后查头颈同轴、宽度变化和扭转。'),
        ('body.shoulder','锁骨到肩峰的斜率、三角肌转向和袖窿边界分别在哪里？'),
        ('body.upperarm','同一姿态查肩峰到肘的内外缘、腋褶、转腕与袖口留量。关掉衣袖确认上臂没有跟着变细。'),
        ('body.bust','先立胸廓。胸前上坡从哪里转为回收，胸侧怎样绕回前腋，胸下怎样接到肋弓？'),
        ('body.waist','从下肋走到髋展。正面两侧、侧面腹前与腰背各在何处收放，哪些深度只是假设？'),
        ('body.back','肩胛、脊沟、腰背及骨盆的正负形怎样接续？'),
        ('body.thigh','胯外转向、腿根、内收肌和膝上收窄各在何处？分开可见腿线与衣下支撑。'),
        ('body.knee','大腿、膝、胫骨与小腿的转折如何在侧、正、斜面对应？'),
        ('body.calf','量胫前直段、两侧腓肠肌峰位差、跟腱和踝点，换侧面查直立承重。'),
        ('body.foot','脚踝、脚弓、前掌与跟骨如何支承鞋底？')],
    'hands': [
        ('body.forearm','在左右前臂各画桡尺侧，旋前旋后怎样过渡到腕口？'),
        ('body.palm','辨清两手的角色左右、掌背、腕点、食小指根和掌弓。'),
        ('body.thumb','拇根是否起自桡侧？第一掌骨、虎口与对掌面如何转向？'),
        ('body.web','标每个指蹼深度和指根弓，查掌指是否真的接起来。'),
        ('body.fingers','四指各节如何从近到远弯向指腹？留正面与端视。'),
        ('body.nail','甲床、指腹和指尖的方向是否互相支持？轻屈再复位。')],
    'face': [
        ('head.vault','区分发量、颅顶与额顶，正侧和横截怎样共同定头型？'),
        ('head.cheek','只取肤色与描线相接的内缘。量鬓发尖下刚露肤的短段、每次转向和颏底。发遮处断开，另探墨线外缘。'),
        ('head.mandible','去颈查低层侧颌退出点与颏宽，检验侧影和颈根。'),
        ('head.chin','从两侧短弧收到颏端，比较颏宽、切线和唇下转面。斜面与低角度检查独立凸尖或缺口。'),
        ('head.ear','耳根、耳廓、耳甲及后皮怎样接入颅侧？'),
        ('face.ala','标鼻根、鼻尖、鼻翼转向及遮挡，不把暗孔当高度。'),
        ('face.corner','从画左口角沿上口缘至画右口角。比较两端入角、肩段和中央相对两角连线的拱高。见 FACIAL.md。'),
        ('face.lowerlip','沿下唇可见边从两角到中央，分出平段、转角、下缘阴影和口腔边。'),
        ('face.teeth','从可见口角宽度量齿白的左右止点和上下缘。遮住、无牙或仅一行浅色时分别说明。见 FACIAL.md。'),
        ('face.ink','哪些笔触属于唇、鼻尖与人中？列出禁画区，斜面查反向描边、浮线、穿插，侧面保留真实外轮廓。')],
    'eyes': [
        ('eye.axis','用头中线作独立纵轴。先画眼、眉、鼻、口、颏和双颊平行辅助线。按画左、画右记录瞳心、内眦、外眦三对。分开原稿角度与静置目标。见 EYES.md。'),
        ('eye.fissure','上睑内缘从内向外，分开短直段、弯段、折向与遮挡，另量上睫覆盖。'),
        ('eye.lower','下睑从内向外，标平段、转角、露白和虹膜下缘的关系。不要默认圆弧。'),
        ('eye.margin','横纵各切一刀，分清眼白、睑返、折层与后方支承。'),
        ('eye.upperlash','标睫毛根线弧度、分束与尾端，区分描线和实体。'),
        ('eye.lateral','外挑墨尖、眼白外端和向下回收的笔尾各在哪里？量回收处根、中、尾宽度，分清尖楔、短笔或断口，核半闭与全闭。见 FACIAL.md。'),
        ('eye.lowerlash','逐段识别下睫、下眼线和空白。区分外眦根部接合、眼白边缘和下睫毛，跟随下睑开合。'),
        ('eye.iris','虹膜外环、瞳孔、遮挡、亮斑和眼白有哪些分层？'),
        ('eye.glint','找主副高光、透亮下缘和暗带在遮挡内的位置，换视线和受光方向检查跟随。'),
        ('eye.brow','眉头到眉尾如何随眉弓绕向颞侧？')],
    'hair': [
        ('hair.scalp','标发际、头皮覆盖和耳窗，撤掉主发束查露底。'),
        ('hair.part','分缝、旋心、根部起向和冠部体积如何组织？'),
        ('hair.crown','先分清外发缘和内部主分界。逐层量发冠两侧展开，追每条可见分界的起收与中段。换斜面分清搭接、描线和暗谷。见 PROFILES.md。'),
        ('hair.window','发束如何围合脸窗，眉眼、眼尾与颊线各被遮去多少？转面复核负形。'),
        ('hair.fringe','正面额发微测。每个可辨梢在 locks 标 fringe=true，量两道束宽、分叉、梢向，量眉上与近眼的束间留白。见 PROFILES.md。'),
        ('hair.light','亮带怎样在额发、主束和发尾间衔接或中断？查亮带相位、明暗分界和发缝，分清受光与结构。'),
        ('hair.lock','逐个影响剪影与遮挡的主束量根、走向、宽厚、分叉和尾尖。'),
        ('hair.temple','沿颞侧至脸窗下缘看内外束何时分开、向哪里收尾。侧面把鬓梢、下颌和口角分开。'),
        ('hair.tip','追影响剪影的一段梢尖。量进入方向、末段渐细和出向，分开自然收束、平切、回钩与遮挡。'),
        ('hair.flow','沿根、中段、分叉至梢读纹理方向，斜面查法线和高光跨束误连。不可见的内部结构保留为推断。'),
        ('hair.fork','沿母束弧长做二次分束，安排明脊暗谷和错层收尖。在斜后与使用尺寸查并束。'),
        ('hair.nape','后脑分层、后颈与领口转头时如何避让？')],
    'outfit': [
        ('garment.pattern','按穿着次序分片，量前后纵料、松量、接缝和开合。'),
        ('garment.bodice','前后衣片如何绕过胸廓、肩胛与腰？比对系带、省道、受力褶和支撑面。'),
        ('garment.collar','衣领如何承托在肩颈上？检查翻边、内衬与锁骨。'),
        ('garment.sleeve','袖山、袖窿、袖口截面如何连接，转肘后哪侧堆褶？'),
        ('garment.cuff','查开口厚度、内衬外翻、装饰接缝和转腕空间，确认与内臂真实分离。'),
        ('garment.hem','下摆层叠、折返、布厚和动态余量怎样分配？'),
        ('garment.button','逐件区分结构扣、纹样、编织、交错和实际锚点。'),
        ('garment.shoe','鞋面、底、跟座、踝口与脚趾分别怎样接合？')],
    'skin': [
        ('look.tone','取一块皮肤本身的亮面和暗面，和发、布分材质复看。'),
        ('look.roughness','同机位换光，观察高光的宽度、碎度与移动。'),
        ('look.fabric','织纹、刺绣、金属和皮革在使用尺寸能分清吗？')],
    'expression': [
        ('rig.lids','闭眼由睑缘遮盖还是眼层变形？看半闭与叠加视线。'),
        ('rig.gaze','四向视线、瞳孔和反光如何保持层次与相位？'),
        ('rig.visemes','试元音、眉口组合、互斥与归零，分别复看原生和导出。')],
    'motion': [
        ('rig.skeleton','统一单位、姿态、骨轴与身体版本，保留绑定前后的锚点。'),
        ('rig.attachment','查袖边、饰物与身体的共同挂点，抬臂并检查中间态。'),
        ('rig.secondary','检查发、衣、附件及邻接部件的相对运动、受限与回稳。'),
        ('rig.delivery','冷开原生和重读交换件，实测同一控制的响应与复位。')]
}
# Expand only the cards whose decision needs independently drawn silhouettes.
ARCS = {
    'eye.fissure': {'left':'画左上睑', 'right':'画右上睑'},
    'eye.lower': {'left':'画左下睑', 'right':'画右下睑'},
    'head.cheek': {'left':'正视图左侧', 'right':'正视图右侧'},
    'body.bust': {'left':'正视图左胸侧', 'right':'正视图右胸侧',
                  'front':'正侧视图小尺度，从上胸斜坡经最前段、下弧至腰封，沿前缘逐段描线，另标遮挡。见 PROFILES.md'},
    'body.waist': {'left':'正视图左肋腹至髋', 'right':'正视图右肋腹至髋',
                   'front':'侧面腹前至骨盆', 'back':'侧面腰背至上臀'}
}


PAIRS={'eye.lateral':{'left':'画左外眦','right':'画右外眦'}}


def card_key(code):
    pieces=code.split('.')
    root='.'.join(pieces[:2])
    return root if is_arc(code) or (len(pieces)==3 and pieces[2] in PAIRS.get(root,{})) else code


def routes(items):
    for code,question in items:
        sides=ARCS.get(code) or PAIRS.get(code)
        if not sides:
            yield code,question
        else:
            for side,title in sides.items():
                yield code+'.'+side,title+' · '+question


def is_arc(code):
    bits=code.split('.')
    return len(bits)>2 and bits[2] in ARCS.get('.'.join(bits[:2]),{})


EXTRAS = {
    'eyewear':(('眼镜','单片镜','护目镜','目镜','镜腿','眼镜框','spectacles','eyeglasses','monocle'),
               '先分框、桥、镜片与鼻耳支点，量正面开窗、镜腿折角和眉睫遮挡。'),
    'tether':(('链条','挂链','挎包','背包','怀表','吊坠','提包','satchel','pendant','pocket watch','handbag'),
              '量附着点、受力方向、悬垂长度和边界，分出被衣发遮挡的段落，复查摆动与碰撞。'),
    'horn':(('龙角','兽角','鹿角','horn','horns','antler','antlers'), '量角根接面、轴线、横截收尖、分岔、鳞序和前后倾。'),
    'wing':(('翅膀','翅翼','双翼','翼膜','wing','wings'), '分可见翼膜和推定翼根，画支骨、翼尖、支承和穿衣开口。'),
    'tail':(('尾巴','尾鳍','尾根','龙尾','兽尾','猫尾','狐尾','狼尾巴','鱼尾鳍','长尾','尾弯','尾口','tail','tails'),
            '从根部核实归属。若为身体附肢，画尾轴、截面、滚转、末端、关节承托与穿衣口。毛束、鳞列按所见分别记录。'),
    'badge':(('纹章','徽章','标志','编结','绳结','徽记','logo','emblem'),'按身份辨识度分解线股、负形、前后遮挡和附件固定。')
}


def _term(text,word):
    if word.isascii():
        return re.search(r'(?<![a-z])'+re.escape(word)+r'(?![a-z])',text) is not None
    return word in text


BOW = r'(?:蝴蝶结|领结|蝶结|\bbow(?:[ -]?tie|knot)s?\b|\b(?:satin|ribbon|waist|hair|dress|collar)[ -]bows?\b)'
# Match the immediate noun phrase only. A bow tied to an actual wing
# needs both tasks, just as a fox tail can carry a fabric bow.
BOW_WINGS = re.compile(
    r'(?:双翼|翅膀|翅翼)(?:状|形|式)?(?:的)?(?:蝴蝶结|领结|蝶结)|'
    r'(?:蝴蝶结|领结|蝶结)(?:的)?(?:左右)?双翼|'
    r'\b(?:two[ -])?wing(?:s|ed)?[ -](?:shaped[ -])?(?:bow(?:[ -]?tie)?s?|bowknots?)\b|'
    r"\b(?:bow[ -]?tie|ribbon[ -]bow|waist[ -]bow|hair[ -]bow)(?:['’]s)?[ -]wings?\b",re.I)


def motion_cues(brief):
    """Suggest motion studies only from a request, never from a reviewer's side notes."""
    clauses=re.split(r'[。；！？，,;!?\n.]|但是|但要|\bbut\b',brief,flags=re.I)
    def asked(pattern):
        for clause in clauses:
            for found in re.finditer(pattern,clause,flags=re.I):
                before=clause[:found.start()]
                if re.search(r'(?:不要|不做|不用|无需|不接|不含|不需|不演示|不演|不必|不要求|不使用|跳过|禁止|不带|无|不).{0,8}$'
                             r'|\b(?:no|not|without|skip|exclude|avoid|omit)\b(?:\W+\w+){0,3}\W*$',before,re.I):
                    continue
                if re.search(r'^(?:不需要|不要|不用|跳过|暂缓|不做)',clause[found.end():].strip()):
                    continue
                return True
        return False
    if asked(r'动捕|动作捕捉|动作重定向|重定向动作|\b(?:mocap|motion[ -]capture|retarget(?:ing)?)\b'):
        yield 'rig.retarget','核对动作来源和用途，先配源、目标静置姿态和局部轴，再用一处单关节运动排除父骨重复旋转。见 MOTION.md。'
    if asked(r'行走|走路|步态|漫步|走几步|跑步|奔跑|换撑|\b(?:walking|walk cycle|run cycle|running animation|gait)\b'):
        yield 'rig.stride','逐次标接地、交接、离地，复测鞋底支撑点位移、地面余量、骨盆路径和循环接缝。见 MOTION.md。'


def tasks(text,*,brief=None):
    """Attach the relevant study to the maker without dropping an independent limb."""
    topics={**TASKS, **propose(text)}
    topics['motion']=[*topics['motion'],*motion_cues(text if brief is None else brief)]
    if re.search(BOW,text,re.I) or BOW_WINGS.search(text):
        detail=('garment.bow','按固定处区分布结和附肢。逐件查结心、左右回环宽厚、内折空腔与垂带，背面确认支承。不同位置另量。')
        topics['outfit']=[*topics['outfit'],detail]
    return topics



def propose(brief):
    """Give a cue a host before assigning anatomy. Keep unrelated clauses separate."""
    s=BOW_WINGS.sub('蝴蝶结',brief.lower())
    result={k:[('custom.'+k,q)] for k,(terms,q) in EXTRAS.items()
            if k!='tail' and any(_term(s,t) for t in terms)}
    terms,question=EXTRAS['tail']
    for clause in re.split(r'[。；！？，,;!?\n.]',s):
        clause=re.sub(r'(?:眼|眉|发|辫|马|睫|笔|线|袖)尾(?:巴|弯|根|口)?|'
                      r'\b(?:pony|pig|twin)[ -]tails?\b','',clause)
        if not any(_term(clause,t) for t in terms):
            continue
        garment=re.search(r'缎带|丝带|飘带|系带|腰带|腰封|蝴蝶结|裙摆|流苏|垂穗|披风|'
                          r'\b(?:ribbon|bow|sash|streamer|coat|scarf)\b',clause)
        anatomy=re.search(r'龙尾|兽尾|猫尾|狐尾|尾鳍|尾椎|鳞片|毛茸茸|长尾[猫狐龙兽]|'
                          r'\b(?:dragon|fox|cat|furred|fluffy|scaly)\b',clause)
        if garment and not anatomy:
            result['streamer']=[('custom.streamer','先核对长尾的根部归属。布饰量挂点、折返、双边宽度、层序和末端走势，换角确认与衣身的间隙。若证据指向身体附肢，另列尾轴与关节。')]
        else:
            result['tail']=[('custom.tail',question)]
    return result


def cards():
    result = {}
    for path in sorted(Path(__file__).with_name('parts').glob('*.tsv')):
        with path.open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f, delimiter='\t'):
                result[row['id']] = row
    return result
