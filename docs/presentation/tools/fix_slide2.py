import sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src)
zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == 'ppt/slides/slide2.xml':
        s = data.decode('utf-8')
        old1, old2 = '<a:t>Swagatam</a:t>', '<a:t> Malakar - 0112230981</a:t>'
        assert s.count(old1) == 1 and s.count(old2) == 1
        s = s.replace(old1, '<a:t>Swagotam</a:t>').replace(old2, '<a:t> Malakar - 0112231068</a:t>')
        data = s.encode('utf-8')
    zout.writestr(item, data)
zout.close()
