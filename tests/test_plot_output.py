from functools import partial

import matplotlib as mpl
from matplotlib import image
from matplotlib import pyplot
import polars as pl
import pytest

from inquiry_lab.visualize.common import plot_count
from inquiry_lab.visualize.common import plot_histogram
from inquiry_lab.visualize.common import plot_scatter
from inquiry_lab.visualize.ml.classifier import plot_calibration_curve
from inquiry_lab.visualize.ml.classifier import plot_roc_curve


@pytest.fixture(
    params=[
        (plot_histogram, {"column": "score", "hue": "label"}),
        (plot_scatter, {"x": "score", "y": "label", "hue": "label"}),
        (plot_count, {"column": "score", "hue": "label"}),
        (plot_roc_curve, {}),
        (plot_calibration_curve, {}),
    ],
    ids=lambda case: case[0].__name__,
)
def save_plot(request):
    plot, columns = request.param
    df = pl.DataFrame({"label": [0, 0, 1, 1], "score": [0.1, 0.4, 0.35, 0.8]})
    return partial(plot, df, **columns)


def test_png_style_is_fixed_without_changing_caller_settings_or_open_figures(
    tmp_path, monkeypatch, save_plot
):
    default_output = tmp_path / "default.png"
    output = tmp_path / "custom.png"
    output.write_bytes(b"old output")
    figures_before = pyplot.get_fignums()
    save_plot(output=default_output)
    monkeypatch.setitem(mpl.rcParams, "backend", "svg")
    with mpl.rc_context(
        {"axes.facecolor": "black", "font.size": 30, "text.usetex": True, "savefig.dpi": 20}
    ):
        assert save_plot(output=str(output)) == output
        assert mpl.rcParams["axes.facecolor"] == "black"
        assert mpl.rcParams["text.usetex"] is True
        assert mpl.rcParams["backend"] == "svg"
    assert pyplot.get_fignums() == figures_before
    assert output.read_bytes() == default_output.read_bytes()
    pixels = image.imread(output)
    assert pixels.shape[:2] == (900, 900)
    assert pixels[:, :, :3].min() < 0.5


def test_unsupported_format_does_not_overwrite_output(tmp_path, save_plot):
    output = tmp_path / "plot.txt"
    output.write_text("keep")
    with pytest.raises(ValueError, match="extension"):
        save_plot(output=output)
    assert output.read_text() == "keep"
