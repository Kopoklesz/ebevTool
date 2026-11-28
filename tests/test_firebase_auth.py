"""A Firebase belépési token megújítása (hálózat nélkül, ál-sessionnel)."""
import time

import pytest
from cryptography.fernet import Fernet

import firebase_store
from firebase_store import FirebaseError, FirebaseStore


class FakeResponse:
    def __init__(self, status, data=None, text=''):
        self.status_code = status
        self._data = data if data is not None else {}
        self.text = text

    @property
    def ok(self):
        return 200 <= self.status_code < 300

    def json(self):
        return self._data

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f'HTTP {self.status_code}')


class FakeSession:
    """signUp / token-frissítés / Firestore: a Firestore csak az 'érvényes'
    tokenekre válaszol, a többire 401."""

    def __init__(self):
        self.calls = []
        self.valid = set()
        self.counter = 0
        self.refresh_fails = False
        self.signup_fails = False

    def _new_token(self, prefix):
        self.counter += 1
        token = f'{prefix}{self.counter}'
        self.valid.add(token)
        return token

    def post(self, url, json=None, data=None, timeout=None):
        if 'accounts:signUp' in url:
            self.calls.append('signup')
            if self.signup_fails:
                return FakeResponse(500)
            return FakeResponse(200, {'idToken': self._new_token('id'), 'refreshToken': 'r1',
                                      'expiresIn': '3600'})
        if 'securetoken' in url:
            self.calls.append('refresh')
            if self.refresh_fails or data.get('refresh_token') != 'r1':
                return FakeResponse(400)
            return FakeResponse(200, {'id_token': self._new_token('rid'), 'refresh_token': 'r1',
                                      'expires_in': '3600'})
        raise AssertionError(url)

    def request(self, method, url, headers=None, timeout=None, **kwargs):
        token = headers['Authorization'].split(' ', 1)[1]
        self.calls.append(f'{method} {token}')
        if token not in self.valid:
            return FakeResponse(401, text='UNAUTHENTICATED')
        return FakeResponse(200, {'name': 'x', 'fields': {}})


@pytest.fixture
def store():
    s = FirebaseStore('kulcs', 'projekt', Fernet.generate_key())
    s.session = FakeSession()
    return s


def test_elso_hivas_belep_utana_ujrahasznal(store):
    store._request('GET', 'a/b')
    store._request('GET', 'a/c')
    assert store.session.calls == ['signup', 'GET id1', 'GET id1']


def test_lejarat_elott_megujit_ugyanazzal_a_felhasznaloval(store):
    store._request('GET', 'a/b')
    store.token_expires_at = time.time() + 60  # a ráhagyáson belül
    store._request('GET', 'a/b')
    assert store.session.calls == ['signup', 'GET id1', 'refresh', 'GET rid2']


def test_401_utan_megujit_es_megismetli(store):
    store._request('GET', 'a/b')
    store.session.valid.discard('id1')  # a szerver szerint lejárt
    assert store._request('GET', 'a/b') is not None
    assert store.session.calls == ['signup', 'GET id1', 'GET id1', 'refresh', 'GET rid2']


def test_commit_is_megismetlodik_401_utan(store):
    store._request('GET', 'a/b')
    store.session.valid.discard('id1')
    store._commit([{'delete': 'x'}])
    assert store.session.calls[-3:] == ['POST id1', 'refresh', 'POST rid2']


def test_sikertelen_frissites_utan_uj_belepes(store):
    store._request('GET', 'a/b')
    store.session.refresh_fails = True
    store.session.valid.discard('id1')
    store._request('GET', 'a/b')
    assert store.session.calls[-3:] == ['refresh', 'signup', 'GET id2']


def test_ha_a_belepes_sem_megy_ertheto_hiba(store):
    store.session.signup_fails = True
    with pytest.raises(FirebaseError, match='bejelentkezés'):
        store._request('GET', 'a/b')


def test_hianyzo_lejarat_eseten_egy_ora():
    s = FirebaseStore('k', 'p', Fernet.generate_key())
    s._store_token('t', None, None)
    assert 3500 < s.token_expires_at - time.time() <= 3600
    assert firebase_store.TOKEN_REFRESH_MARGIN < 3600
