#!/usr/bin/env python3
"""
Run with: python main.py [matplotlib|pyqtgraph]

- Matrix editor: show the interaction matrix as a clickable colored grid. 
  Changing one rule while the simulation runs is the best way to learn what each one does.

- Mutate and load: add a button that nudges the matrix slightly instead of replacing it, 
  and load settings back from your PNG files. Together they let you breed interesting worlds from ones you like.
- Mouse interaction: let the mouse push, pull or add particles, so you can poke a 
  structure and see whether it recovers.
- Recording: save frames and turn them into a video with ffmpeg, since many of the best effects only show in motion.
- OpenGL viewer and GPU-only simulation: keep positions and velocities on the graphics 
  card and draw with VisPy or Taichi's own window. This could take you to much larger particle counts.
- 3D or species that change: add a third dimension, or let particles switch type 
  depending on their neighbors, which can give something like growth and reproduction.
"""
import sys, time, hashlib

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QAction, QStatusBar, QFrame, QTableWidget, QTableWidgetItem, 
    QApplication, QCheckBox, QHBoxLayout, QLabel, QMenuBar,
    QGridLayout, QComboBox, QTextEdit, 
    QPushButton, QSlider, QVBoxLayout, QWidget, QMainWindow)

import numpy as np
from engine import Engine
from shells import SHELLS
sys.path.append( "../lib")
import utils
import png_viewer
import numpy as np
from matplotlib import colormaps
from matplotlib.colors import to_hex

TIMEOUT = 16
N_TYPES = 5

PALETTE = ["#ff5555", "#50fa7b", "#62a8ff", "#f1fa8c", "#ff79c6"]
CONTOUR_LEVEL = 3.0  # outline areas this many times denser than average

INTERACTION_RANGE_VALUES = [ 0.15, 0.1, 0.15, 0.2, 0.3]
MARKERSIZE_VALUES = [ 5., 1., 2., 3., 5., 10, 15, 20]
FORCE_VALUES = [ 1, 0.1, 0.3, 1, 2, 3, 5]
BETA_VALUES = [ 0.15, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]
FRICTION_VALUES = [ 20, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80]
DT_VALUES = [ 0.2, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3]
INITIAL_POP_VALUES = [ 10000, 500, 1000, 2000, 3000, 5000, 10000, 20000]
LINEWIDTH_VALUES = [ 0.5, 0.7, 1., 1.5, 2., 3., 4., 5.]

METADATA_MEMBERS = [
    'beta', 'force', 'friction', 'initialPop', 'interactionRange',
    'lineWidth', 'markerSize',
    ]

