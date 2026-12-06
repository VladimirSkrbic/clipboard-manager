import os

import pytest

from clipboard_manager.win32.crypto import AesGcm, CryptoError, dpapi_protect, dpapi_unprotect


@pytest.fixture
def aes():
    cipher = AesGcm(os.urandom(32))
    yield cipher
    cipher.close()


@pytest.mark.parametrize("size", [0, 1, 15, 16, 17, 1000, 3_000_000])
def test_round_trip(aes, size):
    data = os.urandom(size)
    blob = aes.encrypt(data, b"ctx")
    assert len(blob) == 1 + 12 + 16 + size
    assert aes.decrypt(blob, b"ctx") == data


def test_nonce_is_random(aes):
    assert aes.encrypt(b"same") != aes.encrypt(b"same")


def test_wrong_context_fails(aes):
    blob = aes.encrypt(b"secret", b"a")
    with pytest.raises(CryptoError):
        aes.decrypt(blob, b"b")


def test_tampering_fails(aes):
    blob = bytearray(aes.encrypt(b"secret value"))
    blob[-1] ^= 1
    with pytest.raises(CryptoError):
        aes.decrypt(bytes(blob))


def test_wrong_key_fails(aes):
    blob = aes.encrypt(b"secret")
    other = AesGcm(os.urandom(32))
    with pytest.raises(CryptoError):
        other.decrypt(blob)
    other.close()


def test_dpapi_round_trip():
    key = os.urandom(32)
    protected = dpapi_protect(key)
    assert key not in protected
    assert dpapi_unprotect(protected) == key


def test_dpapi_rejects_garbage():
    with pytest.raises(CryptoError):
        dpapi_unprotect(b"not a dpapi blob")
