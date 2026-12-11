import sys, zipfile, re
from xml.etree import ElementTree as ET
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
z=zipfile.ZipFile(sys.argv[1])
names=sorted([n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$',n)],key=lambda n:int(re.findall(r'\d+',n)[0]))
for n in names:
    k=int(re.findall(r'\d+',n)[0]); root=ET.fromstring(z.read(n))
    print(f"\n=== Slide {k} ===")
    for p in root.iter('{%s}p'%ns['a']):
        t=''.join(x.text or '' for x in p.iter('{%s}t'%ns['a'])).strip()
        if t: print(t)
    nn=f'ppt/notesSlides/notesSlide{k}.xml'
media=[(i.filename,i.file_size) for i in z.infolist() if i.filename.startswith('ppt/media/')]
print("\n=== MEDIA ===");[print(f,s) for f,s in sorted(media,key=lambda x:-x[1])[:25]]
