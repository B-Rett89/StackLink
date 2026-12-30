from pathlib import Path
import struct,zlib
def pack(fmt,*a):return struct.pack("<"+fmt,*a)
def chunk(name,buf):return struct.pack(">I",len(buf))+name+buf+struct.pack(">I",zlib.crc32(name+buf))
def color(x,y,n):
 a,b=(x+.5)*32/n,(y+.5)*32/n
 if b>=16:b-=14
 if 6<=a<26 and 6<=b<12:return (38,52,71,255)
 if 4<=a<28 and 4<=b<14:return (99,225,192,255)
 return (17,26,40,255)
def frame(n):
 pixels=[[color(x,y,n) for x in range(n)]for y in range(n)]
 data=b"".join(bytes([b,g,r,a]) for row in pixels[::-1] for r,g,b,a in row)+bytes(((n+31)//32)*4*n)
 if n==128:
  raw=b"".join(b"\0"+b"".join(map(bytes,row)) for row in pixels)
  Path("StackLink.png").write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b""))
 return pack("IIIHHIIIIII",40,n,2*n,1,32,0,len(data),0,0,0,0)+data
sizes=[16,20,24,32,40,48,64,96,128,256]
directory=pack("HHH",0,1,len(sizes))
data=b""
for n in sizes:
 d=frame(n)
 directory+=pack("BBBBHHII",n%256,n%256,0,0,1,32,len(d),6+16*len(sizes)+len(data))
 data+=d
Path("StackLink.ico").write_bytes(directory+data)
