"""Уля, Бит, Люмен, Капля и Комета: те же детали, что у five и penguin (см. kin.py), только проработаны мельче.

Объём (тень снизу-справа и свет сверху-слева) считается из самой фигуры, см. _vol. Рисунки крупные и удобные для правки,
а до роста остальных их уменьшает _fit."""
import math
import re

from . import figure, kin

INK = "#2B1B22"
# общий край купола: парашют шириной 68 с краем на y = 0
DOME = "M-34 0C-37-15-20-30 0-30C20-30 37-15 34 0Q28-5 22.700 0Q17-5 11.300 0Q5.700-5 0 0Q-5.700-5-11.300 0Q-17-5-22.700 0Q-28-5-34 0Z"


def mix(a, b, share):
    return figure.mix(a[:7], b[:7], share)


def p(d, fill=None, line=None, wide=1.2):
    return {"path": d, **({"fill": fill} if fill else {}), **({"line": line, "wide": wide} if line else {})}


def o(x, y, a, b, fill, **more):
    return {"oval": [x, y, a, b], "fill": fill, **more}


def b(x, y, w, h, r, fill, **more):
    return {"box": [x, y, w, h, r], "fill": fill, **more}


def ln(d, col, w=1.2):
    return {"path": d, "line": col, "wide": w}


def dot(x, y, r, col):
    return o(x, y, r, r, col)


def V(shape, d=2.4, rim=True, sh=.17, hi=.26):
    """Объём: заливка, тонкий кант своего цвета, тень снизу-справа и свет сверху-слева."""
    q = kin.outline(shape)
    base = dict(shape)
    if rim:
        base.update(line=figure.mix(shape["fill"][:7], "#1A0A20", .38), wide=.75)
    out = [base]
    for part_, fill in ((q.subtracted(q.translated(-d, -d * 1.15)), "#3A0E3C%02X" % int(sh * 255)), (q.subtracted(q.translated(d * .75, d * .9)), "#FFFFFF%02X" % int(hi * 255))):
        if not part_.isEmpty():
            out.append({"path": figure.written(part_), "fill": fill})
    return out


def flat(draw):
    return [f for one in draw for f in (one if isinstance(one, list) else [one])]


def mir(d):
    return figure.mirror(d)


def star(x, y, r, col, k=.28):
    return p(f"M{x} {y-r}Q{x+r*k} {y-r*k} {x+r} {y}Q{x+r*k} {y+r*k} {x} {y+r}Q{x-r*k} {y+r*k} {x-r} {y}Q{x-r*k} {y-r*k} {x} {y-r}Z", col)


def part(pid, draw, role="extra", at=(0, -20), **more):
    return {"id": pid, "role": role, "at": list(at), "draw": flat(draw), **more}


def arms(road, col, at, hand=None, hr=3.2, w=6):
    """Две лапы: правая по пути, левая зеркалом."""
    out = []
    for side, turn, s in (("r", str, 1), ("l", mir, -1)):
        draw = [ln(turn(road), figure.mix(col, "#1A0A20", .38), w + 1.4), ln(turn(road), col, w)]
        if hand:
            draw += [dot(s * hand[0], hand[1], hr, col), dot(s * hand[0] - s * .8, hand[1] - 1, hr * .4, "#FFFFFF44")]
        out.append(part("arm" + side.upper(), draw, "arm", (s * at[0], at[1]), side=side, clean=True))
    return out


def eyes(y, dx=7.5, r=(3.1, 4.1), head="head", **more):
    return {"x": [-dx, dx], "y": y, "r": list(r), "ink": INK, "sweet": True, "in": head, **more}


def mouth(y, w=4.6, **more):
    return {"y": y, "w": w, "ink": INK, **more}


def cheeks(x, y, c="#FF7A86"):
    return {"x": x, "y": y, "ink": c}


def legs(x, h, wide, col, foot=None, size=3.3):
    return {"x": x, "h": h, "wide": wide, "ink": col, "foot": foot or col, "size": size}


def wave(lo, hi, n=1):
    """Туда и обратно n раз за круг."""
    return [[i / (n * 2), hi if i % 2 else lo] for i in range(n * 2 + 1)]


def act(name, parts=None, props=(), mood="happy", loop=2.6, look=None, icon=None):
    return {"name": name, "mood": mood, "loop": loop, "parts": parts or {}, "props": list(props), **({"look": look} if look else {}), **({"icon": icon} if icon else {})}


def prop(at, draw, **more):
    return {"at": list(at), "draw": flat(draw), **more}


def pop(a, z):
    """Предмет виден с мига a по миг z."""
    return [[0, 0], [max(0, a - .02), 0], [a, 1], [z, 1], [min(1, z + .04), 0], [1, 0]]


def hero(name, note, gait, parts, first, **more):
    return {"name": name, "note": note, "gait": gait, "parts": parts, "acts": [first], **more}


