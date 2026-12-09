from threading import local
from core import ASSETS,png_page

_workers=local()

def engine():
 if not hasattr(_workers,'reader'):
  from rapidocr_onnxruntime import RapidOCR
  # RapidOCR changes its detector and text thresholds on each call.
  _workers.reader=RapidOCR(rec_model_path=str(ASSETS/'ocr/ch_PP-OCRv5_rec_mobile.onnx'),text_score=.25,det_limit_side_len=1500,intra_op_num_threads=2,inter_op_num_threads=1)
 return _workers.reader
def page_text(path,page):
 import numpy as np,io
 from PIL import Image
 image=Image.open(io.BytesIO(png_page(path,page,2))).convert('RGB');values,_=engine()(np.asarray(image));values=values or []
 return '\n'.join(v[1] for v in values),[{'text':v[1],'confidence':round(float(v[2]),3)} for v in values if float(v[2])<.8]
