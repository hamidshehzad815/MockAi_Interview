import app


def test_package_has_version() -> None:
    assert isinstance(app.__version__, str)
    assert app.__version__
