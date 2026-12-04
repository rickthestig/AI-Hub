"""Checks for the images an owner gives the hub: its own logo and tab icon (hubstore/identity.py, hub 1.50.0).

PNG only, and only a plain one: every chunk's checksum must hold, the header must be valid and not interlaced, the image data must unpack to
exactly the size the header says (so a file cut short, padded or built to unpack into gigabytes is refused), and nothing may follow its end.
Only the chunks that say how the image looks are kept (KEEP); text, dates, EXIF and every other ancillary chunk are dropped, so nothing the
owner's editor wrote into the file is served to the world. An unknown critical chunk is refused. No imaging library: the portal draws the file
the owner picks (PNG, JPEG, WebP, GIF or SVG) onto a canvas and sends PNGs, so the hub never keeps an SVG or any other format.
Not a store area: identity.py imports it, store.py does not list it."""
import base64, binascii, struct, zlib

SIGNATURE=b'\x89PNG\r\n\x1a\n'
KEEP=frozenset({b'IHDR',b'PLTE',b'IDAT',b'IEND',b'tRNS',b'sRGB',b'gAMA',b'cHRM'})   # how it looks; every other chunk is dropped
_CHANNELS={0:1,2:3,3:1,4:2,6:4}   # colour type: samples per pixel
_DEPTHS={0:(1,2,4,8,16),2:(8,16),3:(1,2,4,8),4:(8,16),6:(8,16)}
MAX_CHUNKS=4096

def decode_base64(text,max_bytes,what):
 """The bytes of a base64 string (a data: URL's prefix is allowed), refusing anything over max_bytes before decoding it."""
 if not isinstance(text,str) or not text: raise ValueError(f'{what}: send the image as base64 text')
 if text.startswith('data:'):
  head,_,text=text.partition(',')
  if head.lower()!='data:image/png;base64': raise ValueError(f'{what} must be a PNG image')
 if len(text)>(max_bytes+2)//3*4+4: raise ValueError(f'{what} is larger than {max_bytes//1024} KB')
 try: return base64.b64decode(text,validate=True)
 except (binascii.Error,ValueError): raise ValueError(f'{what} is not valid base64') from None

def clean_png(data,what='The image',max_bytes=512*1024,min_side=16,max_side=1024):
 """(png, width, height): `data` with only the KEEP chunks, once it passes every check above. Raises ValueError with a message for the owner."""
 if not isinstance(data,(bytes,bytearray)): raise ValueError(f'{what} must be image bytes')
 data=bytes(data)
 if len(data)>max_bytes: raise ValueError(f'{what} is larger than {max_bytes//1024} KB')
 if data[:8]!=SIGNATURE: raise ValueError(f'{what} is not a PNG image')
 pos,out,header,idat,ended,count,palette,idat_closed=8,[SIGNATURE],None,[],False,0,False,False
 while pos<len(data):
  if ended: raise ValueError(f'{what} has data after its end')
  if pos+12>len(data): raise ValueError(f'{what} is cut short')
  size=struct.unpack('>I',data[pos:pos+4])[0]; kind=data[pos+4:pos+8]; end=pos+12+size
  if size>0x7fffffff or end>len(data): raise ValueError(f'{what} is cut short')
  body=data[pos+8:pos+8+size]
  if zlib.crc32(kind+body)&0xffffffff!=struct.unpack('>I',data[end-4:end])[0]: raise ValueError(f'{what} is damaged (a checksum does not match)')
  if not all(65<=b<=90 or 97<=b<=122 for b in kind): raise ValueError(f'{what} is not a valid PNG')
  count+=1
  if count>MAX_CHUNKS: raise ValueError(f'{what} has too many parts')
  if header is None and kind!=b'IHDR': raise ValueError(f'{what} does not start with a PNG header')
  if kind==b'IHDR':
   if header is not None or size!=13: raise ValueError(f'{what} has a broken PNG header')
   w,h,depth,ctype,comp,filt,inter=struct.unpack('>IIBBBBB',body)
   if ctype not in _DEPTHS or depth not in _DEPTHS[ctype] or comp or filt: raise ValueError(f'{what} has a broken PNG header')
   if inter: raise ValueError(f'{what} is an interlaced PNG; save it without interlacing (the portal converts images for you)')
   header=(w,h,depth,ctype)
  elif kind==b'IDAT':
   if idat_closed: raise ValueError(f'{what} is not a valid PNG (its image data is split up)')
   idat.append(body)
  elif kind==b'IEND': ended=True
  elif kind==b'PLTE': palette=True
  elif 65<=kind[0]<=90: raise ValueError(f'{what} has a PNG part this hub does not read ({kind.decode("ascii")})')
  if idat and kind!=b'IDAT': idat_closed=True
  if kind in KEEP: out.append(data[pos:end])
  pos=end
 if not ended: raise ValueError(f'{what} is cut short (no PNG end)')
 if not idat: raise ValueError(f'{what} has no image data')
 w,h,depth,ctype=header
 if ctype==3 and not palette: raise ValueError(f'{what} is missing its colour palette')
 if not (min_side<=w<=max_side and min_side<=h<=max_side): raise ValueError(f'{what} must be {min_side} to {max_side} pixels on each side (this one is {w} by {h})')
 row=(w*_CHANNELS[ctype]*depth+7)//8+1; want=row*h
 unpack=zlib.decompressobj()
 try: raw=unpack.decompress(b''.join(idat),want+1)
 except zlib.error: raise ValueError(f'{what} has damaged image data') from None
 if len(raw)!=want or not unpack.eof: raise ValueError(f'{what} has image data of the wrong size')
 if any(b>4 for b in raw[0::row]): raise ValueError(f'{what} has damaged image data')
 return b''.join(out),w,h
