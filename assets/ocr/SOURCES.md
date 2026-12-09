# OCR 模型来源

来自 RapidAI/RapidOCR 官方模型清单（Apache-2.0）。保留现有轻量检测器，升级中英文文字识别模型至 PP-OCRv5 mobile。识别在本机完成，没有上传图片。

项目：https://github.com/RapidAI/RapidOCR
清单：https://github.com/RapidAI/RapidOCR/blob/main/python/rapidocr/default_models.yaml

模型镜像：https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/

en_PP-OCRv5_rec_mobile.onnx SHA256: c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8
ch_PP-OCRv5_rec_mobile.onnx SHA256: 5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5

两个模型下载后均已校验 SHA256。低置信度、增强前后分歧和低清晰度都是复核提示，并非经过校准的错误概率。候选文字以 OCR 结果为主，词典建议只能由用户选择；不能恢复照片里已经丢失的笔画。

PP-OCRv5 server recognizer: https://github.com/PaddlePaddle/PaddleOCR ; ONNX distribution https://github.com/RapidAI/RapidOCR (Apache 2.0). ch_PP-OCRv5_rec_server.onnx SHA256 e09385400eaaaef34ceff54aeb7c4f0f1fe014c27fa8b9905d4709b65746562a. Used for Chinese and optional deep English phrase recognition.

1.5 题面流程：独立评测后采用 RapidOCR 默认 PP-OCRv4 检测器 + PP-OCRv5 mobile 识别器。新增官方 PP-OCRv5 mobile 检测器已下载并比对，未作为题面默认检测器（模糊样本漏行）。SHA256 4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae。来源 https://github.com/RapidAI/RapidOCR/blob/main/python/rapidocr/default_models.yaml ，评测结果见 build/ocr15/benchmark.json。
