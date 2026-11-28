"""A háttérszálon keletkező hibák eljutnak-e a felhasználóhoz.

A Python 3 az `except ... as e:` blokk végén törli az `e` nevet. Egy olyan
lambda, ami később fut le (pl. `root.after(0, lambda: ...e)`), ezért nem a
hibát kapja, hanem NameError-t dob — a hibaüzenet elveszik, a „Betöltés...”
képernyő beragad. A gui.py-t nem importáljuk (importáláskor beállítást
olvas/költöztet), hanem a forrását vizsgáljuk.
"""
import ast
import os

from conftest import ROOT


def _lambda_uses_name_unbound(lam, name):
    params = {a.arg for a in lam.args.args + lam.args.kwonlyargs}
    if lam.args.vararg:
        params.add(lam.args.vararg.arg)
    if lam.args.kwarg:
        params.add(lam.args.kwarg.arg)
    if name in params:
        return False
    return any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(lam.body))


def _offenders(source, filename):
    found = []
    for node in ast.walk(ast.parse(source, filename)):
        if isinstance(node, ast.ExceptHandler) and node.name:
            for stmt in node.body:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Lambda) and _lambda_uses_name_unbound(sub, node.name):
                        found.append(f'{filename}:{sub.lineno}')
    return found


def test_nincs_elveszo_kivetel_lambdaban():
    offenders = []
    for name in sorted(os.listdir(ROOT)):
        if name.endswith('.py'):
            with open(os.path.join(ROOT, name), encoding='utf-8') as f:
                offenders += _offenders(f.read(), name)
    assert offenders == [], 'except-változót használó lambda (használj lambda err=e: ...):\n' + '\n'.join(offenders)


def test_az_ellenorzes_felismeri_a_hibas_mintat():
    bad = 'try:\n    x()\nexcept Exception as e:\n    after(0, lambda: done(None, e))\n'
    good = 'try:\n    x()\nexcept Exception as e:\n    after(0, lambda err=e: done(None, err))\n'
    assert _offenders(bad, 'bad.py') == ['bad.py:4']
    assert _offenders(good, 'good.py') == []


def test_a_minta_valoban_elveszti_a_hibat():
    callbacks = []
    try:
        raise ValueError('hálózati hiba')
    except Exception as e:
        callbacks.append(lambda: e)          # hibás minta
        callbacks.append(lambda err=e: err)  # javított minta
    try:
        callbacks[0]()
        lost = False
    except NameError:
        lost = True
    assert lost
    assert str(callbacks[1]()) == 'hálózati hiba'
