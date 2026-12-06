"""Encryption with Windows built-ins only.

- DPAPI (CryptProtectData, current-user scope) protects the data key at rest.
- AES-256-GCM through Windows CNG (bcrypt.dll) encrypts the content.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
from ctypes import wintypes

crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
bcrypt = ctypes.WinDLL("bcrypt")
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

CRYPTPROTECT_UI_FORBIDDEN = 0x1
DPAPI_ENTROPY = b"ClipboardManager.v1"

KEY_SIZE = 32
NONCE_SIZE = 12
TAG_SIZE = 16
BLOB_VERSION = 1
BCRYPT_AUTH_MODE_INFO_VERSION = 1


class CryptoError(Exception):
    pass


class DATA_BLOB(ctypes.Structure):  # noqa: N801 (Win32 name)
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


class BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO(ctypes.Structure):  # noqa: N801 (Win32 name)
    _fields_ = [
        ("cbSize", wintypes.ULONG),
        ("dwInfoVersion", wintypes.ULONG),
        ("pbNonce", ctypes.c_void_p),
        ("cbNonce", wintypes.ULONG),
        ("pbAuthData", ctypes.c_void_p),
        ("cbAuthData", wintypes.ULONG),
        ("pbTag", ctypes.c_void_p),
        ("cbTag", wintypes.ULONG),
        ("pbMacContext", ctypes.c_void_p),
        ("cbMacContext", wintypes.ULONG),
        ("cbAAD", wintypes.ULONG),
        ("cbData", ctypes.c_ulonglong),
        ("dwFlags", wintypes.ULONG),
    ]


crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    wintypes.LPCWSTR,
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
crypt32.CryptProtectData.restype = wintypes.BOOL
crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
crypt32.CryptUnprotectData.restype = wintypes.BOOL
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p

_HANDLE = ctypes.c_void_p
bcrypt.BCryptOpenAlgorithmProvider.argtypes = [
    ctypes.POINTER(_HANDLE),
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.ULONG,
]
bcrypt.BCryptOpenAlgorithmProvider.restype = ctypes.c_long
bcrypt.BCryptSetProperty.argtypes = [
    _HANDLE,
    wintypes.LPCWSTR,
    ctypes.c_void_p,
    wintypes.ULONG,
    wintypes.ULONG,
]
bcrypt.BCryptSetProperty.restype = ctypes.c_long
bcrypt.BCryptGenerateSymmetricKey.argtypes = [
    _HANDLE,
    ctypes.POINTER(_HANDLE),
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.c_void_p,
    wintypes.ULONG,
    wintypes.ULONG,
]
bcrypt.BCryptGenerateSymmetricKey.restype = ctypes.c_long
_crypt_args = [
    _HANDLE,
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.POINTER(wintypes.ULONG),
    wintypes.ULONG,
]
bcrypt.BCryptEncrypt.argtypes = _crypt_args
bcrypt.BCryptEncrypt.restype = ctypes.c_long
bcrypt.BCryptDecrypt.argtypes = _crypt_args
bcrypt.BCryptDecrypt.restype = ctypes.c_long
bcrypt.BCryptDestroyKey.argtypes = [_HANDLE]
bcrypt.BCryptDestroyKey.restype = ctypes.c_long
bcrypt.BCryptCloseAlgorithmProvider.argtypes = [_HANDLE, wintypes.ULONG]
bcrypt.BCryptCloseAlgorithmProvider.restype = ctypes.c_long


def _blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_protect(data: bytes) -> bytes:
    data_in, _keep1 = _blob(data)
    entropy, _keep2 = _blob(DPAPI_ENTROPY)
    out = DATA_BLOB()
    if not crypt32.CryptProtectData(
        ctypes.byref(data_in),
        "Clipboard Manager key",
        ctypes.byref(entropy),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out),
    ):
        raise CryptoError(f"CryptProtectData failed ({ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def dpapi_unprotect(data: bytes) -> bytes:
    data_in, _keep1 = _blob(data)
    entropy, _keep2 = _blob(DPAPI_ENTROPY)
    out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        ctypes.byref(entropy),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out),
    ):
        raise CryptoError(f"CryptUnprotectData failed ({ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def _check(status: int, what: str) -> None:
    if status != 0:
        raise CryptoError(f"{what} failed (NTSTATUS 0x{status & 0xFFFFFFFF:08X})")


class AesGcm:
    """AES-256-GCM. Blob layout: version (1) | nonce (12) | tag (16) | ciphertext."""

    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_SIZE:
            raise ValueError("Key must be 32 bytes")
        self._alg = _HANDLE()
        _check(
            bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(self._alg), "AES", None, 0),
            "BCryptOpenAlgorithmProvider",
        )
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        _check(
            bcrypt.BCryptSetProperty(self._alg, "ChainingMode", mode, ctypes.sizeof(mode), 0),
            "BCryptSetProperty",
        )
        self._key = _HANDLE()
        key_buf = ctypes.create_string_buffer(key, len(key))
        _check(
            bcrypt.BCryptGenerateSymmetricKey(
                self._alg, ctypes.byref(self._key), None, 0, key_buf, len(key), 0
            ),
            "BCryptGenerateSymmetricKey",
        )

    def close(self) -> None:
        if self._key:
            bcrypt.BCryptDestroyKey(self._key)
            self._key = _HANDLE()
        if self._alg:
            bcrypt.BCryptCloseAlgorithmProvider(self._alg, 0)
            self._alg = _HANDLE()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):  # best effort at interpreter shutdown
            self.close()

    @staticmethod
    def _info(nonce, aad, aad_len, tag) -> BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO:
        info = BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO()
        info.cbSize = ctypes.sizeof(info)
        info.dwInfoVersion = BCRYPT_AUTH_MODE_INFO_VERSION
        info.pbNonce = ctypes.cast(nonce, ctypes.c_void_p)
        info.cbNonce = NONCE_SIZE
        info.pbAuthData = ctypes.cast(aad, ctypes.c_void_p) if aad is not None else None
        info.cbAuthData = aad_len
        info.pbTag = ctypes.cast(tag, ctypes.c_void_p)
        info.cbTag = TAG_SIZE
        return info

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        nonce = ctypes.create_string_buffer(os.urandom(NONCE_SIZE), NONCE_SIZE)
        aad_buf = ctypes.create_string_buffer(aad, len(aad)) if aad else None
        tag = ctypes.create_string_buffer(TAG_SIZE)
        info = self._info(nonce, aad_buf, len(aad), tag)
        pt = ctypes.create_string_buffer(plaintext, len(plaintext))
        ct = ctypes.create_string_buffer(max(len(plaintext), 1))
        out_len = wintypes.ULONG()
        _check(
            bcrypt.BCryptEncrypt(
                self._key,
                pt,
                len(plaintext),
                ctypes.byref(info),
                None,
                0,
                ct,
                len(plaintext),
                ctypes.byref(out_len),
                0,
            ),
            "BCryptEncrypt",
        )
        return bytes([BLOB_VERSION]) + nonce.raw + tag.raw + ct.raw[: out_len.value]

    def decrypt(self, blob: bytes, aad: bytes = b"") -> bytes:
        header = 1 + NONCE_SIZE + TAG_SIZE
        if len(blob) < header or blob[0] != BLOB_VERSION:
            raise CryptoError("Invalid encrypted blob")
        nonce = ctypes.create_string_buffer(blob[1 : 1 + NONCE_SIZE], NONCE_SIZE)
        tag = ctypes.create_string_buffer(blob[1 + NONCE_SIZE : header], TAG_SIZE)
        data = blob[header:]
        aad_buf = ctypes.create_string_buffer(aad, len(aad)) if aad else None
        info = self._info(nonce, aad_buf, len(aad), tag)
        ct = ctypes.create_string_buffer(data, len(data))
        pt = ctypes.create_string_buffer(max(len(data), 1))
        out_len = wintypes.ULONG()
        _check(
            bcrypt.BCryptDecrypt(
                self._key,
                ct,
                len(data),
                ctypes.byref(info),
                None,
                0,
                pt,
                len(data),
                ctypes.byref(out_len),
                0,
            ),
            "BCryptDecrypt",
        )
        return pt.raw[: out_len.value]
