from nucleo import version as v


def test_version_de_carpeta_empaquetada(settings, tmp_path, client, db):
    (tmp_path / "VERSION.txt").write_text("19/11/2026 11:40 - 38410e6\n", encoding="utf-8")
    settings.BASE_DIR = tmp_path
    v.version.cache_clear()
    try:
        html = client.get("/horaxhora/tablero/").content.decode()
        assert "Versión 19/11/2026 11:40 - 38410e6" in html
        assert str(tmp_path) in html
    finally:
        v.version.cache_clear()


def test_version_en_desarrollo_lee_commit_de_git(settings, tmp_path):
    (tmp_path / ".git" / "refs" / "heads").mkdir(parents=True)
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/feat/x\n")
    (tmp_path / ".git" / "refs" / "heads" / "feat").mkdir()
    (tmp_path / ".git" / "refs" / "heads" / "feat" / "x").write_text("38410e6abcdef\n")
    settings.BASE_DIR = tmp_path
    v.version.cache_clear()
    try:
        assert v.version() == "en desarrollo · 38410e6"
    finally:
        v.version.cache_clear()


def test_version_sin_git_ni_archivo(settings, tmp_path):
    settings.BASE_DIR = tmp_path
    v.version.cache_clear()
    try:
        assert v.version() == "en desarrollo"
    finally:
        v.version.cache_clear()
