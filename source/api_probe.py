import io,json
from core import image_part,parse_json,ASSETS

def probe(client,key=''):
 if key:client.key_override=key
 if client.cfg.get('vision',True):
  from PIL import Image,ImageDraw,ImageFont
  im=Image.new('RGB',(640,180),'white');draw=ImageDraw.Draw(im);font=ImageFont.truetype(str(ASSETS/'InterVariable.ttf'),55);draw.text((25,55),'AGHomework 42',font=font,fill='black');buf=io.BytesIO();im.save(buf,format='PNG')
  content=[{'type':'text','text':'Read the number in this image. Return JSON only: {"number":integer}. If image is not visible, number is null.'},image_part(buf.getvalue())]
 else:content='Return JSON only: {"number":42}.'
 text=client.chat([{'role':'user','content':content}],True);result=parse_json(text)
 if result.get('number')!=42:raise ValueError('服务已连接，但图片识别或结构化输出测试未通过。请确认模型支持图片。')
 return '连接成功：模型、JSON 输出'+('及图片识别' if client.cfg.get('vision',True) else '')+'测试通过。'
