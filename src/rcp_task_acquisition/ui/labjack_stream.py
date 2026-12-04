import numpy as np
from PySide6 import QtWidgets

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from rcp_task_acquisition.utils.constants import COLORS, PLOT_CONSTANTS, LINE_STYLES, PLOT_LENGTH

white_color = (0.09, 0.09, 0.09)  # (0.9,0.9,0.9)


class LabJackStreamCanvas(FigureCanvasQTAgg):
    def __init__(self, parent=None, width=4, height=4, dpi=100):
        fig = Figure(figsize=(width, height))
        self.axes = fig.add_subplot(111)
        super().__init__(fig)
        # self.figure.patch.set_facecolor((0.8, 0.8, 0.8))


class LabJackStreamWidget(QtWidgets.QWidget):
    def __init__(self, parent=None, *, arr_size=PLOT_LENGTH):
        super().__init__()
        self.color_index = 0
        self.constants: list[
            Line2D
        ] = []  # looks to be this, result of (plot,) = self.axes.plot(..)
        self.legend_lines: list[Line2D] = []
        self.legend_labels: list[str] = []
        self.test_legend_lines: list[Line2D] = []
        self.test_legend_labels: list[str] = []
        self.hardware: list[str] = []
        self.hardware_indices: list[int] = [-1] * 3
        #
        self.canvas = LabJackStreamCanvas(self)
        # self.figure = Figure(figsize=(4, 4))
        self.figure = self.canvas.figure
        self.figure.patch.set_facecolor((0.8, 0.8, 0.8))
        # creating own x axis with a line/text so there is more control
        # axes = self.axes = self.figure.add_subplot(1, 1, 1)
        axes = self.axes = self.canvas.axes
        axes.set_position((0.01, 0.25, 0.98, 0.7))
        (_plot,) = axes.plot(
            [0, 0, 40000, 40000, np.nan, 40000, 80000, 80000],
            [-2.25, -2, -2, -2.25, np.nan, -2, -2, -2.25],
            color=white_color,
            lw=1,
        )
        axes.text(0, -4, "0", ha="center", color=white_color)
        axes.text(40000, -4, "1", ha="center", color=white_color)
        axes.text(80000, -4, "2", ha="center", color=white_color)
        axes.text(40000, -6, "Seconds", ha="center", color=white_color)
        axes.set_ylim(-10, 15)
        axes.set_frame_on(False)
        axes.invert_xaxis()
        axes.yaxis.set_visible(False)

        # def _create_plot(self, arr_size: int) -> None:
        self.lines = []
        self.x_size = arr_size
        y_coords = list(np.array([np.nan] * arr_size))
        x_coords = list(np.arange(0, arr_size))

        self.plot_constants(arr_size)
        for index, lj_input in enumerate(self.hardware_indices):
            (plot,) = axes.plot(x_coords, y_coords, color=COLORS[self.color_index], lw=1)
            self.legend_lines.append(Line2D([], [], color=COLORS[self.color_index], lw=1))
            self.legend_labels.append("")
            self.lines.append(plot)
            self.color_index += 1
        # self.axes.legend(loc="upper left", fontsize=8, labelcolor=(0.9,0.9,0.9),
        # edgecolor=(0.9,0.9,0.9), facecolor=(0.1, 0.1, 0.1))
        for constant in self.constants:
            constant.set_visible(False)
        axes.legend(
            self.legend_lines,
            self.legend_labels,
            loc="upper right",
            fontsize=8,
            labelcolor=(0.9, 0.9, 0.9),
            edgecolor=(0.9, 0.9, 0.9),
            facecolor=(0.1, 0.1, 0.1),
            bbox_to_anchor=(-0.01, -0.01, 1.09, 1.09),
        )
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)

    def plot_constants(self, arr_size: int) -> None:

        y_coords = list(np.array([np.nan] * arr_size))
        x_coords = list(np.arange(0, arr_size))
        line_weight = 1
        for index, _ in enumerate(PLOT_CONSTANTS):
            (plot,) = self.axes.plot(
                x_coords,
                y_coords,
                label=PLOT_CONSTANTS[index],
                color=COLORS[self.color_index],
                linestyle=LINE_STYLES[index],
                lw=line_weight,
            )
            self.legend_lines.append(
                Line2D(
                    [],
                    [],
                    color=COLORS[self.color_index],
                    linestyle=LINE_STYLES[index],
                    lw=line_weight,
                )
            )
            self.test_legend_lines.append(
                Line2D(
                    [],
                    [],
                    color=COLORS[self.color_index],
                    linestyle=LINE_STYLES[index],
                    lw=line_weight,
                )
            )
            self.test_legend_labels.append(PLOT_CONSTANTS[index])
            self.legend_labels.append(PLOT_CONSTANTS[index])
            self.color_index += 1
            # line_weight+=0.5
            self.constants.append(plot)
