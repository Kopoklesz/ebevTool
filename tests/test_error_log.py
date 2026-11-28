"""Hibanapló: fájlba írás, API-kulcs kitakarás, kezeletlen hibák elkapása."""
import os
import sys
import threading

import pytest

import error_log


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    monkeypatch.setenv('APPDATA', str(tmp_path))
    # minden teszt friss naplóval (a modul a loggert gyorsítótárazza)
    logger = error_log.logging.getLogger('ebevtool')
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    monkeypatch.setattr(error_log, '_logger', None)
    yield tmp_path / 'ebevTool' / 'error.log'
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()


def read(path):
    for h in error_log.get_logger().handlers:
        h.flush()
    return path.read_text(encoding='utf-8')


def test_api_kulcs_kitakarva():
    text = "HTTPSConnectionPool: /v1/accounts:signUp?key=AIzaSyTitok123&x=1 'key=abc'"
    out = error_log.scrub(text)
    assert 'AIzaSyTitok123' not in out and 'abc' not in out
    assert 'key=***&x=1' in out


def test_hiba_hivasi_lanccal_a_fajlba(log_file):
    def belso():
        raise ValueError('rossz érték ?key=TITOK')
    try:
        belso()
    except ValueError as e:
        error_log.log_exception('Feldolgozás', e)
    text = read(log_file)
    assert 'Feldolgozás: ValueError: rossz érték' in text
    assert 'in belso' in text           # a hívási lánc is benne van
    assert 'TITOK' not in text
    assert f'v{error_log.__version__}' in text


def test_kezeletlen_hiba_hattérszalon(log_file, monkeypatch):
    seen = []
    monkeypatch.setattr(sys, 'excepthook', sys.excepthook)
    monkeypatch.setattr(threading, 'excepthook', threading.excepthook)
    error_log.install(lambda ctx, exc: seen.append((ctx, exc)))

    def worker():
        raise RuntimeError('szálhiba')
    t = threading.Thread(target=worker, name='proba')
    t.start()
    t.join()
    assert seen and isinstance(seen[0][1], RuntimeError) and 'proba' in seen[0][0]
    text = read(log_file)
    assert 'Indítás' in text and 'szálhiba' in text


def test_napló_hibája_nem_akasztja_meg(monkeypatch):
    monkeypatch.setattr(error_log, '_logger', None)
    monkeypatch.setattr(error_log, 'log_path', lambda: os.path.join('Z:\\nincs\\ilyen', 'x', 'error.log'))
    error_log.log_exception('x', ValueError('y'))  # nem dob kivételt
    error_log.info('z')