def uly():
    skin="#F2C6A0"; wall="#FFF1D6"; roof="#D9534F"; wood="#8B5A3C"
    house=part("shell",[V(o(-9,-22,20,19,"#C98A5A"),3),
        ln("M-9-22C-5-22-5-27-10-27C-17-27-17-16-8-15C2-14 6-25 0-33C-8-41-24-37-27-25", "#8E5636",2.2),
        ln("M-26-14L-22-12M-18-6L-16-9M2-6L1-9M10-18L7-19","#8E563688",1.4)],"body",(-9,-6),back=True)
    cottage=part("house",[V(b(-19,-48,17,14,2,wall),2), b(-14,-57,4,9,1,"#A8473F"), b(-15,-58,6,2.4,1,"#7E332E"),
        V(p("M-24-46L-10.5-58L3-46Q-10.5-50-24-46Z",roof),2), ln("M-19-48.5Q-10.5-52-2-48.5","#FFFFFF66",.9),
        o(-10.5,-52,1.8,1.8,"#FFE07A",line=wood,wide=.8),
        b(-16.5,-44,6,6,1.4,"#FFD56B",line=wood,wide=1), ln("M-13.500-44V-38M-16.500-41H-10.500",wood,.7),
        b(-8,-43,4.4,9,2.2,wood), dot(-4.8,-38,.6,"#FFD56B"), b(-17.5,-37.6,8,1.6,.8,wood), dot(-15.5,-38.4,1.4,"#FF7A86"), dot(-12,-38.6,1.4,"#FFC94D")],"extra",(-10,-40),**{"in":"shell"})
    smoke=part("smoke",[dot(-12,-61.5,1.8,"#FFFFFFAA")],"extra",(-12,-61),always={"y":[[0,0],[1,-3]],"x":[[0,0],[1,4]],"grow":[[0,.6],[1,1.5]],"show":[[0,1],[.7,.7],[1,0]],"loop":2.2},**{"in":"shell"})
    foot=part("body",[V(p("M-30-3C-26-9-12-8-2-9C4-10 6-18 8-24C14-22 22-20 24-12C27-4 22 0 14 0H-24C-29 0-32-1-30-3Z",skin),2.2),
        ln("M-24-3H16","#FFFFFF66",1), dot(-18,-4.5,1,"#D99C77"), dot(-10,-5,.8,"#D99C77"), dot(-4,-3.4,1,"#D99C77")],"body",(0,-4))
    head=part("head",[V(o(13,-27,13.5,12.5,skin),2.6)],"head",(12,-18))
    stalks=[]
    for n,(x,tx) in enumerate(((7,2),(19,25))):
        stalks.append(part(f"ant{n}",[ln(f"M{x}-37Q{x-1}-46 {tx}-49",mix(skin,"#1A0A20",.3),3.4),ln(f"M{x}-37Q{x-1}-46 {tx}-49",skin,2.2),V(o(tx,-50.5,3.2,3.2,"#FF9D7A"),1)],"extra",(x,-37),always={"turn":[[0,-5],[.5,6],[1,-5]],"loop":2.4+n*.5},**{"in":"head"}))
    mail=part("bag",[ln("M4-20Q14-12 25-18",wood,1.6),V(b(17,-15,11,9,2.5,"#4E86C6"),1.6),p("M17-13.500L22.500-9.500L28-13.500Z","#3A6AA6"),
        b(19,-19,7,5,.6,"#FFFFFF",line="#B9A58C",wide=.6),ln("M19-18.500L22.500-16L26-18.500","#D9534F",.7),dot(22.5,-9.6,1,"#FFD56B")],"extra",(18,-16),**{"in":"head"})
    a=act("Шлёт письмо",{"head":{"tall":[[0,1],[.3,.92],[.45,1.06],[.7,1]]}},[prop((24,-32),[b(19,-36,11,7.5,1,"#FFFFFF",line="#8E6B4A",wide=.8),ln("M19-35.500L24.500-31L30-35.500","#D9534F",.9)],x=[[0,-2],[.4,0],[1,14]],y=[[0,6],[.4,-4],[1,-30]],turn=[[0,0],[1,35]],show=pop(.3,.92))])
    return hero("Уля","Дом всегда с собой","glide",[house,cottage,smoke,foot,head,*stalks,mail],a,
        eyes=eyes(-28,5.6,(2.7,3.6))|{"x":[7.6,18.8]}, mouth=mouth(-21,4.4,x=13.2), cheeks=None)


def bit():
    skin="#FFB3C6"; gill="#FF5D8F"; dark="#3B3355"; neon="#5CF2D6"
    gills=[]
    for s in (1,-1):
        f=(lambda d:d) if s>0 else mir
        for n,(d,e) in enumerate((("M14-41Q24-52 29-54",(29,-54)),("M17-33Q28-37 34-36",(34,-36)),("M15-24Q26-22 30-17",(30,-17)))):
            fr=[ln(f(d),gill,4.2),ln(f(d),"#FF97B5",1.6)]+[dot(s*(e[0]-k*3.2),e[1]+k*(2.6 if n==0 else 1.2 if n==1 else -.8)+2.6,1.5,gill) for k in range(3)]+[dot(s*e[0],e[1],2.4,gill)]
            gills.append(part(f"g{n}{s}",fr,"extra",(s*15,-33),back=True,always={"turn":[[0,-6*s],[.5,7*s],[1,-6*s]],"loop":1.6+n*.25},**{"in":"head"}))
    tail=part("tail",[V(p("M-6-6C-20-2-32-8-33-22C-26-20-22-16-17-15C-13-14-9-13-5-12Z","#F892AE"),2),ln("M-30-19Q-22-9-8-8","#FFD6E2",1.2)],"tail",(-6,-8),back=True)
    body=part("body",[V(p("M0-25C8-25 12-18 12.500-11C13-4 8-2 0-2C-8-2-13-4-12.500-11C-12-18-8-25 0-25Z",dark),2),
        o(0,-12,6.6,6,"#4C4370"), ln("M-4-12Q-2-17 0-12T4-12",neon,1.3), dot(-6.5,-5.5,.9,neon), dot(6.5,-5.5,.9,"#FF5D8F"), ln("M-7-22Q0-18 7-22","#FFFFFF44",.8)],"body",(0,-4))
    head=part("head",[V(p("M0-49C13-49 21-42 21-33C21-23 12-17 0-17C-12-17-21-23-21-33C-21-42-13-49 0-49Z",skin),2.8),
        dot(-7,-45,1.3,"#FF86A6"),dot(-3,-46.4,.8,"#FF86A6"),dot(6,-45.4,1,"#FF86A6"),
        p("M-2.500-49Q0-55 4-53Q1-52 1.500-48.800Z",gill)],"head",(0,-19))
    phones=part("phones",[ln("M-20-35C-22-52 22-52 20-35",dark,4.4),ln("M-16-44Q0-53 16-44",neon,1.1),
        V(b(-26,-39,9,14,4,dark),1.6),V(b(17,-39,9,14,4,dark),1.6),o(-22,-32,2.6,4.2,neon),o(22,-32,2.6,4.2,neon),dot(-22,-32,1.4,dark),dot(22,-32,1.4,dark)],"extra",(0,-34),clean=True,**{"in":"head"})
    note=part("noteq",[o(26,-52,2.4,1.9,neon),ln("M28.200-52V-61L33-59",neon,1.4)],"extra",(28,-55),always={"y":[[0,2],[.5,-3],[1,2]],"turn":[[0,-10],[.5,10],[1,-10]],"loop":1.4})
    deck=prop((0,0),[V(b(-22,-14,44,11,3,"#57507A"),2),o(-12,-8.6,7,3.2,"#211C33"),o(12,-8.6,7,3.2,"#211C33"),dot(-12,-8.6,1.4,"#FF5D8F"),dot(12,-8.6,1.4,neon),
        b(-2.6,-12,1.6,6,.6,"#FFD56B"),b(1,-10,1.6,4,.6,"#FFFFFF")],show=pop(.05,.95))
    bars=[prop((x,-58),[b(x-1.6,-66,3.2,8,1.4,c)],tall=[[0,.3],[.25,1],[.5,.4],[.75,.9],[1,.3]],show=pop(.1,.9),loop=.5+i*.11) for i,(x,c) in enumerate(((-30,neon),(-24,"#FF5D8F"),(30,"#FFD56B"),(36,neon)))]
    a=act("Крутит пластинки",{"hero":{"y":wave(0,-3,4)},"armR":{"turn":wave(-20,25,4)},"armL":{"turn":wave(20,-25,4)},"head":{"turn":wave(-6,6,2)}},[deck,*bars],"happy",3.2)
    return hero("Бит","Живёт на 128 BPM","waddle",[tail,body,*arms("M9-19C13-17 15-14 15-11",skin,(9,-18),(15,-10),3.1,5),*gills,head,phones,note],a,
        eyes=eyes(-32,9,(3.2,4.3)), mouth=mouth(-24,6), cheeks=cheeks(14.5,-26,"#FF5D8F"), legs=legs(6,5,5.6,"#F892AE"))


