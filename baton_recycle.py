"""Windows Shell IFileOperation. No unlink or permanent-delete fallback."""
import ctypes as ct
from uuid import UUID


def recycle(path):
    from ctypes import WINFUNCTYPE, c_void_p as ptr, c_uint, c_long, byref

    def guid(value):
        return ct.create_string_buffer(UUID(value).bytes_le)

    def check(result):
        if result < 0:
            raise OSError(f"Windows 回收站操作失败 0x{result & 0xffffffff:08X}")

    def method(obj, index, *types):
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
        return WINFUNCTYPE(c_long, ptr, *types)(table[index])

    ole = ct.windll.ole32
    shell = ct.windll.shell32
    operation, item = ptr(), ptr()
    check(ole.CoInitializeEx(None, 2))
    try:
        check(ole.CoCreateInstance(guid("3ad05575-8857-4850-9277-11b85bdb8e09"), None, 1,
                                   guid("947AAB5F-0A5C-4C13-B4D6-4BF7836FC9F8"), byref(operation)))
        check(shell.SHCreateItemFromParsingName(str(path), None,
              guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), byref(item)))
        # FOFX_RECYCLEONDELETE | FOF_ALLOWUNDO | FOF_WANTNUKEWARNING | FOF_NOCONFIRMATION
        check(method(operation, 5, c_uint)(operation, 0x80000 | 0x40 | 0x4000 | 0x10))
        check(method(operation, 18, ptr, ptr)(operation, item, None))
        check(method(operation, 21)(operation))
        aborted = c_long()
        check(method(operation, 22, ptr)(operation, byref(aborted)))
        if aborted.value or path.exists():
            raise OSError("操作已取消或文件未移入回收站。")
    finally:
        for obj in (item, operation):
            if obj.value:
                method(obj, 2)(obj)
        ole.CoUninitialize()
