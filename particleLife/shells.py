"""Interchangeable drawing back ends.

Each shell has a `widget` (a Qt widget), set_colors(),
update_positions() and update_contours().
Libraries are imported inside the classes, so you only need the one you use.
"""
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *
import sys
sys.path.append( "../lib")
import utils
import numpy as np
import time
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
#from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure

class MatplotlibShell( QWidget):
    def __init__(self, parent = None, app = None):
        super().__init__()
        self.app = app
        self.parent = parent
        self.dpi = utils.DPI
        self.fig = Figure(dpi=self.dpi)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvas(self.fig)

        # Axes auf volle Fläche
        self.ax.set_position([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.ax.set_autoscale_on(False)

        # WICHTIG: Layout ohne Ränder
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.canvas)
        self.setLayout(layout)
        
        self.scatter = self.ax.scatter([], [], s = self.parent.markerSize)
        self.contours = []
        utils.findFigSizes( self)
        self.setGeometry( 20, 20, self.figSizeLarge[0], self.figSizeLarge[1])
        self.setWindowFlags(Qt.Window)
        self.show()

    def set_colors(self, colors):
        print( "+++shells.set_colors") 
        self.scatter.set_color(colors)

    def update_positions(self, positions):
        self.scatter.set_sizes( [self.parent.markerSize])
        self.scatter.set_offsets(positions)
        self.canvas.draw()

    def update_contours(self, density, colors, level):

        for contour in self.contours:
            if hasattr(contour, "collections"):  # Matplotlib older than 3.8
                for collection in list(contour.collections):
                    collection.remove()
            else:
                contour.remove()
                
        self.contours = []
        if density is not None:
            centers = (np.arange(density.shape[1]) + 0.5) / density.shape[1]
            for grid, color in zip(density, colors):
                if grid.max() > level:
                    # contour() expects rows to be y, so transpose
                    self.contours.append( self.ax.contour(
                        centers, centers, grid.T, levels=[level],
                        colors=[color], linewidths=self.parent.lineWidth))
        self.ax.figure.canvas.draw_idle()            

class PyQtGraphShell( QWidget):
    def __init__(self, parent = None, app = None):
        import pyqtgraph as pg

        super().__init__()
        
        self.parent = parent
        self.app = app
        self.setWindowFlags(Qt.Window)
        
        self.pg = pg

        self.resize( 450, 450)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setContentsMargins(0, 0, 0, 0)
        
        # --- Graphics area ---
        self.view = pg.GraphicsLayoutWidget()
        layout.addWidget(self.view)

        # Entfernt GraphicsLayout-Margins
        self.view.ci.layout.setContentsMargins(0, 0, 0, 0)
        # Entfernt den GRAUEN Rahmen
        self.view.ci.setBorder(None)

        self.plot = self.view.addPlot()
        self.plot.hideAxis('left')
        self.plot.hideAxis('bottom')
        self.plot.setRange(xRange=(0, 1), yRange=(0, 1), padding=0)
        self.plot.setAspectLocked(False)
        
        # Entfernt PlotItem-Margins
        self.plot.setContentsMargins(0, 0, 0, 0)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()

        self.scatter = pg.ScatterPlotItem(size=5, pen=None)
        self.plot.addItem(self.scatter)
        
        # Entfernt ViewBox-Margins
        self.viewBox = self.plot.getViewBox()
        self.viewBox.setContentsMargins(0, 0, 0, 0)
        self.viewBox.setDefaultPadding(0)
        self.viewBox.disableAutoRange()
        self.brushes = []
        self.curves = []

        # Image
        #self.img = pg.ImageItem()
        #self.plot.addItem(self.img)

        self.show()

    def set_colors(self, colors):
        self.brushes = [self.pg.mkBrush(c) for c in colors]

    def update_positions(self, positions):
        self.scatter.setData(pos=positions, brush=self.brushes)

    def update_contours(self, density, colors, level):
        if density is None:
            for curve in self.curves:
                curve.hide()
            return
        while len(self.curves) < len(colors):
            curve = self.pg.IsocurveItem(pen=self.pg.mkPen(colors[len(self.curves)]))
            curve.setTransform(curve.transform().scale(
                1 / density.shape[1], 1 / density.shape[2]))
            self.plot.addItem(curve)
            self.curves.append(curve)
        for curve, grid in zip(self.curves, density):
            curve.setData(grid, level)
            curve.show()


SHELLS = {"matplotlib": MatplotlibShell, "pyqtgraph": PyQtGraphShell}
