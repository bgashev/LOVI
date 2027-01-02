import base64
f=lambda n:base64.b64encode(open(n+'.woff2','rb').read()).decode()
open('index.html','w').write(open('page.html').read().replace('%REG%',f('Regular')).replace('%SEMI%',f('SemiBold')).replace('/*FX*/',open('fx.js').read()+open('fx2.js').read()+open('fx4.js').read()+'\nFX.forEach(f=>f.old=1);FX.unshift(...TOP);'+open('fx3.js').read()+'\nFX.push(...STY);'))