def lumen():
    bell="#8F7BFF"; glow="#9EF6FF"; pink="#FF9BE0"
    tent=[]
    for i,(x,c,ln_) in enumerate(((-15,pink,"M-15-24C-22-16-10-12-18-3"),(-8,glow,"M-8-23C-3-15-13-11-7-1"),(0,"#C9B8FF","M0-23C6-16-5-10 2 1"),(8,glow,"M8-23C3-15 13-11 7-1"),(15,pink,"M15-24C22-16 10-12 18-3"))):
        end=ln_.split()[-1]
        ex,ey=(float(v) for v in (ln_[-6:].replace("-"," -").split()[-2:]))
        tent.append(part(f"t{i}",[ln(ln_,c+"66",5),ln(ln_,c,2.2),dot(ex,ey,2.4,c),dot(ex,ey,1,"#FFFFFF")],"extra",(x,-24),back=True,always={"turn":[[0,-9 if i%2 else 9],[.5,9 if i%2 else -9],[1,-9 if i%2 else 9]],"loop":2+i*.17}))
    frill=part("frill",[V(p("M-23-27Q-19-19-14-25Q-9.500-18-4.500-24.500Q0-18 4.500-24.500Q9.500-18 14-25Q19-19 23-27Q0-33-23-27Z","#B9A6FF"),1.2,False)],"extra",(0,-27))
    belle=part("head",[V(p("M0-61C16-61 25-48 24-33C24-28 21-26 18-27C6-30-6-30-18-27C-21-26-24-28-24-33C-25-48-16-61 0-61Z",bell),3.4,hi=.3),
        ln("M-17-48C-13-55-7-57.500-2-58","#FFFFFFCC",2.2), dot(-18.5,-43,1.2,"#FFFFFFCC"),
        star(-10,-51,3.4,glow), star(9,-54,2.4,"#FFF3A6"), star(16,-45,3,pink), dot(2,-48,.9,"#FFFFFF"), dot(-17,-37,.8,"#FFFFFF"), dot(19,-35,.8,glow), dot(4,-57,.7,"#FFFFFF"),
        ln("M-10-51L2-48L9-54L16-45","#FFFFFF55",.6)],"head",(0,-30))
    orbs=[part(f"orb{i}",[dot(x,y,3.4,c+"44"),dot(x,y,1.6,c)],"extra",(x,y),always={"y":[[0,0],[.5,-5],[1,0]],"x":[[0,-2],[.5,2],[1,-2]],"loop":2.6+i*.6}) for i,(x,y,c) in enumerate(((-31,-48,"#FFF3A6"),(32,-30,"#9EF6FF"),(29,-57,"#FF9BE0")))]
    rings=[prop((0,-40),[{"oval":[0,-40,27,25],"line":c,"wide":1.6}],grow=[[0,.4],[a,.4],[min(1,a+.4),1.55],[1,1.55]],show=[[0,0],[a,0],[a+.05,1],[min(1,a+.4),0],[1,0]]) for a,c in ((.05,glow),(.25,pink),(.45,"#FFF3A6"))]
    a=act("Зажигает созвездия",{"hero":{"y":[[0,0],[.5,-9],[1,0]]},"head":{"tall":[[0,1],[.2,.88],[.45,1.1],[1,1]]}},rings,"wow",2.8)
    return hero("Люмен","Светится, когда рад","glide",[*tent,frill,belle,*orbs],a,
        eyes=eyes(-38,9,(3.2,4.4)), mouth=mouth(-31.5,4.6), cheeks=cheeks(16,-33,"#FF6FCF"))


