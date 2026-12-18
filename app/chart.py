from __future__ import annotations

import pyqtgraph as pg
from .i18n import tr
from PySide6.QtCore import QRectF, QPointF
from PySide6.QtGui import QPicture, QPainter


class CandlestickItem(pg.GraphicsObject):
    def __init__(self, data):
        super().__init__()
        self.data = data
        self.picture = QPicture()
        self.generate_picture()

    def generate_picture(self):
        p = QPainter(self.picture)
        if not self.data:
            p.end()
            return
        gaps = [b[0] - a[0] for a, b in zip(self.data, self.data[1:]) if b[0] > a[0]]
        width = 0.32 * (min(gaps) if gaps else 3600.0)
        for t, open_, close, low, high in self.data:
            p.setPen(pg.mkPen("#5EE6A8" if close >= open_ else "#FF6B7A", width=1.1))
            p.drawLine(QPointF(t, low), QPointF(t, high))
            p.setBrush(pg.mkBrush("#5EE6A8" if close >= open_ else "#FF6B7A"))
            top = max(open_, close)
            bottom = min(open_, close)
            h = max(top - bottom, (high - low) * 0.015)
            p.drawRect(QRectF(t - width, bottom, width * 2, h))
        p.end()

    def paint(self, painter, option, widget=None):
        painter.drawPicture(0, 0, self.picture)

    def boundingRect(self):
        return QRectF(self.picture.boundingRect())


class PriceChart(pg.PlotWidget):
    def __init__(self):
        axis = pg.DateAxisItem(orientation="bottom")
        super().__init__(axisItems={"bottom": axis})
        self.setBackground("#0B1020")
        self.showGrid(x=True, y=True, alpha=0.12)
        self.getAxis("left").setTextPen("#9CA8C7")
        self.getAxis("bottom").setTextPen("#9CA8C7")
        self.setMouseEnabled(x=True, y=True)
        self.setLabel("left", tr("قیمت (USDT)"))
        self.setLabel("bottom", tr("زمان"))

    def set_dataframe(self, df, max_candles=180):
        self.clear()
        if df is None or df.empty:
            return
        d = df.tail(max_candles).copy()
        rows = []
        for _, r in d.iterrows():
            t = float(r["ts"]) / 1000.0
            rows.append((t, float(r["open"]), float(r["close"]), float(r["low"]), float(r["high"])))
        item = CandlestickItem(rows)
        self.addItem(item)
        self.enableAutoRange()
