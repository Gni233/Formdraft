"""Build one fully offline HTML from the editable plain static component sources.
Only local files in this workbench directory are used. No network or minification.
"""
import pathlib,re,hashlib,json
P=pathlib.Path(__file__).resolve().parent
def read(n):
 p=P/n
 if not p.is_file():raise FileNotFoundError(p)
 return p.read_text('utf-8')
h=read('index.html')
css=['workbench.css','compare.css','timeline.css']
js=['project.js','viewer.js','compare.js','timeline.js','demo-data.js','app.js']
for f in css:
 pattern=r'<link\s+rel="stylesheet"\s+href="'+re.escape(f)+r'">';content=re.sub(r'</style',r'<\\/style',read(f),flags=re.I)
 h,n=re.subn(pattern,lambda m:'<style data-component="'+f+'">\n'+content+'\n</style>',h)
 assert n==1,(f,n)
for f in js:
 pattern=r'<script\s+src="'+re.escape(f)+r'"></script>';content=re.sub(r'</script',r'<\\/script',read(f),flags=re.I)
 h,n=re.subn(pattern,lambda m:'<script data-component="'+f+'">\n'+content+'\n</script>',h)
 assert n==1,(f,n)
assert not re.search(r'<script[^>]+\bsrc\s*=|<link[^>]+\brel="stylesheet"',h)
# Full original Three MIT license in standalone as well as editable source package.
license=read('VIEWER-THREE-LICENSE.txt').replace('--','—')
h=h.replace('</head>','<!-- Bundled Three.js and official examples license:\n'+license+'\n-->\n</head>')
o=P/'Character-Workbench.html';o.write_text(h,encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r={'file':o.name,'bytes':o.stat().st_size,'sha256':sha(o),'embedded_components':{f:sha(P/f)for f in css+js},'external_script_or_stylesheet_links':0,'scope':'single offline HTML; actual embedded anonymous GLB; no runtime network dependency'}
(P/'SINGLE-BUILD.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r,indent=2))
