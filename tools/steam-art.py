"""Optional build tool for the bundled original Steam tiles. Requires Pillow and Ubuntu fonts."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math

root = Path(__file__).resolve().parents[1] / 'assets/steam'
themes = [
    ('Kodi','MEDIA CENTER','#0b2148','#55d6fe'),
    ('VacuumTube','VIDEO STREAMING','#43112d','#ff8069'),
]
formats = {'cover':(600,900),'wide':(920,430),'hero':(1920,620),'logo':(850,200),'icon':(256,256)}

def draw_tile(name, label, dark, bright, layout):
    width,height=formats[layout]
    im=Image.new('RGBA',(width*2,height*2),(0,0,0,0) if layout=='logo' else dark)
    d=ImageDraw.Draw(im,'RGBA')
    def font(size,face='B'):
        return ImageFont.truetype('/usr/share/fonts/truetype/ubuntu/Ubuntu-'+face+'.ttf',int(size*2))
    def text(x,y,string,size,color,anchor='lm',face='B'):
        d.text((2*x,2*y),string,font=font(size,face),fill=color,anchor=anchor)
    def emblem(x,y,r):
        def point(a,b):return (round(2*(x+a*r)),round(2*(y+b*r)))
        def disk(radius,color):
            d.ellipse([point(-radius,-radius),point(radius,radius)],fill=color)
        disk(1,bright)
        if name=='VacuumTube':
            d.polygon([point(-.25,-.43),point(.48,0),point(-.25,.43)],fill=dark)
        elif name=='Kodi':
            for k in [-1,0,1]:
                d.line([point(.31*k-.14,.33),point(.31*k+.14,-.33)],fill=dark,width=int(r*.32))
    if layout=='logo':
        emblem(94,100,74)
        text(205,95,name,100,'white')
    elif layout=='icon':
        emblem(128,128,99)
    else:
        x,y,r={'cover':(300,370,137),'wide':(713,215,96),'hero':(1410,310,181)}[layout]
        for i in range(1,32):
            radius=r*(1.13+i*.151)
            cx=x+math.cos(.22*i)*r*i*.038
            cy=y+math.sin(.24*i)*r*i*.05
            d.ellipse([int(2*(cx-radius)),int(2*(cy-radius)),int(2*(cx+radius)),int(2*(cy+radius))],
                      outline=tuple((int(dark[k:k+2],16)*3+int(bright[k:k+2],16))//4 for k in (1,3,5)),width=3)
        if layout!='hero':
            mask=Image.new('L',im.size)
            pen=ImageDraw.Draw(mask)
            for i in range(1800 if layout=='cover' else 1150):
                alpha=min(255,max(0,int((i-990)*.65))) if layout=='cover' else min(255,max(0,int((1130-i)*.69)))
                pen.line((0,i,1200,i) if layout=='cover' else (i,0,i,860),alpha)
            im.paste(dark,(0,0,*im.size),mask)
        emblem(x,y,r)
        if layout!='hero':
            a,b=(50,720) if layout=='cover' else (48,206)
            text(a,b,name,78 if layout=='cover' else 72,'white')
            text(a,b+72,label,23,bright,face='M')
            text(a,56,'C O U C H K I T',19,bright,face='M')
    return im.resize((width,height),Image.Resampling.LANCZOS)

if __name__=='__main__':
    for theme in themes:
        folder=root/theme[0].replace(' ','')
        folder.mkdir(parents=True,exist_ok=True)
        for key in formats:
            art=draw_tile(*theme,key)
            if key!='logo':
                art=art.convert('RGB').quantize(128)
            art.save(folder/(key+'.png'),optimize=True)
