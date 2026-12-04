"""The tab icon: static/favicon.svg with PNG fallbacks, linked from every page the hub serves. Every page loads it from the public
/oauth/assets/ (the portal pages did from /static until 1.50.0, when the owner's own icon came to be served under the same names there).
Read-only: these tests only read source files and call the asset handler."""
import asyncio
import posixpath
import re
import struct
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from types import SimpleNamespace

__all__=['TabIconTests']
ROOT=Path(__file__).resolve().parents[1]
ICONS={'favicon.svg':None,'favicon-32.png':32,'apple-touch-icon.png':180}

def png_size(data):
    """Width and height of a whole PNG: every chunk's checksum must hold, so a file cut short in a save fails here."""
    if data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR': raise AssertionError('not a PNG')
    pos,kinds=8,[]
    while pos<len(data):
        size=struct.unpack('>I',data[pos:pos+4])[0];end=pos+12+size
        if end>len(data): raise AssertionError('PNG cut short')
        kind,body=data[pos+4:pos+8],data[pos+8:pos+8+size]
        if zlib.crc32(kind+body)!=struct.unpack('>I',data[end-4:end])[0]: raise AssertionError('broken PNG chunk')
        kinds.append(kind);pos=end
    if kinds[-1]!=b'IEND': raise AssertionError('PNG has no end')
    return struct.unpack('>II',data[16:24])

def icon_links(page):
    head=page.split('</head>',1)[0]
    return {m.group(2):m.group(1) for m in re.finditer(r'<link rel="(icon|apple-touch-icon)" href="([^"]+)"',head)}

class TabIconTests(unittest.TestCase):
    def test_icon_files(self):
        root=ET.fromstring((ROOT/'static/favicon.svg').read_text(encoding='utf-8'))
        self.assertTrue(root.tag.endswith('svg'));self.assertEqual(root.get('viewBox'),'0 0 32 32')
        for name,size in ICONS.items():
            if size: self.assertEqual(png_size((ROOT/'static'/name).read_bytes()),(size,size),name)

    def test_portal_pages_link_the_icon(self):
        # index.html is served at /ai/ (and, without look.js, at /ai/classic); login-setup.html sits in static/ itself. Since 1.50.0 every page
        # links /oauth/assets/, which serves these static files, or the owner's own icon under the same names (hub_tests/branding_cases.py).
        from hubweb import oauth_page
        for page,base in (('static/index.html',''),('static/login-setup.html','static/')):
            found=icon_links((ROOT/page).read_text(encoding='utf-8'))
            self.assertEqual(sorted(Path(h).name for h in found),sorted(ICONS),page)
            for href in found:
                self.assertEqual(posixpath.normpath(base+href),'oauth/assets/'+Path(href).name,f'{page}: {href}')
                self.assertIn(Path(href).name,oauth_page.ASSETS); self.assertTrue((ROOT/'static'/Path(href).name).is_file(),href)

    def test_sign_in_pages_link_and_serve_the_icon(self):
        from hubweb import oauth_page, oauth_web
        page=oauth_page.portal('req',{'password':True,'passkey':False})
        found=icon_links(page)
        self.assertEqual(sorted(found),sorted('assets/'+n for n in ICONS))
        for name in ICONS:
            self.assertTrue(oauth_web.is_public('/oauth/assets/'+name),name)
            resp=asyncio.run(oauth_web.asset(SimpleNamespace(path_params={'name':name})))
            self.assertEqual(resp.status_code,200,name)
            self.assertEqual(resp.body,(ROOT/'static'/name).read_bytes(),name)
            self.assertTrue(resp.media_type.startswith('image/svg+xml' if name.endswith('.svg') else 'image/png'),name)

    @unittest.skipUnless((ROOT/'release/build_package.py').is_file(),'a package does not ship its build script')
    def test_package_carries_the_icon(self):
        text=(ROOT/'release/build_package.py').read_text(encoding='utf-8')
        for name in ICONS: self.assertIn(f"'static/{name}'",text)