def kaplya():
    water="#59C3F0"; fish="#FF9A3C"; brass="#E3AE54"; suit="#3E5C76"
    base=part("body",[V(b(-12,-20,24,16,7,suit),2.2),ln("M-8-14Q0-10 8-14","#86A8C4",1),o(0,-9,3.2,3.2,brass),dot(0,-9,1.2,"#B8862A")],"body",(0,-4))
    # рыбка смотрит по ходу, то есть вправо: лицо на +x, хвост и баллон за спиной на -x
    tank=part("tank",[V(b(-19,-30,9,17,4.5,"#FF6B5E"),1.4),b(-17,-33,5,3,1,brass),ln(mir("M14-31C24-36 28-30 22-26"),"#2C3E50",1.8)],"extra",(-14,-20),back=True)
    bowl=part("head",[{"oval":[0,-42,23,22],"fill":"#8FE0FF40","line":"#CFF2FF","wide":1.5},
        p("M-22.500-46Q-16-50-10-46T2-46T14-46T22.500-46C24-30 13-20 0-20C-13-20-24-30-22.500-46Z","#59C3F066"),
        ln("M-22-46Q-16-50-10-46T2-46T14-46T22-46","#E8FBFF",1.2),
        p("M-17-24Q-12-32-10-23Q-6-30-3-22Z","#4FB56A"),o(8,-22.5,4,2,"#E8C38A"),o(13,-24,3,2,"#B98CD8")],"head",(0,-26))
    swim=part("fish",[V(p(mir("M11-39C18-45 21-48 22-44C20-40 20-37 22-32C21-29 17-33 11-35Z"),"#FF7A2E"),1),
        V(o(2,-37,14.5,12,fish),2.2),p(mir("M-6-48C-2-56 8-55 8-47Q1-50-6-48Z"),"#FF7A2E"),o(2,-31,9,5,"#FFD9A8"),
        ln(mir("M6-42Q9-39 6-36M9-41Q12-38 9-35"),"#E06A1E",.8),ln(mir("M-4-47Q-1-45 2-47"),"#FFFFFF66",.9)],"extra",(0,-37),**{"in":"head"},always={"y":[[0,0],[.5,-2.4],[1,0]],"x":[[0,-.8],[.5,.8],[1,-.8]],"loop":2.4})
    fin=part("fin",[V(p(mir("M-11-32C-18-33-19-26-15-24C-11-25-9-28-8-31Z"),"#FF7A2E"),.8)],"extra",(10,-31),**{"in":"fish"},clean=True,always={"turn":[[0,-12],[.5,16],[1,-12]],"loop":.9})
    glass=part("glass",[ln("M-19-52C-15-60-8-63-2-63.500","#FFFFFFDD",2.6),ln("M-20.500-44V-40","#FFFFFFDD",2.2),ln("M19-32Q17-27 13-24","#FFFFFF99",1.6)],"extra",(0,-42),clean=True,**{"in":"head"})
    collar=part("collar",[V(b(-13,-22.5,26,5,2.5,brass),1.2),dot(-8,-20,.9,"#8A5E1E"),dot(0,-20,.9,"#8A5E1E"),dot(8,-20,.9,"#8A5E1E")],"extra",(0,-20),clean=True)
    bubbles=[part(f"bub{i}",[{"oval":[x,-40,r,r],"fill":"#FFFFFF33","line":"#FFFFFF","wide":.7}],"extra",(x,-40),**{"in":"head"},clean=True,always={"y":[[0,6],[1,-18]],"x":[[0,0],[.5,2],[1,0]],"show":[[0,0],[.15,1],[.85,1],[1,0]],"loop":2+i*.7,"even":True}) for i,(x,r) in enumerate(((-13,1.8),(13,1.3),(-8,1)))]
    hearts=[prop((x,-70),[p(f"M{x} {-68}C{x-6} {-72} {x-4} {-77} {x} {-73}C{x+4} {-77} {x+6} {-72} {x} {-68}Z","#FF7FA8")],y=[[0,10],[1,-6]],show=pop(.15+i*.18,.6+i*.12),grow=[[0,.6],[1,1.2]]) for i,x in enumerate((-20,6,24))]
    a=act("Пускает пузыри",{"fish":{"x":[[0,0],[.3,-6],[.7,6],[1,0]],"wide":[[0,1],[.48,1],[.5,-1],[.98,-1],[1,1]]}},hearts+[prop((0,-45),[{"oval":[x,-45,r,r],"line":"#DFF6FF","wide":1} for x,r in ((-30,3),(-34,2),(30,3.6),(33,1.8))],y=[[0,12],[1,-22]],show=pop(.1,.9),even=True)],"happy",3.4)
    ey=eyes(-39,5.6,(3,3.8),head="fish"); ey["x"]=[-2.8,8.4]
    return hero("Капля","Рыбка, которая вышла погулять","waddle",[tank,base,*arms("M10-17C16-17 18-13 18-10",suit,(10,-17),(18,-10),3.4,4.8),bowl,swim,fin,*bubbles,collar,glass],a,
        eyes=ey, mouth=mouth(-32,4.6,x=2.8), cheeks=None, legs=legs(6,6,5.4,"#2C3E50",brass,4))


def kometa():
    fe="#6A5ACD"; belly="#E9DEFF"; hatc="#27306B"; gold="#FFD24D"
    cape=part("tail",[V(p("M-6-12L-21-5L-14-5L-16-1L-7-5L-5-2L0-10Z","#4F429E"),1.2)],"tail",(-6,-7),back=True)
    body=part("body",[V(p("M0-44C15-44 21-33 20-20C19-7 11-3 0-3C-11-3-19-7-20-20C-21-33-15-44 0-44Z",fe),3.6),o(0,-13,11.5,9.6,belly)]+
        [ln(f"M{x-2.6} {y}Q{x} {y+3} {x+2.6} {y}","#A995E0",1) for x,y in ((-6,-17),(0,-17),(6,-17),(-3,-12.5),(3,-12.5),(-6,-8),(0,-8),(6,-8))],"body",(0,-4))
    disc=part("head",[V(o(-8,-31,10.4,10.4,belly),1.6),V(o(8,-31,10.4,10.4,belly),1.6)],"head",(0,-24))
    beak=part("beak",[V(p("M-3.400-27C-1-28.600 1-28.600 3.400-27C2.200-23.500 .800-21.800 0-21.800C-.800-21.800-2.200-23.500-3.400-27Z","#FF9A3C"),.7)],"head",(0,-25),clean=True,**{"in":"head"})
    specs=part("specs",[{"oval":[-8,-31,7.4,7.4],"line":gold,"wide":1.2},{"oval":[8,-31,7.4,7.4],"line":gold,"wide":1.2},ln("M-.800-32Q0-33.500 .800-32M-15.400-32L-19-34M15.400-32L19-34",gold,1.2)],"head",(0,-31),clean=True,**{"in":"head"})
    tufts=[part(f"tuft{s}",[V(p((lambda d:d if s>0 else mir(d))("M8-41C13-46 19-51 25-51C22-47 22-42 18-37Z"),fe),1.2)],"head",(s*13,-40),back=True,**{"in":"head"}) for s in (1,-1)]
    hat=part("hat",[V(p("M-15-41C-7-47-2-60 3-70C5-73 9-73 14-69C9-70 7-68 8-64C9-55 11-47 15-41Q0-47-15-41Z",hatc),2.4),V(p("M-19-40Q0-50 19-40Q10-37 0-42Q-10-37-19-40Z",hatc),1),ln("M-13-42.500Q0-48.500 13-42.500",gold,1.6),star(-2,-52,3.6,gold),star(5,-60,2.2,"#FFFFFF"),dot(5,-48,1,gold),dot(-6,-46.6,.8,"#FFFFFF"),V(o(14.5,-68.5,2.6,2.6,gold),.6)],"extra",(0,-44),**{"in":"head"},always={"turn":[[0,-2],[.5,2.4],[1,-2]],"loop":3})
    wingz=arms("M17-27C25-24 27-15 22-9",mix(fe,"#000000",.12),(16,-27),None,3,8)
    scope=part("scope",[ln("M27-9L22 1M27-9L33 1M27-9V1","#8B5A3C",1.6),V(p("M19-13L37-27L41-21L23-8Z","#C88A3A"),1.2),ln("M25-17.500L29-12M32-23L36-17.500",gold,1.6),o(39.4,-24.4,2.4,3.6,"#BFE6FF")],"extra",(27,-9),clean=True)
    comet=prop((0,-60),[ln("M36-66Q48-72 60-70","#FFF3A655",4),ln("M36-66Q44-70 52-69","#FFF3A6AA",2),star(36,-66,4.6,"#FFFFFF",.3)],x=[[0,8],[1,-92]],y=[[0,-6],[1,12]],show=pop(.12,.62),even=True)
    constel=prop((0,-60),[ln("M-36-56L-28-68L-17-63L-24-52Z","#FFFFFF66",.7),star(-36,-56,2.8,gold),star(-28,-68,3.4,"#FFFFFF"),star(-17,-63,2.4,gold),star(-24,-52,2,"#FFFFFF"),star(30,-48,2.4,gold),star(36,-40,1.8,"#FFFFFF")],show=[[0,0],[.45,0],[.6,1],[.72,.4],[.84,1],[1,0]])
    a=act("Ловит комету",{"head":{"turn":[[0,7],[.35,0],[.62,-9],[.85,0],[1,7]]},"hero":{"y":[[0,0],[.6,0],[.7,-6],[.8,0]]}},[comet,constel],"wow",3.4)
    return hero("Комета","Знает все звёзды по именам","hop",[cape,tufts[0],tufts[1],body,*wingz,disc,beak,specs,hat,scope],a,
        eyes=eyes(-31,8,(3.6,4.6)), mouth=None, cheeks=cheeks(14.5,-23), legs=legs(7,4,4,"#FF9A3C",size=3.8))


