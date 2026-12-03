import matplotlib.axes, matplotlib.text
import wx
import wx.lib.dialogs
from matplotlib.backends.backend_wxagg import FigureCanvasWxAgg as FigureCanvas
from matplotlib.figure import Figure
from pyarrow.lib import Sequence

from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class ImagePanel(wx.Panel):
    def __init__(self, parent: wx.Window):
        self.axes: list[matplotlib.axes.Axes] = []
        self.texts: list[matplotlib.text.Text] = []
        super().__init__(parent, -1, style=wx.SUNKEN_BORDER)
        self.figure = Figure()
        self.canvas = FigureCanvas(self, -1, self.figure)
        self.sizer = wx.BoxSizer(wx.VERTICAL)
        self.sizer.Add(self.canvas, 1, wx.LEFT | wx.TOP | wx.GROW)
        self.SetSizer(self.sizer)
        self.Fit()
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_SIZE, self.on_size)

    def on_paint(self, event: wx.Event) -> None:
        if len(self.axes) < 2:
            logger.debug("axes<2: %s", self.axes)
            return
        # logger.debug("on_paint: %s", self)
        try:
            self.canvas.draw()
        except AttributeError as err:
            logger.debug("on_paint: skipping %s", err)

    def on_size(self, event: wx.Event) -> None:
        self.Refresh()
        self.Update()
        event.Skip()

    def updateImage(self) -> None:
        """
        Switching to a toggle method so there will always be only 2 cameras at a time
        """
        column_count = 2
        row_pos = 0.005
        row_inc = 0.5
        self.figure.clear()
        self.axes = []
        self.figure.patch.set_facecolor("none")
        props = {
            "boxstyle": "square",
            "facecolor": (0.8, 0.8, 0.8),
            "edgecolor": (0.1, 0.1, 0.1),
            "alpha": 0.75,
        }
        self.texts = []
        for idx in range(column_count):
            axis = self.figure.add_subplot(1, column_count, idx + 1, frameon=True)
            self.axes.append(axis)
            axis.set_position((row_pos, 0.005, 0.49, 0.99))
            row_pos += row_inc
            axis.xaxis.set_visible(False)
            axis.yaxis.set_visible(False)
            self.texts.append(
                axis.text(
                    5,
                    5,
                    str(idx),
                    fontsize=8,
                    color=(0.9, 0.9, 0.9),
                    verticalalignment="top",
                    bbox=props,
                )
            )
        # self.canvas.draw()
        self.Refresh()
        self.Update()

    def update_names(self, cam_name_list: list[str]) -> None:
        for index, axis in enumerate(self.axes):
            cam_name = cam_name_list[index] if index < len(cam_name_list) else f"cam{index}"
            self.texts[index].remove()
            props = {
                "boxstyle": "square",
                "facecolor": (0.1, 0.1, 0.1),
                "edgecolor": (0.1, 0.1, 0.1),
                "alpha": 0.75,
            }
            self.texts[index] = axis.text(
                5,
                5,
                cam_name,
                fontsize=8,
                color=(0.9, 0.9, 0.9),
                verticalalignment="top",
                bbox=props,
            )
        # self.canvas.draw()
        self.Refresh()
        self.Update()

    def draw(self):
        # logger.debug("draw called")
        self.Refresh()  # not entirely sure which one is really needed
        self.Update()

    def reset_sizing(self):
        logger.debug("reset_resizing called")
        self.canvas.ClearBackground()
        # try:
        #     self.canvas.draw()
        # except AttributeError as err:
        #     # most likely:
        #     # "AttributeError: ‘NoneType’ object has no attribute ‘dpi’"
        #     logger.debug("silencing attribute error from canvas.draw(): %s", err)
        self.Refresh()
        self.Update()
