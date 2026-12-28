"""Create private data files with a protected owner-only DACL on Windows."""
from __future__ import annotations

import os


def writer(path, mode="w"):
    flags = {"a": os.O_APPEND, "w": os.O_TRUNC, "x": os.O_EXCL}[mode]
    if os.name != "nt":
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | flags, 0o600)
        os.fchmod(fd, 0o600)
    else:
        fd = _windows(path, mode, flags)
    return os.fdopen(fd, mode, encoding="utf-8")


def _windows(path, mode, flags):
    import msvcrt

    import win32api
    import win32con as con
    import win32file
    import win32security as sec

    token = sec.OpenProcessToken(win32api.GetCurrentProcess(), con.TOKEN_QUERY)
    try:
        sid = sec.GetTokenInformation(token, sec.TokenUser)[0]
    finally:
        token.Close()
    acl = sec.ACL()
    acl.AddAccessAllowedAce(sec.ACL_REVISION, con.GENERIC_ALL, sid)
    attributes = sec.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR.SetSecurityDescriptorDacl(1, acl, 0)
    try:
        handle = win32file.CreateFile(str(path), con.GENERIC_WRITE | con.WRITE_DAC, con.FILE_SHARE_READ,
                                      attributes, con.CREATE_NEW if mode == "x" else con.OPEN_ALWAYS,
                                      con.FILE_ATTRIBUTE_NORMAL | win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
    except win32api.error as exc:
        if exc.winerror in {80, 183}:
            raise FileExistsError(str(path)) from exc
        raise OSError(str(exc)) from exc
    try:
        if win32file.GetFileInformationByHandle(handle)[0] & con.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError("Refusing to write private data through a link")
        sec.SetSecurityInfo(handle, sec.SE_FILE_OBJECT, sec.DACL_SECURITY_INFORMATION |
                            sec.PROTECTED_DACL_SECURITY_INFORMATION, None, None, acl, None)
        if mode == "w":
            win32file.SetEndOfFile(handle)
        fd = msvcrt.open_osfhandle(int(handle), os.O_WRONLY | (flags & os.O_APPEND))
        handle.Detach()
        return fd
    finally:
        if handle:
            handle.Close()
