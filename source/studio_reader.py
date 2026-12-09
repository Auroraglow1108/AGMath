"""Continuous PDF view; render only visible pages and keep a bounded raster cache."""
from bisect import bisect_right
from collections import OrderedDict
import base64,json,sys
from pathlib import Path
from PySide6.QtCore import QEasingCurve, QSignalBlocker, QTimer, QVariantAnimation, Signal, QProcess, QRect, Qt
from PySide6.QtGui import QPainter, QColor, QImage, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea
import pymupdf
from studio_style import motion_enabled, palette

class ContinuousReader(QAbstractScrollArea):
    pageChanged=Signal(int)
    def __init__(self):
        super().__init__();self.setMinimumHeight(160);self.setFrameShape(self.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.path=None;self.page=1;self.sizes=[];self.offsets=[];self.heights=[];self.page_widths=[];self.width=0;self.zoom_mode='reading'
        self.token=0;self.cache=OrderedDict();self.pending=set()
        self.preview_cache=OrderedDict();self.render_width=0
        self.settle=QTimer(self);self.settle.setSingleShot(True);self.settle.setInterval(150);self.settle.timeout.connect(self._settled)
        self.wheel=QVariantAnimation(self);self.wheel.setDuration(165);self.wheel.setEasingCurve(QEasingCurve.OutCubic)
        self.wheel.valueChanged.connect(lambda value:self.verticalScrollBar().setValue(round(value)))
        self.verticalScrollBar().sliderPressed.connect(self.wheel.stop)
        self.worker=QProcess(self);self.buffer=bytearray();self.inflight=None;self.requested=None;self.closing=False
        self.worker.started.connect(self._send)
        self.worker.readyReadStandardOutput.connect(self._read)
        self.worker.readyReadStandardError.connect(self.worker.readAllStandardError)
        self.worker.errorOccurred.connect(self._worker_failed)
        self.worker.finished.connect(self._worker_failed)
        self.verticalScrollBar().valueChanged.connect(self._scroll)
    def _request(self,p):
        if self.closing or self.inflight is not None or self.requested is not None:return
        self.pending.add(p);self.requested=dict(path=self.path,token=self.token,page=p,width=self.render_width)
        if self.worker.state()==QProcess.NotRunning:
            args=['--studio-render-worker'] if getattr(sys,'frozen',False) else ['-B',str(Path(__file__).with_name('app.py')),'--studio-render-worker']
            self.worker.start(sys.executable,args)
        else:self._send()
    def _send(self):
        if self.requested and self.worker.state()==QProcess.Running:
            self.inflight=self.requested;self.requested=None
            self.worker.write(json.dumps(self.inflight).encode('ascii')+b'\n')
    def _read(self):
        self.buffer.extend(bytes(self.worker.readAllStandardOutput()))
        if b'\n' not in self.buffer:return
        line,_,rest=self.buffer.partition(b'\n');self.buffer=bytearray(rest)
        request=self.inflight;self.inflight=None
        if request is None:return
        try:
            payload=json.loads(line);image=QImage.fromData(base64.b64decode(payload['png']))
        except Exception:image=QImage()
        self._ready((request['token'],request['page'],image))
        self.viewport().update()
    def _worker_failed(self,*_):
        request=self.inflight or self.requested;self.inflight=self.requested=None;self.buffer.clear()
        if request:self._ready((request['token'],request['page'],QImage()))
    def close_worker(self):
        self.closing=True;self.wheel.stop();self.settle.stop()
        if self.worker.state()!=QProcess.NotRunning:
            self.worker.closeWriteChannel()
            if not self.worker.waitForFinished(700):self.worker.kill();self.worker.waitForFinished(400)
    def load(self,path,page=1):
        self.token+=1;self.cache.clear();self.preview_cache.clear();self.pending.clear();self.path=path;self.sizes=[];self.page=1
        if path:
            with pymupdf.open(path) as doc:self.sizes=[(max(1,p.rect.width),max(1,p.rect.height)) for p in doc]
        with QSignalBlocker(self.verticalScrollBar()):self._layout()
        self.settle.stop();self.render_width=self.width;self.jump(page)
    def _layout(self):
        available=max(80,self.viewport().width()-32)
        height=max(48,self.viewport().height()-36)
        if self.zoom_mode=='page':
            self.page_widths=[max(1,min(available,int(height*w/h))) for w,h in self.sizes]
        else:
            paper=available if self.zoom_mode=='width' else min(920,available)
            self.page_widths=[paper]*len(self.sizes)
        width=min(2200,round(max(self.page_widths,default=available)*self.devicePixelRatioF()))
        if width!=self.width:
            self.width=width;self.settle.start()
        self.offsets=[];self.heights=[];y=12
        for (w,h),paper in zip(self.sizes,self.page_widths):
            self.offsets.append(y);height=max(1,round(paper*h/w));self.heights.append(height);y+=height+16
        bar=self.verticalScrollBar();bar.setPageStep(self.viewport().height());bar.setSingleStep(52)
        bar.setRange(0,max(0,y-self.viewport().height()) if self.sizes else 0)
    def _settled(self):
        if self.width != self.render_width:
            self.token+=1;self.pending.clear();self.render_width=self.width
            for page,pix in self.cache.items():
                if pix:self.preview_cache[page]=pix;self.preview_cache.move_to_end(page)
            while len(self.preview_cache)>4:self.preview_cache.popitem(last=False)
            self.cache.clear()
        self.viewport().update()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow()
    def set_zoom_mode(self,mode):
        if mode==self.zoom_mode:return
        self.zoom_mode=mode;self.reflow()
    def reflow(self):
        bar=self.verticalScrollBar()
        old_value=bar.value();index=max(0,bisect_right(self.offsets,old_value)-1)
        if self.offsets and self.page-1==index+1:index+=1
        fraction=max(-0.02,min(0.96,(old_value-self.offsets[index])/self.heights[index])) if self.offsets else 0
        if self.zoom_mode=='page':fraction=0
        self.wheel.stop()
        with QSignalBlocker(bar):
            self._layout()
            if self.offsets:bar.setValue(round(self.offsets[index]+fraction*self.heights[index])-int(self.zoom_mode=='page')*10)
        self._scroll(bar.value())
    def wheelEvent(self,event):
        bar=self.verticalScrollBar();pixels=event.pixelDelta().y();degrees=event.angleDelta().y()
        if pixels or not motion_enabled(self):
            self.wheel.stop();bar.setValue(bar.value()-(pixels or round(degrees*110/120)))
        elif degrees:
            origin=self.wheel.endValue() if self.wheel.state()==QVariantAnimation.State.Running else bar.value()
            self.wheel.stop();self.wheel.setStartValue(float(bar.value()))
            self.wheel.setEndValue(float(max(0,min(bar.maximum(),origin-degrees*110/120))))
            self.wheel.start()
        event.accept()
    def jump(self,page):
        self.wheel.stop()
        if self.offsets:
            page=max(1,min(int(page),len(self.offsets)))
            self.verticalScrollBar().setValue(max(0,self.offsets[page-1]-10))
            self._page(page)
        self.viewport().update()
    def _page(self,p):
        if self.page!=p:self.page=p;self.pageChanged.emit(p)
    def _scroll(self,value):
        if self.offsets:
            bar=self.verticalScrollBar()
            p=len(self.offsets) if value==bar.maximum() and value else max(1,bisect_right(self.offsets,value+20))
            self._page(p)
        self.viewport().update()
    def _ready(self,result):
        token,p,image=result
        if token!=self.token:return
        self.pending.discard(p)
        self.cache[p]=QPixmap.fromImage(image) if not image.isNull() else None
        self.preview_cache.pop(p,None)
        self.cache.move_to_end(p)
        while len(self.cache)>8:self.cache.popitem(last=False)
        self.viewport().update()
    def paintEvent(self,event):
        canvas=QPainter(self.viewport());theme=palette(getattr(self.window(),'light',False));canvas.fillRect(self.viewport().rect(),QColor(theme['desk']))
        if not self.offsets:
            canvas.setPen(QColor(theme['muted']));canvas.drawText(self.viewport().rect(),Qt.AlignCenter,'从书架打开教材');return
        canvas.setRenderHint(QPainter.SmoothPixmapTransform)
        y=self.verticalScrollBar().value();height=self.viewport().height()
        start=max(0,bisect_right(self.offsets,y)-1)
        last=start
        for p in range(start,len(self.offsets)):
            top=self.offsets[p]-y
            if top>=height:break
            last=p
            paper=self.page_widths[p];x=(self.viewport().width()-paper)//2
            rect=QRect(x,top,paper,self.heights[p]);canvas.fillRect(rect.adjusted(1,2,3,4),QColor(13,27,46,25));canvas.fillRect(rect,QColor('#ffffff'))
            if p in self.cache:
                pix=self.cache[p];self.cache.move_to_end(p)
                if pix:canvas.drawPixmap(rect,pix)
                else:
                    canvas.setPen(QColor('#535d68'));canvas.drawText(rect,Qt.AlignCenter,f'PDF 第 {p+1} 页无法渲染')
            else:
                if p in self.preview_cache:canvas.drawPixmap(rect,self.preview_cache[p])
                else:canvas.setPen(QColor('#535d68'));canvas.drawText(rect,Qt.AlignCenter,f'正在载入 PDF 第 {p+1} 页…')
                if not self.settle.isActive() and p not in self.pending:self._request(p)
        if not self.settle.isActive() and self.inflight is None and self.requested is None:
            for page in (last+1,start-1):
                if 0<=page<len(self.offsets) and page not in self.cache and page not in self.pending:
                    self._request(page)
                    break