def sparks(points, show, col="#FFF3A6", size=3):
    return prop((0, -30), [star(x, y, size, col) for x, y in points], show=show)


def zz(x, y, col="#D9CCFF"):
    return [prop((x, y), [ln(f"M{x} {y-3}L{x+6} {y-3}L{x} {y+4}L{x+6} {y+4}", col, 1.6)], x=[[0, -2], [1, 10]], y=[[0, 6], [1, -14]], grow=[[0, .5], [1, 1.3]],
                 show=pop(.1 + i * .28, .3 + i * .28)) for i in range(3)]


def bubbles(x, y, n=4, col="#DFF6FF"):
    return [prop((x + (i % 2) * 6, y), [{"oval": [x + (i % 2) * 6, y, 2 + i % 3, 2 + i % 3], "line": col, "wide": 1}], y=[[0, 4], [1, -26]], x=[[0, 0], [.5, 4 if i % 2 else -4], [1, 0]],
                 show=pop(.08 + i * .16, .4 + i * .14)) for i in range(n)]


def notes(spots, col):
    return [prop((x, y), [o(x, y, 2.4, 1.9, col), ln(f"M{x+2.2} {y}L{x+2.2} {y-9}L{x+7} {y-7}", col, 1.4)], y=[[0, 6], [1, -12]], turn=[[0, -12], [.5, 12], [1, -12]],
                 show=pop(.08 + i * .18, .5 + i * .16)) for i, (x, y) in enumerate(spots)]


def ulya():
    d = uly()
    d.update(gait="step", colors={"main": "#F2C6A0", "shell": "#C98A5A", "light": "#FFF1D6", "roof": "#D9534F", "ink": INK}, cheeks=cheeks(9, -22.5))
    leaf = [V(p("M19-20C25-27 33-25 34-18C28-14 22-15 19-20Z", "#6FCF5F"), 1), ln("M19-20Q27-20 34-18", "#3F8A3A", .7)]
    hide = [[0, 1], [.14, 1], [.3, .05], [.68, .05], [.84, 1], [1, 1]]
    back = [[0, 0], [.14, 0], [.3, -20], [.68, -20], [.84, 0], [1, 0]]
    d["acts"] += [
        act("Прячется в домик", {"head": {"grow": hide, "x": back}, "body": {"wide": [[0, 1], [.14, 1], [.3, .72], [.68, .72], [.84, 1], [1, 1]]}},
            [prop((-13, -41), [b(-16.5, -44, 6, 6, 1.4, "#FFF6B0"), dot(-13.5, -41, 7, "#FFE07A55")], show=pop(.34, .66)), *zz(-4, -58)], "shut", 4,
            icon="M4 20V11l8-7l8 7v9zM10 20v-6h4v6"),
        act("Топит печку", {"hero": {"tall": [[0, 1], [.25, .95], [.5, 1.05], [.75, .97], [1, 1]]}},
            [prop((-12, -61), [dot(-12, -62, 3.4, "#FFFFFFCC"), dot(-10, -64, 2.6, "#FFFFFFAA")], y=[[0, 2], [1, -13]], x=[[0, 0], [1, 9 + i * 3]], grow=[[0, .6], [1, 1.9]],
                  show=pop(.06 + i * .24, .34 + i * .24)) for i in range(3)] + [prop((-13, -41), [dot(-13.5, -41, 6, "#FFD36A66")], grow=wave(.7, 1.3, 3))], "happy", 3,
            icon="M5 20V10l7-6l7 6v10zM15 6V3h3v6M9 20c-1-4 3-4 3-8c3 3 4 6 2 8"),
        act("Жуёт листик", {"head": {"tall": [[0, 1], [.2, .93], [.3, 1.02], [.4, .93], [.5, 1.02], [.6, .93], [.7, 1.02], [1, 1]]}},
            [prop((27, -19), leaf, grow=[[0, 1], [.2, 1], [.45, .72], [.65, .44], [.78, 0], [1, 0]], x=[[0, 6], [.15, 0], [1, 0]]),
             sparks([(32, -34), (38, -24)], pop(.8, .94), size=2.6)], "happy", 3, icon="M5 19c0-9 6-14 15-14c0 9-5 15-15 14zM5 19l9-9"),
        act("Гонит во весь дух", {"hero": {"x": [[0, 0], [.15, -5], [.5, 7], [.8, 6], [1, 0]], "turn": [[0, 0], [.15, -4], [.3, 6], [.8, 5], [1, 0]]},
                                  "ant0": {"turn": [[0, 0], [.3, -34], [.8, -34], [1, 0]]}, "ant1": {"turn": [[0, 0], [.3, -34], [.8, -34], [1, 0]]}},
            [prop((-30, -20), [ln(f"M-40 {y}L-30 {y}", "#FFFFFFBB", 1.6) for y in (-30, -20, -10)], x=wave(2, -6, 5), show=pop(.2, .82))], "wow", 2.4,
            icon="M3 8h8M3 12h11M3 16h8M15 6l6 6l-6 6")]
    leafy = "#6FCF5F"
    d["parachute"] = {"colors": [leafy, "#A8E67A", "#3F8A3A"], "draw": [p(DOME, leafy), p("M-34 0C-37-15-20-30 0-30L0 0Q-5.700-5-11.300 0Q-17-5-22.700 0Q-28-5-34 0Z", "#86D96A"),
                                                                      ln("M0-30L0-1M0-22Q-12-19-24-8M0-22Q12-19 24-8M0-12Q-6-10-12-3M0-12Q6-10 12-3", "#3F8A3A", 1.4)]}
    return d


