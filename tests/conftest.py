import pytest


@pytest.fixture
def saved_figures(monkeypatch):
    from matplotlib.figure import Figure

    figures = []
    savefig = Figure.savefig

    def capture(figure, *args, **kwargs):
        result = savefig(figure, *args, **kwargs)
        figures.append(figure)
        return result

    monkeypatch.setattr(Figure, "savefig", capture)
    return figures