class MainWindow( QMainWindow):
    def __init__(self, shell_name, app = None):
        super().__init__()
        self.app = app
        self.setWindowTitle(f"Particle Life ({shell_name})")
        self.name = "PLMainWindow"
        self.setDefaults()
        self.engine = Engine( self, n_types=len(PALETTE))
        self.viewer = SHELLS[shell_name]( parent = self, app = app)
        self.viewer.fig.set_facecolor( self.BGColor)
        
        self.prepareMenuBar()
        self.prepareCentralWidget()
        self.prepareStatusBar()

        self.cb_reset()
        self.timer = QTimer(self)
        self.timer.timeout.connect( self.cb_timeout)
        self.timer.start(16)
        self.show()

    def setDefaults( self):
        self.numba = True
        self.markerSize = MARKERSIZE_VALUES[0]
        self.force = FORCE_VALUES[0]
        self.friction = FRICTION_VALUES[0]
        self.lineWidth = LINEWIDTH_VALUES[0]
        self.initialPop = INITIAL_POP_VALUES[0]
        #self.BGColor = utils.BACKGROUND_CMAPS[ 0]
        self.BGColor = 'black'
        self.interactionRange = INTERACTION_RANGE_VALUES[ 0]
        self.beta = BETA_VALUES[ 0]
        self.isPaused = False
        self.contourFlag = False
        self.frameCounter = 0
        self.matrix = np.array([
            [ 1, 0, 0, 0, 0],
            [ 0, 1, 0, 0, 0],
            [ 0, 0, 1, 0, 0],
            [ 0, 0, 0, 1, 0],
            [ 0, 0, 0, 0, 1],
        ], dtype=float)
    #
    # === the menu bar
    #
    def prepareMenuBar( self):

        self.menuBar = QMenuBar()
        self.setMenuBar( self.menuBar)
        #
        # file
        #
        self.fileMenu = self.menuBar.addMenu('&File')
        #
        # save
        #
        self.saveAction = QAction('Save', self)        
        self.saveAction.triggered.connect( self.cb_save)
        self.fileMenu.addAction( self.saveAction)
        #
        # read
        #
        self.readAction = QAction('Read', self)        
        self.readAction.triggered.connect( self.cb_read)
        self.fileMenu.addAction( self.readAction)
        #
        # exit
        #
        self.exitAction = QAction('Exit', self)        
        self.exitAction.triggered.connect( sys.exit)
        self.fileMenu.addAction( self.exitAction)

        #
        # flags
        #
        self.flagsMenu = self.menuBar.addMenu('Flags')
        #
        # numba
        #
        self.numbaAction = QAction('Numba', self, checkable = True)        
        self.numbaAction.triggered.connect( self.cb_numba)
        self.numbaAction.setStatusTip('Enable numba code')
        self.numbaAction.setChecked( self.numba == "True")
        self.flagsMenu.addAction( self.numbaAction)
        
        #
        # Colors
        #
        self.colorsMenu = self.menuBar.addMenu('Colors')
        for clr in utils.CMAPS:
            temp = QAction( clr, self)
            temp.triggered.connect( self.mkColorCb( clr))
            self.colorsMenu.addAction( temp)
        self.colorsMenu.addSeparator()
        for clr in utils.CMAPS_CYCLIC:
            temp = QAction( clr, self)
            temp.triggered.connect( self.mkColorCb( clr))
            self.colorsMenu.addAction( temp)

        return
    #    
    # === the central part
    #    
    def prepareCentralWidget( self):
        
        self.wCentral = QWidget()
        self.setCentralWidget( self.wCentral)
        self.vLayout = QVBoxLayout()
        self.wCentral.setLayout( self.vLayout)

        #
        # the central widget has a grid layout
        #
        wGrid = QWidget()
        self.vLayout.addWidget( wGrid)
        self.gridLayout = QGridLayout()
        wGrid.setLayout( self.gridLayout)
        #self.gridLayout.setColumnMinimumWidth( 0, 200)
        #self.gridLayout.setColumnMinimumWidth( 1, 200)
        hLayout = QHBoxLayout()

        row = -1

        #
        # DT
        #
        self.DTCombo = QComboBox()
        self.DTCombo.setToolTip( "Time interval")
        for elm in DT_VALUES:
            self.DTCombo.addItem( str( elm))
        self.DTCombo.setCurrentIndex( 0)
        self.DTCombo.activated.connect( self.cb_DTCombo )
        hLayout.addWidget( QLabel( 'DT'))
        hLayout.addWidget( self.DTCombo)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # BgColor
        #
        self.BgColorCombo = QComboBox()
        self.BgColorCombo.setToolTip( "Background color")
        for elm in utils.BACKGROUND_CMAPS:
            self.BgColorCombo.addItem( str( elm))
        self.BgColorCombo.setCurrentIndex( 0)
        self.BgColorCombo.activated.connect( self.cb_BGColorCombo )
        hLayout.addWidget( QLabel( 'BgColor'))
        hLayout.addWidget( self.BgColorCombo)
        col = 1
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # ON/OFF contour
        #
        self.contourCb = QCheckBox( "Contour", self)
        self.contourCb.setToolTip( "Enable/disdable contour.")
        self.contourCb.clicked.connect( self.cb_contour)
        self.contourCb.setChecked( self.contourFlag)
        hLayout.addWidget( self.contourCb)
        #hLayout.addStretch()
        col = 2
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # INTERACTION_RANGE
        #
        self.interactionRangeCombo = QComboBox()
        self.interactionRangeCombo.setToolTip( "Interaction range")
        for elm in INTERACTION_RANGE_VALUES:
            self.interactionRangeCombo.addItem( str( elm))
        self.interactionRangeCombo.setCurrentIndex( 0)
        self.interactionRangeCombo.activated.connect( self.cb_interactionRangeCombo )
        hLayout.addWidget( QLabel( 'InteractionRange'))
        hLayout.addWidget( self.interactionRangeCombo)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # initialPop
        #
        self.initialPopCombo = QComboBox()
        self.initialPopCombo.setToolTip( "Initial population")
        for elm in INITIAL_POP_VALUES:
            self.initialPopCombo.addItem( str( elm))
        self.initialPopCombo.setCurrentIndex( 0)
        self.initialPopCombo.activated.connect( self.cb_initialPopCombo )
        hLayout.addWidget( QLabel( 'InitialPop'))
        hLayout.addWidget( self.initialPopCombo)
        col = 1
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # GRID_RES
        #
        #self.GRID_RESCombo = QComboBox()
        #self.GRID_RESCombo.setToolTip( "GridRes")
        #for elm in GRID_RES_VALUES:
        #    self.GRID_RESCombo.addItem( str( elm))
        #self.GRID_RESCombo.setCurrentIndex( 0)
        #self.GRID_RESCombo.activated.connect( self.cb_GRID_RESCombo )
        #hLayout.addWidget( QLabel( 'GridRes'))
        #hLayout.addWidget( self.GRID_RESCombo)
        #col = 2
        #self.gridLayout.addLayout( hLayout, row, col)
        #hLayout = QHBoxLayout()
        #
        # friction
        #
        self.frictionCombo = QComboBox()
        self.frictionCombo.setToolTip( "Friction")
        for elm in FRICTION_VALUES:
            self.frictionCombo.addItem( str( elm))
        self.frictionCombo.setCurrentIndex( 0)
        self.frictionCombo.activated.connect( self.cb_frictionCombo )
        hLayout.addWidget( QLabel( 'Friction'))
        hLayout.addWidget( self.frictionCombo)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # force
        #
        self.forceCombo = QComboBox()
        self.forceCombo.setToolTip( "Force")
        for elm in FORCE_VALUES:
            self.forceCombo.addItem( str( elm))
        self.forceCombo.setCurrentIndex( 0)
        self.forceCombo.activated.connect( self.cb_forceCombo )
        hLayout.addWidget( QLabel( 'Force'))
        hLayout.addWidget( self.forceCombo)
        col = 1
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # beta
        #
        self.betaCombo = QComboBox()
        self.betaCombo.setToolTip( "Beta")
        for elm in BETA_VALUES:
            self.betaCombo.addItem( str( elm))
        self.betaCombo.setCurrentIndex( 0)
        self.betaCombo.activated.connect( self.cb_betaCombo )
        hLayout.addWidget( QLabel( 'Beta'))
        hLayout.addWidget( self.betaCombo)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # markerSize
        #
        self.markerSizeCombo = QComboBox()
        self.markerSizeCombo.setToolTip( "MarkerSize")
        for elm in MARKERSIZE_VALUES:
            self.markerSizeCombo.addItem( str( elm))
        self.markerSizeCombo.setCurrentIndex( 0)
        self.markerSizeCombo.activated.connect( self.cb_markerSizeCombo )
        hLayout.addWidget( QLabel( 'MarkerSize'))
        hLayout.addWidget( self.markerSizeCombo)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # lineWidth
        #
        self.lineWidthCombo = QComboBox()
        self.lineWidthCombo.setToolTip( "LineWidth")
        for elm in LINEWIDTH_VALUES:
            self.lineWidthCombo.addItem( str( elm))
        self.lineWidthCombo.setCurrentIndex( 0)
        self.lineWidthCombo.activated.connect( self.cb_lineWidthCombo )
        hLayout.addWidget( QLabel( 'LineWidth'))
        hLayout.addWidget( self.lineWidthCombo)
        col = 1
        self.gridLayout.addLayout( hLayout, row, col)
        hLayout = QHBoxLayout()
        #
        # Info
        #
        self.infoLbl = QLabel()
        hLayout.addWidget( QLabel( 'Info:'))
        hLayout.addWidget( self.infoLbl)
        hLayout.addStretch()
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col, 1, 3)
        self.infoLbl.setText( 'n.n.')
        hLayout = QHBoxLayout()
        #
        # horizontal line
        #
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        row += 1
        self.gridLayout.addWidget(line, row, 0, 1, 3)
        #
        # A matrix
        #
        self.matrixTable = QTableWidget(5, 5)
        #self.matrixTable.setMinimumSize(250, 140)

        w = self.matrixTable.horizontalHeader().length() + \
            self.matrixTable.verticalHeader().width() + 2*self.matrixTable.frameWidth()

        h = self.matrixTable.verticalHeader().length() + \
            self.matrixTable.horizontalHeader().height() + 2*self.matrixTable.frameWidth()

        self.matrixTable.setFixedSize(w + 15, h + 10)
        
        for i, color in enumerate(PALETTE):
            for set_header in (self.matrixTable.setHorizontalHeaderItem,
                               self.matrixTable.setVerticalHeaderItem):
                item = QTableWidgetItem(f"S{i}")
                item.setBackground(QColor(color))
                item.setForeground(QColor("black"))
                set_header(i, item)

        #self.matrixTable.setHorizontalHeaderLabels(["S0", "S1", "S2", "S3", "S4"])
        #self.matrixTable.setVerticalHeaderLabels(["S0", "S1", "S2", "S3", "S4"])

        for r in range(5):
            for c in range(5):
                item = QTableWidgetItem(str(self.matrix[r, c]))
                self.matrixTable.setItem(r, c, item)
        self.updateTable()
        self.matrixTable.itemChanged.connect(self.cb_matrixTableChanged)
        
        hLayout.addWidget( self.matrixTable)
        row += 1
        col = 0
        self.gridLayout.addLayout( hLayout, row, col, 1, 2)
        hLayout = QHBoxLayout()
        #
        # logWidget
        #
        self.logWidget = QTextEdit()
        #self.logWidget.setMinimumHeight( 80)
        self.logWidget.setFixedHeight( 100)
        self.logWidget.setReadOnly( 1)
        self.logWidget.append( "")
        row += 1
        col = 0
        self.gridLayout.addWidget( self.logWidget, row, col, 1, 3)
        hLayout = QHBoxLayout()

    #
    # === the status bar
    #
    def prepareStatusBar( self): 
        self.statusBar = QStatusBar()
        self.setStatusBar( self.statusBar)
        #
        # paused
        #
        self.pausedCb = QCheckBox("Paused")
        self.pausedCb.setToolTip( "Paused")
        self.pausedCb.setChecked( self.isPaused)
        self.pausedCb.clicked.connect( self.cb_paused)       
        self.statusBar.addPermanentWidget( self.pausedCb)
        #
        # newRules
        #
        newRules = QPushButton("&NewRules")
        newRules.clicked.connect( self.cb_newRules)       
        newRules.setToolTip( "New matrix")
        self.statusBar.addPermanentWidget( newRules)
        #
        # reset
        #
        reset = QPushButton("&Reset")
        reset.clicked.connect( self.cb_reset)       
        reset.setToolTip( "Reset all variables and restart")
        self.statusBar.addPermanentWidget( reset)
        #
        # quit
        #
        quit = QPushButton("&Quit")
        quit.clicked.connect( self.cb_close)       
        self.statusBar.addPermanentWidget( quit)
        return 


    def updateTable( self):

        self.matrixTable.blockSignals(True)

        for r in range(5):
            for c in range(5):
                self.matrixTable.item(r, c).setText(
                    f"{self.matrix[r, c]:.2f}"
                )

        self.matrixTable.blockSignals(False)

        self.cb_reset()
        
        return 

    def updateGUI( self):

        self.betaCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.beta, BETA_VALUES))
        
        self.forceCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.force, FORCE_VALUES))
        
        self.frictionCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.friction, FRICTION_VALUES))
        
        self.initialPopCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.initialPop, INITIAL_POP_VALUES))
        
        self.interactionRangeCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.interactionRange, INTERACTION_RANGE_VALUES))
        
        self.lineWidthCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.lineWidth, LINEWIDTH_VALUES))
        
        self.markerSizeCombo.setCurrentIndex( 
            utils.findCurrentIndex( self.markerSize, MARKERSIZE_VALUES))

        self.updateTable()
        
        return
    
    def cb_close( self):
        self.viewer.close()
        self.close()
        return

    def mkColorCb( self, i):
        def f():
            global PALETTE
            self.colorMapName =  i
            cmap = colormaps[ self.colorMapName]
            PALETTE = [to_hex(cmap(x)) for x in np.linspace(0.2, 0.85, N_TYPES)]
            self.viewer.set_colors([PALETTE[t] for t in self.engine.types])
            return 
        return f

    def get_state( self):
        argout = {}
        for elm in METADATA_MEMBERS:
            argout[ elm] = getattr( self, elm)
        argout[ "matrix"] = self.matrix.tolist()
        return argout
    
    def set_state(self, state, version):
        for elm in METADATA_MEMBERS:
            print( "particleLife.set_state: %s -> %s" % ( elm, str( state[elm])))
            setattr( self, elm, state[ elm])
        self.matrix = np.array(state["matrix"])
        self.updateGUI()
        
    def cb_save( self):
        key = "%g%g%g%s%d%d" % \
            ( self.friction,
              self.beta,
              self.force,
              self.interactionRange,
              self.initialPop, 
              time.time()) 
        temp = hashlib.md5(key.encode()).hexdigest()[:8]  # e.g., 'a3f9c1d2'
        fName = "./images/PL_%s.png" % ( temp)
        
        png_viewer.save_png( fName,
                             self.viewer.canvas.grab().toImage(),
                             "particle_life", self.get_state())
        self.logWidget.append( "Created %s" % fName)

    def cb_read( self):
        self.open_viewer()
        #png_viewer.read_meta( path, self.viewer.canvas.grab().toImage(), "particle_life", self.get_state())

    def open_viewer(self):
        self.png_viewer = png_viewer.PngViewer("images", "particle_life")
        self.png_viewer.state_selected.connect(self.set_state)
        self.png_viewer.show()
        
    def cb_matrixTableChanged(self, item):
        row = item.row()
        col = item.column()

        try:
            self.matrix[row, col] = float(item.text())
        except ValueError:
            pass

        self.cb_reset()
        return 
    
    def cb_BGColorCombo( self, i):
        self.BGColor = utils.BACKGROUND_CMAPS[i]
        self.viewer.fig.set_facecolor( self.BGColor)
        #self.cb_reset()
        return

    def cb_DTCombo( self, i):
        self.DT = float( DT_VALUES[i])
        self.cb_reset()
        return

    def cb_lineWidthCombo( self, i):
        self.lineWidth = float( LINEWIDTH_VALUES[i])
        #self.cb_reset()
        return

    def cb_initialPopCombo( self, i):
        self.initialPop = int( INITIAL_POP_VALUES[i])
        self.cb_reset()
        return

    def cb_contour( self, i):
        if i:
            self.contourFlag = True
        else:
            self.contourFlag = False
        return

    def cb_numba( self, i):
        if i:
            self.numba = True
        else:
            self.numba = False
        return
    
    def cb_interactionRangeCombo( self, i):
        self.interactionRange = float( INTERACTION_RANGE_VALUES[i])
        #self.cb_reset()
        return
    
    def cb_markerSizeCombo( self, i):
        self.markerSize = float( MARKERSIZE_VALUES[i])
        #self.cb_reset()
        return

    def cb_forceCombo( self, i):
        self.force = float( FORCE_VALUES[i])
        #self.cb_reset()
        return

    def cb_frictionCombo( self, i):
        self.friction = float( FRICTION_VALUES[i])
        #self.cb_reset()
        return

    def cb_betaCombo( self, i):
        self.beta = float( BETA_VALUES[i])
        #self.cb_reset()
        return

    def cb_newRules( self, i):
        self.engine.randomize_matrix()
        self.updateTable()
        self.cb_reset()
        return
    
    def cb_reset(self):
        self.engine.reset()
        self.viewer.set_colors([PALETTE[t] for t in self.engine.types])
        self.display()

    def display(self):
        if self.contourCb.isChecked(): 
            density = self.engine.density()
            self.viewer.update_contours(density, PALETTE, CONTOUR_LEVEL)

        self.viewer.update_positions(self.engine.positions)

    def cb_paused( self, i):
        self.isPaused = i
        if self.isPaused:
            self.timer.stop()
        else: 
            self.timer.start( TIMEOUT)
        return 

    def cb_timeout(self):
        self.frameCounter += 1
        startTime = time.time()
        self.engine.step()
        t1 = time.time() - startTime
        startTime = time.time()
        self.display()
        t2 = time.time() - startTime
        if self.frameCounter % 10 == 0: 
            self.infoLbl.setText( "frameCounter %d calc %8.5f, display %8.5f" % 
                                  ( self.frameCounter, t1, t2))

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "matplotlib"
    if name not in SHELLS:
        sys.exit(f"Choose one of: {', '.join(SHELLS)}")
    app = QApplication(sys.argv)
    window = MainWindow(name, app = app)
    #window.resize(1000, 800)
    window.show()
    sys.exit(app.exec_())