def beat():
    d = bit()
    neon, pink, dark = "#5CF2D6", "#FF5D8F", "#3B3355"
    d["colors"] = {"main": "#FFB3C6", "gill": pink, "neon": neon, "dark": dark, "ink": INK}
    disc = [V(o(0, -9, 15, 5, "#211C33"), 1.6), o(0, -9, 6, 2, pink), o(0, -9, 1.6, .7, "#FFFFFF")]
    d["acts"] += [
        act("Танцует", {"hero": {"y": wave(0, -7, 3), "turn": [[0, 0], [.17, -10], [.5, 10], [.83, -10], [1, 0]]}, "armR": {"turn": wave(-70, -130, 3)}, "armL": {"turn": wave(130, 70, 3)}},
            notes([(-34, -44), (28, -52), (-24, -60), (34, -34)], neon), "happy", 2.8, icon="M9 18V6l10-2v12M9 18a3 2.4 0 1 1-.1 0M19 16a3 2.4 0 1 1-.1 0"),
        act("Пускает пузыри", {"head": {"y": [[0, 0], [.2, -1.6], [.4, 0], [.6, -1.6], [.8, 0]]}}, bubbles(20, -30, 5), "calm", 3.2, icon="M8 16a4 4 0 1 0 .1 0M16 9a3 3 0 1 0 .1 0M11 5a1.6 1.6 0 1 0 .1 0"),
        act("Выдаёт дроп", {"hero": {"tall": [[0, 1], [.34, .76], [.44, 1.14], [.6, 1], [1, 1]], "y": [[0, 0], [.34, 0], [.5, -16], [.66, 0], [1, 0]]},
                            "armR": {"turn": [[0, 0], [.34, 20], [.5, -140], [.75, -140], [1, 0]]}, "armL": {"turn": [[0, 0], [.34, -20], [.5, 140], [.75, 140], [1, 0]]}},
            [prop((0, -20), [{"oval": [0, -20, 24, 20], "line": c, "wide": 2}], grow=[[0, .3], [a, .3], [a + .24, 1.6], [1, 1.6]], show=[[0, 0], [a, 0], [a + .04, 1], [a + .24, 0], [1, 0]])
             for a, c in ((.46, neon), (.56, pink), (.66, "#FFD56B"))] + [sparks([(-36, -44), (36, -48), (-30, -12), (33, -10)], pop(.5, .8), size=4)], "wow", 2.4,
            icon="M13 2L5 13h5l-2 9l10-13h-6z"),
        act("Дремлет под лоу-фай", {"head": {"turn": [[0, 0], [.3, 9], [.7, 9], [1, 0]], "y": [[0, 0], [.3, 3], [.7, 3], [1, 0]]}},
            [prop((0, -9), disc, turn=[[0, 0], [.25, 4], [.5, 0], [.75, -4], [1, 0]], show=pop(.06, .94)), *zz(20, -52)], "sleepy", 4,
            icon="M12 4a8 8 0 1 0 8 8a6 6 0 0 1-8-8zM15 4h5l-5 5h5")]
    d["parachute"] = {"colors": [dark, pink, neon], "draw": [p(DOME, dark), ln("M-27-3Q-27-24 0-24Q27-24 27-3", "#6A5F99", 1.2), ln("M-20-3Q-20-18 0-18Q20-18 20-3", "#6A5F99", 1.2),
                                                             p("M-11-1C-11-14 11-14 11-1Q5.700-5 0 0Q-5.700-5-11-1Z", pink), dot(0, -5, 1.8, "#FFFFFF"), ln("M-25-16Q-17-26-6-28", neon, 2.2)]}
    return d


def lumi():
    d = lumen()
    glow, pink, gold = "#9EF6FF", "#FF9BE0", "#FFF3A6"
    d["colors"] = {"main": "#8F7BFF", "frill": "#B9A6FF", "glow": glow, "pink": pink, "ink": INK}
    bolt = lambda x, y, s: p(f"M{x} {y}L{x+5*s} {y+9}L{x+1*s} {y+9}L{x+6*s} {y+20}L{x-4*s} {y+7}L{x} {y+7}L{x-4*s} {y}Z", gold, "#FFB020", .7)
    d["acts"] += [
        act("Бьёт искрой", {"hero": {"x": [[0, 0], [.2, 0], [.25, -2], [.3, 2], [.35, -2], [.4, 2], [.45, -2], [.5, 2], [.55, -2], [.6, 0], [1, 0]], "grow": [[0, 1], [.2, .9], [.3, 1.08], [.6, 1], [1, 1]]}},
            [prop((-30, -40), [bolt(-30, -50, -1)], show=[[0, 0], [.2, 1], [.3, 0], [.36, 1], [.46, 0], [.52, 1], [.62, 0], [1, 0]]),
             prop((30, -40), [bolt(30, -44, 1)], show=[[0, 0], [.28, 1], [.38, 0], [.44, 1], [.54, 0], [.6, 1], [.7, 0], [1, 0]])], "wow", 2.2, icon="M13 2L5 13h5l-2 9l10-13h-6z"),
        act("Светит ночником", {"hero": {"y": [[0, 0], [.5, -3], [1, 0]]}},
            [prop((0, -40), [o(0, -40, 34, 30, "#FFD98A2E"), o(0, -40, 29, 25, "#FFE7A833")], back=True, grow=wave(.85, 1.15, 2)),
             *[prop((x, y), [star(x, y, 3.2, gold)], y=[[0, 4], [1, -8]], show=pop(.1 + i * .16, .5 + i * .14)) for i, (x, y) in enumerate(((-36, -36), (34, -48), (-28, -60), (38, -22)))]], "sleepy", 4,
            icon="M8 20h8M10 20v-4M14 20v-4M6 16c0-7 3-11 6-11s6 4 6 11zM3 8l2 1M21 8l-2 1"),
        act("Плывёт вверх", {"hero": {"y": [[0, 0], [.14, 2], [.3, -10], [.45, -8], [.6, -16], [1, 0]], "tall": [[0, 1], [.14, .84], [.3, 1.1], [.45, .86], [.6, 1.1], [1, 1]],
                                     "wide": [[0, 1], [.14, 1.12], [.3, .92], [.45, 1.1], [.6, .92], [1, 1]]}},
            bubbles(-32, -12, 4) + bubbles(28, -16, 3), "happy", 3, icon="M12 20V5M6 11l6-6l6 6M5 20a1.4 1.4 0 1 0 .1 0M19 17a1.4 1.4 0 1 0 .1 0"),
        act("Ловит звезду", {"head": {"tall": [[0, 1], [.45, 1], [.52, .86], [.64, 1.08], [.75, 1]]}},
            [prop((0, -66), [star(0, -66, 7, gold), star(0, -66, 3, "#FFFFFF")], x=[[0, 34], [.45, 0], [1, 0]], y=[[0, -16], [.45, 2], [.6, -2], [1, -2]], turn=[[0, 0], [.45, 260], [1, 360]], show=pop(.04, .86)),
             sparks([(-22, -62), (22, -60), (-30, -44), (30, -46)], pop(.5, .82))], "happy", 3, look=[0, -2],
            icon="M12 3l2.6 5.8l6.4.7l-4.8 4.3l1.4 6.2l-5.6-3.3l-5.6 3.3l1.4-6.2L3 9.500l6.4-.7z")]
    d["parachute"] = {"colors": ["#8F7BFF", glow, pink], "draw": [p(DOME, "#8F7BFFDD"), p("M-34 0C-28-6-22-4-22.700 0Q-28-5-34 0ZM34 0C28-6 22-4 22.700 0Q28-5 34 0Z", "#B9A6FF"),
                                                                 ln("M-25-13C-20-23-12-27-4-27.500", "#FFFFFFCC", 2), star(-10, -13, 4, glow), star(9, -19, 3, gold), star(19, -9, 3.6, pink), dot(-21, -6, 1.2, "#FFFFFF")]}
    return d


