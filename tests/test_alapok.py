"""Verziószám, azonosítók és a régi formátumú törlés alapesetei."""
import normalize
import version


def _taj(first8):
    total = sum(int(first8[i]) * (3 if i % 2 == 0 else 7) for i in range(8))
    return first8 + str(total % 10)


def _ado(first9):
    check = sum(int(first9[i]) * (i + 1) for i in range(9)) % 11
    return first9 + str(check)


def test_verzio_osszehasonlitas():
    assert version.is_newer('2026.11.28', '2026.11.02')
    assert version.is_newer('2026.11.02.1', '2026.11.02')
    assert not version.is_newer('2026.11.02.0', '2026.11.02')
    assert not version.is_newer('v2026.11.02.', '2026.11.02')
    assert version.parse_version('elrontott') == [0]


def test_taj_alak_es_ellenorzoszam():
    taj = _taj('12345678')
    assert normalize.normalize_taj(f'{taj[:3]} {taj[3:6]}.{taj[6:]}') == f'{taj[:3]}-{taj[3:6]}-{taj[6:]}'
    assert normalize.valid_taj(taj)
    assert not normalize.valid_taj(taj[:8] + str((int(taj[8]) + 1) % 10))
    assert normalize.normalize_taj('nem szám') == 'nem szám'


def test_adoazonosito_ellenorzoszam():
    for first9 in ('812345678', '800000001', '876543210'):
        ado = _ado(first9)
        if ado.endswith('10'):  # a 10-es maradék érvénytelen azonosító
            continue
        assert normalize.valid_adoazonosito(ado)
    assert not normalize.valid_adoazonosito('7123456789')  # nem 8-cal kezdődik
    assert not normalize.valid_adoazonosito('81234')
