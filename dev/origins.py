"""Render the registered status of a source, independently of free-form captions."""
import cw as c

LABELS = {
    'input': ('原图', 'input'),
    'generated': ('生成假设', 'generated'),
    'design': ('自绘设计', 'design'),
    'supplement': ('补充图', 'supplement'),
    'research': ('研究图', 'study'),
    'unknown': ('来源待核', 'unverified'),
}


def registry(w):
    """Read once per page or report. The survey gate checks the complete file hashes."""
    roles={}
    if (w/'brief.json').is_file():
        brief=c.read(c.safe(w,'brief.json'))
        roles=dict.fromkeys(brief['references'],'input')
    if (w/'sources.json').is_file():
        for row in c.read(c.safe(w,'sources.json')):
            name,role=row['file'],row['role']
            c.require(role in LABELS and role not in ('input','unknown'),'补图必须声明真实用途')
            c.require(name not in roles,'来源登记冲突 '+name)
            roles[name]=role
    return roles


def tag(w,name):
    return LABELS[registry(w).get(name,'unknown')]