def drop():
    d = kaplya()
    fish_, brass, suit = "#FF9A3C", "#E3AE54", "#3E5C76"
    d["colors"] = {"main": suit, "fish": fish_, "water": "#59C3F0", "brass": brass, "ink": INK}
    d["cheeks"] = cheeks(9, -32.5)
    paw = [V(b(30, -44, 22, 13, 6, "#8D8D93"), 1.6), *[dot(x, y, 2, "#F2A0AC") for x, y in ((32.5, -41), (32, -37.5), (33, -34))], o(38, -37.5, 3, 3.6, "#F2A0AC")]
    d["acts"] += [
        act("Крутит сальто", {"fish": {"turn": [[0, 0], [.15, 0], [.75, -360], [1, -360]], "y": [[0, 0], [.15, 3], [.45, -6], [.75, 0]]}, "hero": {"tall": [[0, 1], [.15, .93], [.3, 1.04], [.45, 1]]}},
            bubbles(-14, -44, 3) + [sparks([(-30, -58), (30, -60), (-34, -30)], pop(.7, .92))], "happy", 2.6, icon="M19 12a7 7 0 1 1-3-5.700M17 2v5h-5"),
        act("Обедает", {"fish": {"y": [[0, 0], [.3, -7], [.45, -3], [.55, -8], [.7, -4], [.85, 0]], "x": [[0, 0], [.3, -3], [.55, 3], [.85, 0]]}},
            [prop((x, -52), [o(x, -52, 1.8, 1.2, c)], y=[[0, -20], [1, 8]], x=[[0, 0], [.5, 3 if i % 2 else -3], [1, 0]], show=pop(.06 + i * .13, .34 + i * .13))
             for i, (x, c) in enumerate(((-8, "#E5585C"), (4, "#8FBF5A"), (-2, "#FFD24D"), (9, "#E5585C")))], "happy", 3, look=[0, -2],
            icon="M4 12q5-7 12 0q-7 7-12 0zM16 12l4-4v8zM9 3v2M13 2v2"),
        act("Дразнит кота", {"fish": {"x": [[0, 0], [.34, 0], [.44, -8], [.78, -8], [.95, 0]], "y": [[0, 0], [.44, 3], [.95, 0]]}, "hero": {"x": [[0, 0], [.34, 0], [.42, -4], [.8, -3], [1, 0]], "turn": [[0, 0], [.34, 0], [.42, -7], [.8, -5], [1, 0]]}},
            [prop((40, -38), paw, x=[[0, 26], [.2, 6], [.3, 10], [.38, -6], [.55, 0], [.8, 26], [1, 26]], show=pop(.1, .76))], "wow", 3, look=[2, 0],
            icon="M12 20c-4 0-6-2-6-4s3-5 6-5s6 3 6 5s-2 4-6 4zM5 10a1.6 2 0 1 0 .1 0M10 6a1.6 2 0 1 0 .1 0M15 6a1.6 2 0 1 0 .1 0M19 10a1.6 2 0 1 0 .1 0"),
        act("Дремлет на дне", {"fish": {"y": [[0, 0], [.25, 9], [.8, 9], [1, 0]], "turn": [[0, 0], [.25, 7], [.8, 7], [1, 0]]}},
            zz(18, -56, "#CFF2FF") + bubbles(-12, -36, 2), "sleepy", 4, icon="M4 12q5-7 12 0q-7 7-12 0zM16 12l4-4v8zM6 4h5l-5 5h5")]
    water = "#59C3F0"
    d["parachute"] = {"colors": [water, "#CFF2FF", brass], "draw": [p(DOME, "#8FE0FFB0"), ln(DOME, "#E8FBFF", 1.4), ln("M-25-13C-20-23-12-27-4-27.500", "#FFFFFF", 2.4),
                                                                   *[{"oval": [x, y, r, r], "line": "#FFFFFF", "wide": .9} for x, y, r in ((12, -18, 3.4), (20, -9, 2), (-8, -10, 2.4), (3, -7, 1.4))]]}
    return d


