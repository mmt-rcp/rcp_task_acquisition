import numpy as np
from PySide6 import QtWidgets

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.lines import Line2D

from rcp_task_acquisition.utils import config, constants
from rcp_task_acquisition.utils.constants import COLORS, PLOT_CONSTANTS, LINE_STYLES, PLOT_LENGTH
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)

white_color = (0.09, 0.09, 0.09)


class LabJackStreamWidget(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.color_index = 0
        self.x_size = PLOT_LENGTH
        self.lines: list[Line2D] = []
        self.constants: list[Line2D] = []
        self._legend: Legend | None = None
        self.legend_lines: list[Line2D] = []
        self.legend_labels: list[str] = []
        self.test_legend_lines: list[Line2D] = []
        self.test_lines: list[Line2D] = []
        self.test_focus: Line2D | None = None
        self.test_legend_labels: list[str] = []
        self.hardware_indices: list[int] = [-1] * 3
        #
        self.white_space = 5
        self.button_width = 150
        self.constants_step = 2
        #
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        self.figure = Figure(figsize=(4, 4))
        self.figure.patch.set_facecolor((0.8, 0.8, 0.8))
        canvas = self.canvas = FigureCanvas(self.figure)
        canvas.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        layout.addWidget(canvas, stretch=0)

        axes = self.axes = self.figure.add_subplot(1, 1, 1)
        # 6% left/right margin (matches wxPython), 14% bottom margin for ticks + "Seconds"
        axes.set_position((0.06, 0.14, 0.88, 0.82))

        # get_xaxis_transform(): x is in data units (0..80000), y is in axes fraction (0 = bottom edge)
        xaxis_trans = axes.get_xaxis_transform()

        # Draw the custom X-axis bar right at the bottom edge of the axes (y = 0)
        # with ticks extending slightly downward (-0.015 in axes fraction, or use pixel offsets)
        axes.plot(
            [0, 0, 40000, 40000, np.nan, 40000, 80000, 80000],
            [-0.015, 0, 0, -0.015, np.nan, 0, 0, -0.015],
            transform=xaxis_trans,
            clip_on=False,
            color=white_color,
            lw=1,
        )
        # Anchor "0", "1", "2" and "Seconds" at fixed point offsets below y = 0 of the axes
        axes.annotate(
            "0",
            xy=(0, 0),
            xycoords=xaxis_trans,
            xytext=(0, -8),
            textcoords="offset points",
            ha="center",
            va="top",
            color=white_color,
        )
        axes.annotate(
            "1",
            xy=(40000, 0),
            xycoords=xaxis_trans,
            xytext=(0, -8),
            textcoords="offset points",
            ha="center",
            va="top",
            color=white_color,
        )
        axes.annotate(
            "2",
            xy=(80000, 0),
            xycoords=xaxis_trans,
            xytext=(0, -8),
            textcoords="offset points",
            ha="center",
            va="top",
            color=white_color,
        )
        axes.annotate(
            "Seconds",
            xy=(40000, 0),
            xycoords=xaxis_trans,
            xytext=(0, -24),
            textcoords="offset points",
            ha="center",
            va="top",
            color=white_color,
        )

        # Now ylim only governs your actual signal data (-1 to 15), completely decoupled from the X-axis!
        axes.set_ylim(-2, 15)
        axes.set_autoscaley_on(False)
        axes.set_xlim(0, 80000)
        axes.set_autoscalex_on(False)
        axes.set_frame_on(False)
        axes.invert_xaxis()
        axes.yaxis.set_visible(False)
        axes.xaxis.set_visible(False)
        self._create_plot()

    def draw(self) -> None:
        self.figure.canvas.draw()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        height = max(self.height(), 1)
        # Keep a constant 48px bottom margin for the ticks, "2 / 1 / 0", and "Seconds"
        bottom_frac = min(62.0 / height, 0.5)
        top_margin = 0.04
        self.axes.set_position((0.06, bottom_frac, 0.88, max(1.0 - bottom_frac - top_margin, 0.1)))
        self.canvas.draw_idle()

    def _apply_legend(self):
        prev = self._legend
        if prev is not None:
            prev.remove()
        legend = self.axes.legend(
            self.legend_lines,
            self.legend_labels,
            loc="upper left",
            bbox_to_anchor=(0.0, 1.0),
            bbox_transform=self.figure.transFigure,
            borderaxespad=0,
            borderpad=0.3,  # Tightens inner padding inside the box
            fancybox=False,  # Sharp 90-degree corners instead of rounded corners
            framealpha=1.0,  # Solid background fill matching wxPython
            fontsize=8,
            labelcolor=(0.1, 0.1, 0.1),
            edgecolor=(0.9, 0.9, 0.9),
            facecolor=(0.9, 0.9, 0.9),
        )
        self._legend = legend
        return legend

    def _create_plot(self) -> None:
        axes = self.axes
        arr_size = self.x_size
        y_coords = list(np.array([np.nan] * arr_size))
        x_coords = list(np.arange(0, arr_size))

        self._plot_constants(arr_size)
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
        self._apply_legend()
        self.canvas.draw_idle()

    def _plot_constants(self, arr_size: int) -> None:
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

    def update_all_labels(self, labels: list[str]):
        logger.debug("updating all labels %s -> %s", self.legend_labels, labels)
        for idx, label in enumerate(labels):
            if idx >= len(self.legend_labels):
                logger.warning("update_streams: received more labels than available legend")
                break
            self.legend_labels[idx] = label
        self._apply_legend()

    def _reset_legends_plots(self):
        for plot in self.lines:
            plot.set_visible(False)

        self.test_legend_labels = self.test_legend_labels[: len(self.constants)]
        self.test_legend_lines = self.test_legend_lines[: len(self.constants)]
        self.color_index -= len(self.test_lines)
        for line in list(self.test_lines):
            line.remove()
        test_focus_plot = self.test_focus
        if test_focus_plot is not None:
            test_focus_plot.remove()
        self.test_lines = []

    def update_cam_names(self, arr_size: int, cam_names: list[str]) -> None:
        self._reset_legends_plots()

        for name in cam_names:
            x_coords = np.linspace(0, self.x_size, num=arr_size)
            y_coords = list(np.full(arr_size, np.nan))
            (plot,) = self.axes.plot(
                x_coords, y_coords, lw=1, color=COLORS[self.color_index], label=f"_{name}"
            )

            self.test_legend_lines.append(Line2D([], [], lw=1, color=COLORS[self.color_index]))
            self.test_legend_labels.append(name)
            self.test_lines.append(plot)
            self.color_index += 1
        (plot,) = self.axes.plot(
            list(np.arange(0, self.x_size)),
            list(np.full(self.x_size, 0.5)),
            color="white",
            lw=1,
            label="_Goal Focus",
        )
        self.test_legend_lines.append(Line2D([], [], lw=1, color="white"))
        self.test_legend_labels.append("Goal Setting")
        self.test_focus = plot
        plot.set_visible(False)
        self.canvas.draw_idle()

    def update_yaxis(self, y_points, index: int, min_old: float, max_old: float) -> None:
        if index == -1:
            return
        assert 0 <= index < len(self.lines)
        # logger.debug("update_yaxis: %s %s: %s", index, self.hardware[index], y_points)
        plot = self.lines[index]
        min_new = -1
        max_new = 7
        # y_points = np.array(y_points)
        y_points = (((y_points - min_old) * (max_new - min_new)) / (max_old - min_old)) + min_new
        plot.set_ydata(y_points)
        plot.set_visible(True)

    def update_constants(self, y_points, index: int, min_old, max_old) -> None:
        # calculating a new scale for the constants so that they will show up
        # on the top half of the graph, and then plotting them
        max_new = 15 - (index * self.constants_step)
        min_new = 15 - (index * self.constants_step + self.constants_step)
        # y_points = np.array(y_points)
        y_points = (((y_points - min_old) * (max_new - min_new)) / (max_old - min_old)) + min_new
        # logger.debug("update_constants: idx=%s %s %s %s", index, min_new, max_new, y_points)
        self.constants[index].set_ydata(y_points)

    def set_visible_const(self, index: int, is_visible: bool = True) -> None:
        self.constants[index].set_visible(is_visible)
