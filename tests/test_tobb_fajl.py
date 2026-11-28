"""Több fájl egymás utáni feldolgozása és a váratlan hibák kezelése (Tk ablak nélkül).

A gui importálása beállítást olvasna és a régi config.dat-ot ÁTHELYEZNÉ, ezért
előtte ideiglenes adatmappára irányítunk és a költöztetést kikapcsoljuk.
"""
import importlib
import sys
import tkinter as tk

import pytest


@pytest.fixture(scope='module')
def gui(tmp_path_factory):
    import filename_utils
    data_dir = tmp_path_factory.mktemp('appdata')
    mp = pytest.MonkeyPatch()
    mp.setenv('APPDATA', str(data_dir))
    mp.setattr(filename_utils, 'migrate_legacy_file', lambda *a, **k: None)
    sys.modules.pop('gui', None)
    module = importlib.import_module('gui')
    yield module
    mp.undo()
    sys.modules.pop('gui', None)


class FakeRoot:
    def __init__(self):
        self.jobs = []
        self.tk = tk.Tcl()

    def after(self, _ms, fn=None):
        self.jobs.append(fn)

    def run(self):
        while self.jobs:
            self.jobs.pop(0)()


class FakeVar:
    def set(self, value):
        self.value = value


def make_app(gui, months=None, outcome=None):
    """App példány a Tk felület nélkül; a process_file csak feljegyzi a fájlt,
    és (mint a valódi folyamat végén) jelzi, hogy végzett."""
    app = object.__new__(gui.App)
    app.root = FakeRoot()
    app._batch = None
    app._last_error_dialog = 0.0
    app._loading_active = False
    app.file_path_var = FakeVar()
    app.logs, app.processed, app.summaries = [], [], []
    app.log = app.logs.append
    months = months or {}
    app._file_month = lambda path: months.get(path)
    app._show_batch_summary = app.summaries.append

    def process_file(path):
        app.processed.append(path)
        status = (outcome or {}).get(path, 'kész')
        if status is not None:
            app.root.after(0, lambda: app._file_done(status))
    app.process_file = process_file
    return app


def test_egy_fajl_osszesito_nelkul(gui):
    app = make_app(gui)
    app.process_files(['a.xlsx'])
    app.root.run()
    assert app.processed == ['a.xlsx'] and app.summaries == [] and app._batch is None


def test_tobb_fajl_honap_szerint_sorban(gui):
    months = {'okt.xlsx': '2026-10', 'szept.xlsx': '2026-09', 'nemtudni.xlsx': None,
              'szept_b.xlsx': '2026-09'}
    app = make_app(gui, months)
    app.process_files(['okt.xlsx', 'nemtudni.xlsx', 'szept.xlsx', 'szept_b.xlsx'])
    app.root.run()
    assert app.processed == ['szept.xlsx', 'szept_b.xlsx', 'okt.xlsx', 'nemtudni.xlsx']
    assert app.summaries == [[(p, 'kész') for p in app.processed]]
    assert app._batch is None


def test_megszakitott_fajl_utan_folytatja(gui):
    app = make_app(gui, outcome={'a.xlsx': 'kihagyva', 'b.xlsx': 'hiba'})
    app.process_files(['a.xlsx', 'b.xlsx', 'c.xlsx'])
    app.root.run()
    assert app.processed == ['a.xlsx', 'b.xlsx', 'c.xlsx']
    assert app.summaries[0] == [('a.xlsx', 'kihagyva'), ('b.xlsx', 'hiba'), ('c.xlsx', 'kész')]


def test_nem_excel_fajlok_kihagyva(gui, tmp_path):
    app = make_app(gui)
    folder = tmp_path / 'mappa'
    folder.mkdir()
    app.process_files(['a.xlsx', 'jegyzet.txt', str(folder), 'B.XLSX'])
    app.root.run()
    assert app.processed == ['a.xlsx', 'B.XLSX']
    assert sum('Kihagyva' in line for line in app.logs) == 2


def test_futas_kozben_behuzott_fajl_a_sor_vegere_kerul(gui):
    app = make_app(gui, outcome={'a.xlsx': None})  # az 'a' még fut (nem jelzett vissza)
    app.process_files(['a.xlsx'])
    app.process_files(['b.xlsx', 'c.xlsx'])
    assert app.processed == ['a.xlsx'] and app._batch['total'] == 3
    app._file_done('kész')
    app.root.run()
    assert app.processed == ['a.xlsx', 'b.xlsx', 'c.xlsx']
    assert len(app.summaries[0]) == 3


def test_behuzas_szokozos_es_tobb_fajllal(gui):
    app = make_app(gui)
    seen = []
    app.process_files = seen.extend
    app._on_drop(type('E', (), {'data': '{C:/a mappa/Séd OKTÓBER.xlsx} C:/b.xlsx'})())
    assert seen == ['C:/a mappa/Séd OKTÓBER.xlsx', 'C:/b.xlsx']


def test_varatlan_hiba_leallitja_a_sort_es_szol(gui, monkeypatch):
    app = make_app(gui, outcome={'a.xlsx': None})
    hidden, asked = [], []
    app._loading_active = True
    app.hide_loading = lambda: hidden.append(True)
    monkeypatch.setattr(gui.messagebox, 'askyesno', lambda *a, **k: asked.append(a) or False)
    app.process_files(['a.xlsx', 'b.xlsx'])
    app.report_unexpected('teszt', RuntimeError('hoppá'))
    app.report_unexpected('teszt', RuntimeError('még egy'))  # 3 mp-en belül: nincs új ablak
    app.root.run()
    assert hidden and app._batch is None and app.processed == ['a.xlsx']
    assert len(asked) == 1 and 'hoppá' in asked[0][1]
    stop = [line for line in app.logs if 'leállt' in line]
    assert len(stop) == 1 and 'b.xlsx' in stop[0] and 'a.xlsx' not in stop[0]


def test_osszesito_figyelmeztetessel_kesz_is_kesz(gui, monkeypatch):
    shown = []
    monkeypatch.setattr(gui.messagebox, 'showinfo', lambda t, m: shown.append(('info', t, m)))
    monkeypatch.setattr(gui.messagebox, 'showwarning', lambda t, m: shown.append(('warn', t, m)))
    app = object.__new__(gui.App)
    app.log = lambda *_: None
    app._show_batch_summary([('a.xlsx', 'kész'), ('b.xlsx', 'kész, figyelmeztetéssel')])
    app._show_batch_summary([('a.xlsx', 'kész'), ('b.xlsx', 'hiba')])
    assert shown[0][:2] == ('info', 'Kész') and shown[0][2].count('✔') == 2
    assert shown[1][0] == 'warn' and '• b.xlsx — hiba' in shown[1][2]


def test_tk_hiba_a_naploba_kerul(gui, monkeypatch):
    import error_log
    app = make_app(gui)
    logged, reported = [], []
    monkeypatch.setattr(error_log, 'log_exception', lambda ctx, exc: logged.append((ctx, exc)))
    app.report_unexpected = lambda ctx, exc: reported.append(exc)
    try:
        raise ValueError('gombhiba')
    except ValueError as e:
        exc = e
    app._on_tk_exception(ValueError, exc, exc.__traceback__)
    assert logged[0][1] is exc and reported == [exc]
