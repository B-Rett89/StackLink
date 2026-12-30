from pathlib import Path
import textwrap, math
s=Path('./setup.py').read_text(encoding="utf8")
exec(textwrap.dedent(s[s.index('    def apply():'):s.index('    tk.Button(dialog,text="Use these dimensions"')]))
class Field:
 def __init__(self,x):self.x=x
 def get(self):return self.x
class Dialog:
 def destroy(self):pass
dialog=Dialog()
def check(c):assert 1<=c.get('inches',1)<=1000
def draw():pass
card=dict(size=[5120,1440],inches=48.7,autoInches=True,ip='test')
fields=list(map(Field,['5120','1440','49']))
apply()
assert card['inches']==49 and not card['autoInches'] and not card.get('fixedSize')
fields[2]=Field('')
apply()
assert card['autoInches'] and not card.get('fixedSize')
print('Manual diagonal, automatic resolution and reset passed')
