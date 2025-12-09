# debug_scale.py
# โปรแกรมสำหรับดักฟังข้อมูลดิบจากเครื่องชั่ง

import serial
import serial.tools.list_ports
import time

# --- ⚙️ ตั้งค่า Keyword ให้ถูกต้อง ---
TARGET_DEVICE_KEYWORD = 'Prolific' # ตรวจสอบว่าเป็นคำนี้หรือไม่
# ------------------------------------

print("กำลังค้นหาพอร์ต...")
ports = serial.tools.list_ports.comports()
scale_port = next((p.device for p in ports if TARGET_DEVICE_KEYWORD in p.description), None)

if not scale_port:
    print(f"❌ ไม่พบอุปกรณ์ที่มี Keyword: '{TARGET_DEVICE_KEYWORD}'")
    exit()

print(f"✅ พบพอร์ตที่ {scale_port}, กำลังเปิดการเชื่อมต่อ...")

try:
    # เชื่อมต่อกับพอร์ต
    ser = serial.Serial(scale_port, 9600, timeout=1)
    print("--- เริ่มดักฟังข้อมูล (กด Ctrl+C เพื่อหยุด) ---")
    
    # วนลูปเพื่ออ่านและแสดงข้อมูลดิบๆ ที่ได้รับ
    while True:
        # ser.readline() จะอ่านข้อมูลจนเจอการขึ้นบรรทัดใหม่
        raw_data_line = ser.readline()
        
        if raw_data_line:
            # แสดงผลข้อมูลที่ได้รับ ทั้งในรูปแบบปกติและแบบที่เห็นอักขระพิเศษ (repr)
            print(f"ได้รับข้อมูล: {raw_data_line.decode('utf-8', errors='ignore').strip()}  |  (Raw Bytes: {repr(raw_data_line)})")
        
        time.sleep(0.1)

except serial.SerialException as e:
    print(f"เกิดข้อผิดพลาดในการเชื่อมต่อ: {e}")
except KeyboardInterrupt:
    print("\n--- หยุดการทำงาน ---")
finally:
    if 'ser' in locals() and ser.is_open:
        ser.close()
        print("ปิดการเชื่อมต่อพอร์ตแล้ว")