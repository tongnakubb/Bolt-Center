import serial.tools.list_ports

def find_serial_ports():
    """ค้นหาและแสดงข้อมูลของ COM Port ทั้งหมดที่เชื่อมต่ออยู่"""

    ports = serial.tools.list_ports.comports()

    if not ports:
        print("ไม่พบอุปกรณ์ COM Port ใดๆ เชื่อมต่ออยู่เลย")
        return

    print(f"พบอุปกรณ์ทั้งหมด {len(ports)} รายการ:")
    print("-" * 30)

    for i, port in enumerate(ports, 1):
        print(f"--- อุปกรณ์ที่ {i} ---")
        print(f"  Device: {port.device}")
        print(f"  Description: {port.description}")
        print(f"  Hardware ID: {port.hwid}")
        print("-" * 30)

if __name__ == "__main__":
    print("กำลังตรวจสอบ COM Ports ที่เชื่อมต่อกับคอมพิวเตอร์...")
    find_serial_ports()
    input("\nกด Enter เพื่อปิดหน้าต่างนี้...")