import zlib
import struct
import math
import os

W, H = 600, 800


class Canvas:
    def __init__(self, width=W, height=H, color=(0, 0, 0)):
        self.width, self.height = width, height
        self.pixels = bytearray(bytes(color) * (width * height))

    def set_pixel(self, x, y, color):
        x, y = int(x), int(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            self.pixels[i:i+3] = bytes(color[:3])

    def blend_pixel(self, x, y, color, alpha=0.5):
        x, y = int(x), int(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            a = max(0.0, min(1.0, alpha))
            for c in range(3):
                self.pixels[i+c] = int(self.pixels[i+c] * (1-a) + color[c] * a)

    def rect(self, x, y, w, h, color):
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(self.width, int(x+w)), min(self.height, int(y+h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color[:3]) * (x1-x0)
        for yy in range(y0, y1):
            i = (yy*self.width+x0)*3
            self.pixels[i:i+len(row)] = row

    def rounded_rect(self, x, y, w, h, r, color):
        x0, y0, x1, y1 = int(x), int(y), int(x+w), int(y+h)
        r = max(0, min(int(r), (x1-x0)//2, (y1-y0)//2))
        for yy in range(max(0,y0), min(self.height,y1)):
            for xx in range(max(0,x0), min(self.width,x1)):
                cx, cy = min(max(xx,x0+r),x1-r-1), min(max(yy,y0+r),y1-r-1)
                if (xx-cx)**2 + (yy-cy)**2 <= r*r:
                    self.set_pixel(xx, yy, color)

    def circle(self, cx, cy, r, color):
        cx, cy, r = int(cx), int(cy), max(0,int(r))
        for y in range(max(0,cy-r), min(self.height,cy+r+1)):
            dy = y-cy
            span = int(math.sqrt(max(0,r*r-dy*dy)))
            self.rect(cx-span, y, 2*span+1, 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = int(cx), int(cy), max(1,int(rx)), max(1,int(ry))
        for y in range(max(0,cy-ry), min(self.height,cy+ry+1)):
            span = int(rx*math.sqrt(max(0,1-((y-cy)/ry)**2)))
            self.rect(cx-span, y, 2*span+1, 1, color)

    def polygon(self, points, color):
        if len(points) < 3:
            return
        lo = max(0, int(min(p[1] for p in points)))
        hi = min(self.height-1, int(max(p[1] for p in points)))
        for y in range(lo, hi+1):
            scan, hits = y+0.5, []
            for i, (x1,y1) in enumerate(points):
                x2,y2 = points[(i+1) % len(points)]
                if (y1 <= scan < y2) or (y2 <= scan < y1):
                    hits.append(x1+(scan-y1)*(x2-x1)/(y2-y1))
            hits.sort()
            for i in range(0, len(hits)-1, 2):
                left, right = math.ceil(hits[i]), math.floor(hits[i+1])
                self.rect(left, y, right-left+1, 1, color)

    def line(self, x1, y1, x2, y2, color, thickness=1):
        x1,y1,x2,y2 = map(int,(x1,y1,x2,y2))
        steps = max(abs(x2-x1),abs(y2-y1),1)
        r = max(0,int(thickness)//2)
        for i in range(steps+1):
            t = i/steps
            self.circle(round(x1+(x2-x1)*t), round(y1+(y2-y1)*t), r, color)

    def gradient(self, top, bottom):
        for y in range(self.height):
            t = y/max(1,self.height-1)
            self.rect(0,y,self.width,1,tuple(round(a*(1-t)+b*t) for a,b in zip(top,bottom)))

    def crescent(self, cx, cy, r, color, cut_offset=None, cut_color=(0,0,0)):
        self.circle(cx,cy,r,color)
        dx,dy = cut_offset or (int(r*.48),-int(r*.18))
        self.circle(cx+dx,cy+dy,int(r*.91),cut_color)

    def sparkle(self, cx, cy, radius, color, thickness=1):
        q = int(radius*.55)
        self.line(cx,cy-radius,cx,cy+radius,color,thickness)
        self.line(cx-radius,cy,cx+radius,cy,color,thickness)
        self.line(cx-q,cy-q,cx+q,cy+q,color,1)
        self.line(cx-q,cy+q,cx+q,cy-q,color,1)

    def outline_rect(self, x, y, w, h, color, thickness=1):
        t = max(1,int(thickness))
        self.rect(x,y,w,t,color); self.rect(x,y+h-t,w,t,color)
        self.rect(x,y,t,h,color); self.rect(x+w-t,y,t,h,color)


# Each glyph is seven rows of five binary pixels.
_FONT_ROWS = """
A 01110 10001 10001 11111 10001 10001 10001
B 11110 10001 10001 11110 10001 10001 11110
C 01111 10000 10000 10000 10000 10000 01111
D 11110 10001 10001 10001 10001 10001 11110
E 11111 10000 10000 11110 10000 10000 11111
F 11111 10000 10000 11110 10000 10000 10000
G 01111 10000 10000 10111 10001 10001 01111
H 10001 10001 10001 11111 10001 10001 10001
I 11111 00100 00100 00100 00100 00100 11111
J 00111 00010 00010 00010 10010 10010 01100
K 10001 10010 10100 11000 10100 10010 10001
L 10000 10000 10000 10000 10000 10000 11111
M 10001 11011 10101 10101 10001 10001 10001
N 10001 11001 10101 10011 10001 10001 10001
O 01110 10001 10001 10001 10001 10001 01110
P 11110 10001 10001 11110 10000 10000 10000
Q 01110 10001 10001 10001 10101 10010 01101
R 11110 10001 10001 11110 10100 10010 10001
S 01111 10000 10000 01110 00001 00001 11110
T 11111 00100 00100 00100 00100 00100 00100
U 10001 10001 10001 10001 10001 10001 01110
V 10001 10001 10001 10001 10001 01010 00100
W 10001 10001 10001 10101 10101 10101 01010
X 10001 10001 01010 00100 01010 10001 10001
Y 10001 10001 01010 00100 00100 00100 00100
Z 11111 00001 00010 00100 01000 10000 11111
0 01110 10001 10011 10101 11001 10001 01110
1 00100 01100 00100 00100 00100 00100 01110
2 01110 10001 00001 00010 00100 01000 11111
3 11110 00001 00001 01110 00001 00001 11110
4 00010 00110 01010 10010 11111 00010 00010
5 11111 10000 10000 11110 00001 00001 11110
6 01110 10000 10000 11110 10001 10001 01110
7 11111 00001 00010 00100 01000 01000 01000
8 01110 10001 10001 01110 10001 10001 01110
9 01110 10001 10001 01111 00001 00001 01110
& 01100 10010 10100 01000 10101 10010 01101
' 00100 00100 00000 00000 00000 00000 00000
- 00000 00000 00000 11111 00000 00000 00000
. 00000 00000 00000 00000 00000 00110 00110
! 00100 00100 00100 00100 00100 00000 00100
"""
FONT = {parts[0]: tuple(parts[1:]) for line in _FONT_ROWS.strip().splitlines()
        if (parts := line.split())}


def text_width(s, scale=1, spacing=1):
    return max(0, len(s)*(5*scale+spacing)-spacing)


def text(canvas, x, y, s, scale=1, color=(255,255,255), spacing=1, bold=False):
    scale, cursor = max(1,int(scale)), int(x)
    for ch in s.upper():
        for gy,row in enumerate(FONT.get(ch, FONT[' '])):
            for gx,bit in enumerate(row):
                if bit == '1':
                    px = cursor+gx*scale
                    canvas.rect(px,y+gy*scale,scale,scale,color)
                    if bold:
                        canvas.rect(px+1,y+gy*scale,1,scale,color)
        cursor += 5*scale+spacing
    return max(0,cursor-int(x)-spacing)


def save_png(canvas, path):
    def chunk(kind, data):
        body = kind+data
        return struct.pack('>I',len(data))+body+struct.pack('>I',zlib.crc32(body)&0xffffffff)

    raw, stride = bytearray(), canvas.width*3
    for y in range(canvas.height):
        raw.append(0)
        start = y*stride
        raw.extend(canvas.pixels[start:start+stride])
    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR',struct.pack('>IIBBBBB',canvas.width,canvas.height,8,2,0,0,0)) +
           chunk(b'IDAT',zlib.compress(bytes(raw),9)) +
           chunk(b'IEND',b''))
    os.makedirs(os.path.dirname(path) or '.',exist_ok=True)
    with open(path,'wb') as f:
        f.write(png)


# PART2 DRAWING

FONT[' '] = ('00000',) * 7

NAVY = (12, 20, 48)
INK = (16, 25, 48)
CREAM = (255, 232, 174)
GOLD = (255, 190, 76)
TEAL = (48, 156, 150)
CORAL = (226, 98, 91)


def bottle(c, x, y, w, h, color, glow=True):
    x, y, w, h = int(x), int(y), int(w), int(h)
    if glow:
        c.ellipse(x+w//2, y+h//2, w, h//2, (51, 82, 91))
    c.rounded_rect(x+2, y+h//3, w-4, h-h//3, max(2,w//5), INK)
    c.rect(x+w//2-w//5, y+h//3, 2*w//5, h-h//3-2, color)
    c.rect(x+w//2-w//7, y+2, 2*w//7, h//3, color)
    c.rect(x+w//2-w//6, y, w//3, max(3,h//10), GOLD)
    c.line(x+w//3, y+h//2, x+w//3, y+h-5, (255,226,164), 1)


def plant(c, x, y, size, pot=(181,103,81)):
    c.polygon([(x-size//2,y),(x+size//2,y),(x+size//3,y+size//3),(x-size//3,y+size//3)], pot)
    for dx,dy,rx,ry in [(-12,-14,10,5),(0,-25,7,12),(13,-17,10,5),
                        (-5,-9,8,5),(8,-7,8,5)]:
        c.ellipse(x+dx*size//30,y+dy*size//30,rx*size//30,ry*size//30,(53,119,93))


def crate(c, x, y, w, h):
    c.rect(x,y,w,h,(137,83,62))
    c.outline_rect(x,y,w,h,INK,3)
    c.line(x,y+h//2,x+w,y+h//2,(208,143,91),3)
    c.line(x+w//3,y,x+w//3,y+h,(208,143,91),2)
    c.line(x+2*w//3,y,x+2*w//3,y+h,(208,143,91),2)


def lamp(c, x, y):
    c.line(x,y,x,y-142,INK,7)
    c.line(x-11,y-138,x+11,y-138,INK,5)
    c.rounded_rect(x-19,y-179,38,42,8,GOLD)
    c.rect(x-14,y-175,28,30,(255,225,142))
    c.polygon([(x-27,y-179),(x,y-195),(x+27,y-179)],INK)
    c.line(x-24,y-136,x+24,y-136,INK,3)


def draw():
    c = Canvas(W,H)
    c.gradient((29,37,105),(20,116,127))

    # Soft moonlight halos, placed behind the shop.
    c.ellipse(302,205,188,154,(42,70,119))
    c.ellipse(302,205,151,125,(61,91,133))

    # Fixed arithmetic gives a repeatable scatter of stars.
    for i in range(48):
        x = 27 + (i*137 + i*i*17) % 546
        y = 32 + (i*83 + i*i*11) % 323
        r = 2 + (i*7 % 3)
        c.circle(x,y,r,(213,225,211))
        if i % 6 == 0:
            c.sparkle(x,y,r+5,(255,216,133),1)

    # Crescent cutout uses the nearby sky colour.
    c.crescent(303,194,91,(255,207,91),(48,-17),(44,79,126))
    c.sparkle(251,152,12,(255,240,183),2)
    c.sparkle(347,228,9,(255,239,188),1)

    # Starry smoke and cork chimney.
    for x,y,r in [(405,175,13),(428,150,17),(452,128,12)]:
        c.circle(x,y,r,(225,178,116))
        c.sparkle(x,y,r//2+2,CREAM,1)
    c.rounded_rect(388,198,42,78,8,(176,117,78))
    c.outline_rect(388,198,42,78,INK,4)
    for yy in (218,239,260):
        c.line(392,yy,426,yy,(220,159,104),3)

    # Pavement and perspective seams.
    c.rect(0,660,600,140,(48,66,83))
    c.polygon([(0,660),(600,660),(600,681),(0,681)],(104,112,103))
    c.line(0,682,600,682,(213,178,119),3)
    for x in range(0,601,75):
        c.line(x,685,300+(x-300)//2,800,(80,96,103),2)
    for y in (710,744,781):
        c.line(0,y,600,y,(71,87,96),2)
    c.ellipse(300,692,224,20,(31,47,61))

    # String lights above the awning.
    c.line(69,268,531,268,INK,3)
    for i in range(13):
        x = 83+i*36
        y = 268 + (i%2)*6
        c.line(x,y,x,y+12,GOLD,2)
        c.circle(x,y+17,5,(255,220,124))

    # Bottle-shaped shop body: shoulders, neck, and broad lantern base.
    c.polygon([(150,337),(193,282),(407,282),(450,337),
               (450,659),(150,659)],TEAL)
    c.polygon([(150,337),(193,282),(300,282),(300,659),(150,659)],(65,177,163))
    c.polygon([(426,320),(450,337),(450,659),(426,659)],(34,117,126))
    c.outline_rect(150,337,300,322,INK,6)
    c.line(193,282,407,282,INK,6)
    c.line(150,337,193,282,INK,6)
    c.line(450,337,407,282,INK,6)

    # Coral roof and gold trim.
    c.polygon([(116,339),(188,258),(412,258),(484,339)],CORAL)
    c.polygon([(116,339),(188,258),(300,258),(300,339)],(239,119,102))
    c.outline_rect(116,332,368,15,INK,4)
    c.line(132,328,468,328,(255,197,113),5)
    for x in range(142,469,33):
        c.circle(x,341,4,GOLD)

    # Sign board with centred shop name and readable tagline.
    c.rounded_rect(154,354,292,150,10,NAVY)
    c.outline_rect(154,354,292,150,GOLD,5)
    title = "MOONLIGHT"
    text(c,300-text_width(title,6,1)//2,366,title,6,CREAM,1,True)
    sub = "BOTTLERY"
    text(c,300-text_width(sub,5,2)//2,416,sub,5,GOLD,2,True)
    tag1 = "BOTTLED MOONLIGHT"
    text(c,300-text_width(tag1,2,1)//2,458,tag1,2,(255,238,195),1)
    tag2 = "& STARLIGHT"
    text(c,300-text_width(tag2,2,1)//2,478,tag2,2,(255,238,195),1)

    # Window bays: warm glass, arched tops, frames, shelves, and glowing wares.
    for wx in (172,354):
        c.rect(wx,509,74,112,(255,196,105))
        c.ellipse(wx+37,509,37,34,(255,196,105))
        c.rect(wx,509,74,25,(255,196,105))
        c.ellipse(wx+37,515,29,26,(255,224,143))
        c.rect(wx+8,519,58,98,(255,224,143))
        c.outline_rect(wx,507,74,116,INK,5)
        c.line(wx+37,508,wx+37,620,INK,4)
        c.line(wx+2,563,wx+72,563,INK,4)
        c.line(wx+4,596,wx+70,596,(131,87,63),4)
        for j,col in enumerate([(78,174,157),(221,104,100),(113,117,203)]):
            bx=wx+11+j*19
            bottle(c,bx,532+(j%2)*2,15,29,col,False)
            if j==1:
                c.crescent(bx+8,548,6,CREAM,(3,-1),(255,224,143))
            else:
                c.sparkle(bx+8,548,5,CREAM,1)
            bottle(c,bx,574,15,20,[(221,104,100),(78,174,157),(221,155,74)][j],False)

    # Central coral arched door, with unmistakable address plaque.
    c.rect(251,537,98,122,(176,69,72))
    c.ellipse(300,537,49,42,(176,69,72))
    c.rect(257,539,86,117,(226,104,91))
    c.ellipse(300,540,43,36,(226,104,91))
    c.rect(257,540,86,116,(226,104,91))
    c.outline_rect(251,535,98,125,INK,6)
    c.line(300,540,300,657,(137,55,65),3)
    c.rounded_rect(269,558,62,24,5,NAVY)
    text(c,300-text_width("OPEN",2,1)//2,566,"OPEN",2,CREAM,1,True)
    c.circle(327,616,6,GOLD)
    c.crescent(327,616,4,INK,(2,0),GOLD)
    c.circle(300,523,30,GOLD)
    c.circle(300,523,25,NAVY)
    text(c,300-text_width('8',5,1)//2,506,'8',5,CREAM,1)
    c.rect(235,657,130,12,(221,159,94))
    c.rect(220,669,160,13,(183,124,85))
    c.outline_rect(220,669,160,13,INK,3)

    # Hanging crescent sign on a bracket at the shop's right edge.
    c.line(450,470,492,470,INK,4)
    c.line(492,470,492,492,INK,3)
    c.circle(492,514,23,GOLD)
    c.circle(492,514,20,NAVY)
    c.crescent(490,514,14,GOLD,(6,-3),NAVY)
    c.sparkle(503,502,5,CREAM,1)

    # Two exterior bottle crates and plants.
    crate(c,40,614,88,47)
    bottle(c,52,580,20,38,(92,180,167),True)
    bottle(c,82,586,20,32,(231,128,88),True)
    crate(c,472,614,88,47)
    bottle(c,486,582,20,36,(147,137,212),True)
    bottle(c,516,587,20,31,(91,183,156),True)
    plant(c,145,645,42)
    plant(c,455,645,42)

    # Street lamp and its pavement shadow.
    c.ellipse(83,685,54,10,(29,43,53))
    lamp(c,83,646)

    # Paving highlights and scattered tiny glints.
    for x,y in [(191,705),(406,724),(133,758),(518,777),(340,690)]:
        c.sparkle(x,y,5,(247,201,116),1)

    return c


def main():
    canvas = draw()
    try:
        save_png(canvas, "/output/entry.png")
    except OSError:
        save_png(canvas, "./output/entry.png")


if __name__ == "__main__":
    main()