def comet():
    d = kometa()
    fe, gold, night = "#6A5ACD", "#FFD24D", "#27306B"
    d.pop("mouth", None)
    d["colors"] = {"main": fe, "light": "#E9DEFF", "hat": night, "gold": gold, "ink": INK}
    planet = [o(26, -58, 13, 13, "#10163Acc"), o(26, -58, 6, 6, "#FFB35C"), ln("M16-55Q26-51 37-61", "#FFE2A8", 1.6), dot(24, -60, 1.4, "#E8853A"), dot(34, -66, .9, "#FFFFFF"), dot(18, -65, .7, "#FFFFFF")]
    wand = [ln("M20-12L30-34", "#8B5A3C", 2.2), star(30, -36, 5.4, gold, .3), dot(30, -36, 1.4, "#FFFFFF")]
    chart = [V(p("M-17-24Q0-21 17-24L17-7Q0-4-17-7Z", "#F6E2B3"), 1.4), ln("M-10-19L-3-13L5-18L11-11", "#8E6B4A", .7), *[star(x, y, 2, "#B8862A") for x, y in ((-10, -19), (-3, -13), (5, -18), (11, -11))],
             b(-19.5, -25.5, 3.4, 20, 1.7, "#C88A3A"), b(16, -25.5, 3.4, 20, 1.7, "#C88A3A")]
    d["acts"] += [
        act("Смотрит в телескоп", {"head": {"turn": [[0, 0], [.2, 12], [.8, 12], [1, 0]], "x": [[0, 0], [.2, 3], [.8, 3], [1, 0]]}},
            [prop((26, -58), planet, grow=[[0, .2], [.3, 1.1], [.38, 1], [1, 1]], show=pop(.26, .84))], "wow", 3.4, look=[2, -1], icon="M4 13l11-7l3 4l-11 6zM9 15l-3 6M10 15l4 6"),
        act("Колдует", {"armR": {"turn": [[0, 0], [.2, -30], [.35, 8], [.5, -30], [.65, 8], [.8, 0]]}, "hat": {"turn": [[0, 0], [.4, -6], [.6, 6], [.8, 0]]}},
            [prop((20, -12), wand, turn=[[0, 0], [.2, -30], [.35, 8], [.5, -30], [.65, 8], [.8, 0], [1, 0]], show=pop(.06, .9)),
             *[prop((0, -44), [star(30, -44, 3.6, c)], x=[[n / 8, math.cos(n / 8 * math.tau) * 34 - 30] for n in range(9)], y=[[n / 8, math.sin(n / 8 * math.tau) * 24] for n in range(9)],
                    late=i / 3, loop=1.8, show=pop(.2, .9)) for i, c in enumerate((gold, "#FFFFFF", "#9EF6FF"))]], "happy", 3.2, icon="M4 20L15 9M17 3v4M15 5h4M20 11v2M19 12h2M9 4v2M8 5h2"),
        act("Ухает", {"hero": {"tall": [[0, 1], [.2, .9], [.3, 1.07], [.45, 1], [.55, .9], [.65, 1.07], [.8, 1]], "wide": [[0, 1], [.2, 1.08], [.3, .95], [.45, 1], [.55, 1.08], [.65, .95], [.8, 1]]},
                      "armR": {"turn": [[0, 0], [.25, -50], [.45, -8], [.6, -50], [.8, 0]]}, "armL": {"turn": [[0, 0], [.25, 50], [.45, 8], [.6, 50], [.8, 0]]}},
            [prop((s * 24, -30), [ln(f"M{s*(24+k*6)} {-37-k*3}Q{s*(29+k*7)} -30 {s*(24+k*6)} {-23+k*3}", "#E9DEFF", 2)], x=[[0, -3 * s], [1, 6 * s]], show=pop(a + k * .07, a + .2 + k * .07))
             for s in (-1, 1) for k in range(2) for a in (.24, .58)], "shut", 2.4, icon="M4 10v4h4l5 4V6L8 10zM17 9a4 4 0 0 1 0 6M19.500 6.500a8 8 0 0 1 0 11"),
        act("Читает карту неба", {"head": {"turn": [[0, -5], [.45, 5], [.5, 5], [1, -5]], "y": [[0, 2], [1, 2]]}, "armR": {"turn": [[0, 24], [1, 24]]}, "armL": {"turn": [[0, -24], [1, -24]]}},
            [prop((0, -15), chart, grow=[[0, .2], [.1, 1], [.92, 1], [1, .2]]), sparks([(-34, -50), (34, -46)], pop(.5, .7), size=2.6)], "calm", 4, look=[0, 2],
            icon="M4 6l5-2l6 2l5-2v14l-5 2l-6-2l-5 2zM9 4v14M15 6v14")]
    d["parachute"] = {"colors": [night, gold, "#FFFFFF"], "draw": [p(DOME, night), p("M-34 0Q-28-7-22.700 0Q-28-5-34 0ZM-11.300 0Q-5.700-7 0 0Q-5.700-5-11.300 0ZM11.300 0Q17-7 22.700 0Q17-5 11.300 0Z", gold),
                                                                 ln("M-25-13C-20-23-12-27-4-27.500", "#8E9BFF", 2), ln("M-18-9L-8-17L3-12L12-21", "#FFFFFF66", .8), star(-18, -9, 3, gold), star(-8, -17, 4, "#FFFFFF"),
                                                                 star(3, -12, 2.6, gold), star(12, -21, 3.4, "#FFFFFF"), p("M22-18C16-18 15-9 22-8C25-8 27-10 28-12C23-10 19-14 22-18Z", "#FFE57A")]}
    return d


NUMBER = re.compile(r"-?(?:\d+\.\d+|\d+|\.\d+)")


def _fit(d, k):
    """Уменьшить рисунок в k раз целиком: точки, толщины, лицо, ноги и сдвиги в занятиях. Купол остаётся как есть."""
    def road(v):
        return NUMBER.sub(lambda m: f" {float(m[0]) * k:.2f}", v)

    def figures(rows):
        made = []
        for f in flat(rows):
            g = dict(f)
            if "path" in g:
                g["path"] = road(g["path"])
            for key in ("oval", "box"):
                if key in g:
                    g[key] = [a * k for a in g[key]]
            if "wide" in g:
                g["wide"] = g["wide"] * k
            made.append(g)
        return made

    def moves(v):
        return {name: [[t, a * k] for t, a in rows] if name in ("x", "y") else rows for name, rows in v.items()}

    def item(one):
        made = moves({q: v for q, v in one.items() if q not in ("at", "draw")})
        return {**made, "at": [a * k for a in one["at"]], "draw": figures(one["draw"])}

    d["parts"] = [{**one, "at": [a * k for a in one["at"]], "draw": figures(one["draw"]), **({"always": moves(one["always"])} if "always" in one else {})} for one in d["parts"]]
    d["acts"] = [{**a, "parts": {key: moves(v) for key, v in a["parts"].items()}, "props": [item(one) for one in a["props"]]} for a in d["acts"]]
    e = d["eyes"]
    d["eyes"] = {**e, "x": [a * k for a in e["x"]], "y": e["y"] * k, "r": [a * k for a in e["r"]]}
    for name in ("mouth", "cheeks", "legs"):
        if d.get(name):
            d[name] = {key: v * k if isinstance(v, (int, float)) else v for key, v in d[name].items()}
        else:
            d.pop(name, None)
    return d


def _ready(make):
    """Целиком: все пять занятий играют с начала и до конца, а ростом герой не выше остальных."""
    d = make()
    d["story"] = True
    box = kin.bounds(d)
    return _fit(d, min(1.0, 61 / -box.top(), 83 / box.width()))


ALL = tuple((key, make) for key, make in (("snail", ulya), ("axolotl", beat), ("jelly", lumi), ("bowlfish", drop), ("owl", comet)))


def data():
    """(ключ, описание) всех пятерых."""
    return [(key, _ready(make)) for key, make in ALL]
