import win32print

try:
    printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
    print(f"เจอเครื่องปริ้นทั้งหมด {len(printers)} เครื่อง:")
    for p in printers:
        print(f" - {p[2]}")
except Exception as e:
    print(f"เกิดข้อผิดพลาด: {e}")
    print("อาจจะยังไม่ได้ลง pywin32 หรือเครื่องไม่มี Printer Spooler")