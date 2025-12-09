# scale_reader_smart.py

import serial
import serial.tools.list_ports # เครื่องมือสำหรับค้นหาพอร์ต
import time

# --- ⚙️ ตั้งค่า ---
# คำสำคัญ (Keyword) ที่อยู่ในชื่อของไดรเวอร์ USB-to-Serial ของคุณ
# ดูชื่อจาก Device Manager เช่น "USB-SERIAL CH340", "Prolific", "FTDI"
# แล้วนำส่วนที่ชัดเจนที่สุดมาใส่ตรงนี้
TARGET_DEVICE_KEYWORD = 'CH340' # <<<< ❗️❗️ อาจจะต้องเปลี่ยนเป็นคำอื่น
BAUD_RATE = 9600
# -----------------

def find_scale_port():
    """ฟังก์ชันสำหรับค้นหา COM Port ของเครื่องชั่ง"""
    print("กำลังค้นหาพอร์ตของเครื่องชั่ง...")
    ports = serial.tools.list_ports.comports()
    for port in ports:
        # port.description คือชื่อเต็มๆ ที่แสดงใน Device Manager
        print(f"  - พบพอร์ต: {port.device} ({port.description})")
        if TARGET_DEVICE_KEYWORD in port.description:
            print(f"  ✅ เจอแล้ว! เครื่องชั่งอยู่ที่พอร์ต -> {port.device}")
            return port.device # คืนค่าชื่อพอร์ต เช่น 'COM3'
    return None # ถ้าวนลูปจนจบแล้วยังไม่เจอ

# --- Main Program ---
ser = None
print("เริ่มต้นโปรแกรมอ่านค่าเครื่องชั่ง (กด Ctrl+C เพื่อหยุด)")
while True: # วนลูปการทำงานหลักไปเรื่อยๆ
    try:
        if ser and ser.is_open:
            # ถ้าเชื่อมต่ออยู่แล้ว ก็ให้อ่านข้อมูลตามปกติ
            raw_data = ser.readline()
            if raw_data:
                data_string = raw_data.decode('utf-8', errors='ignore').strip()

                # (ส่วนของการแยกข้อมูล (Parsing) เหมือนเดิม)
                try:
                    parts = data_string.split(',')
                    if len(parts) == 6:
                        total_weight = float(parts[1].strip())
                        unit_weight = float(parts[3].strip())
                        total_pcs = int(parts[5].strip())

                        # พิมพ์ทับบรรทัดเดิมเพื่อไม่ให้รกหน้าจอ
                        print(f"น้ำหนักรวม: {total_weight:.3f} kg | น้ำหนักต่อชิ้น: {unit_weight:.3f} kg | จำนวน: {total_pcs} ชิ้น", end='\r')

                except (ValueError, IndexError):
                    pass # ไม่ต้องแสดง error ถ้าข้อมูลมาผิดรูปแบบ

        else:
            # ถ้ายังไม่ได้เชื่อมต่อ หรือการเชื่อมต่อหลุดไป
            scale_port = find_scale_port()
            if scale_port:
                print(f"กำลังพยายามเชื่อมต่อที่ {scale_port}...")
                ser = serial.Serial(scale_port, BAUD_RATE, timeout=1)
                print(f"เชื่อมต่อสำเร็จ! เริ่มอ่านข้อมูล...")
            else:
                print("ไม่พบเครื่องชั่ง, จะลองค้นหาใหม่ใน 5 วินาที...")
                time.sleep(5)

    except serial.SerialException:
        # กรณีสายหลุดระหว่างทำงาน
        print("\nการเชื่อมต่อหลุด! กำลังพยายามเชื่อมต่อใหม่...")
        if ser and ser.is_open:
            ser.close()
        ser = None
        time.sleep(5)

    except KeyboardInterrupt:
        print("\nยุติการทำงาน...")
        break

    except Exception as e:
        print(f"เกิดข้อผิดพลาดที่ไม่คาดคิด: {e}")
        break

# ปิดการเชื่อมต่อเมื่อจบโปรแกรม
if ser and ser.is_open:
    ser.close()
print("\nปิดการเชื่อมต่อพอร์ตแล้ว")