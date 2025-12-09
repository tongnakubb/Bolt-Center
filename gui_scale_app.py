import customtkinter as ctk
import requests
from tkinter import ttk, messagebox, filedialog
from tkinter.font import Font
import threading
import time
import serial
import serial.tools.list_ports
from datetime import datetime
import win32print
import configparser
import pandas as pd
import sys
import os
import qrcode
import queue

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# --- ⚙️ การตั้งค่า ---
DEFAULT_PRINTER_NAME = "ZDesigner GT800 (ZPL)" 
TARGET_DEVICE_KEYWORDS = ['Prolific', 'FTDI', 'USB Serial Port']
BAUD_RATE = 9600
ZERO_THRESHOLD = 0.005
API_BASE_URL = "http://192.168.111.42:5000"

# --- 🔑 รหัสพนักงาน ---
def load_valid_employee_ids(filename="employees.txt"):
    
    if os.path.exists(filename):
        filepath = filename
    else:
        filepath = resource_path(filename)
        
    filepath = resource_path(filename)
    default_ids = {"ELO2619173", "ELO2640428", "AOS1680334", "admin"}
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            ids = {line.strip() for line in f if line.strip()}
            return ids if ids else default_ids
    except FileNotFoundError:
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                for employee_id in sorted(list(default_ids)):
                    f.write(employee_id + '\n')
        except:
            pass
        return default_ids

VALID_EMPLOYEE_IDS = load_valid_employee_ids()

# --- 📝 TEMPLATES --------------------------------------------
ZPL_TEMPLATE = """
^XA
^LH0,0
^PW800
^LL0600
^FX --- Frames ---
^FO50,50^GB700,50,3^FS
^FO400,50^GB3,50,3^FS
^FO50,110^GB700,50,3^FS
^FO400,110^GB3,50,3^FS
^FO50,170^GB700,50,3^FS
^FO50,230^GB700,180,3^FS
^FO50,290^GB700,3,3^FS
^FO50,350^GB700,3,3^FS
^FO400,230^GB3,180,3^FS
^FO50,420^GB700,150,3^FS
^FX --- Data ---
^FO75,65^A0N,28,28^FDDate:^FS
^FO425,65^A0N,28,28^FDDATETIME_PLACEHOLDER^FS
^FO75,125^A0N,28,28^FDMaterial Number:^FS
^FO425,125^A0N,28,28^FDMATERIAL_NUMBER_PLACEHOLDER^FS
^FO75,185^A0N,28,28^FDMATERIAL_NAME_PLACEHOLDER^FS
^FO75,250^A0N,30,30^FDWeight (g):^FS
^FO425,250^A0N,30,30^FDWEIGHT_PLACEHOLDER^FS
^FO75,310^A0N,30,30^FDUnit (g):^FS
^FO425,310^A0N,30,30^FDUNIT_PLACEHOLDER^FS
^FO75,370^A0N,30,30^FDPcs:^FS
^FO425,370^A0N,30,30^FDPCS_PLACEHOLDER^FS
^FO150,445^BY3^BCN,80,Y,N,N^FDSERIAL_PLACEHOLDER^FS
^FO70,580^A0N,25,25^FDAnJi-NYK Logistics (Thailand) Co.Ltd^FS
^XZ
"""

# --- 📝 TEMPLATES --------------------------------------------

TSC_TEMPLATE = """SIZE 100 mm, 75 mm
GAP 3 mm, 0 mm
DIRECTION 1
CLS
BOX 50,50,750,100,3
BOX 50,110,750,160,3
BOX 50,170,750,220,3
BOX 50,230,750,410,3
BAR 50,290, 700, 3
BAR 50,350, 700, 3
BAR 400,50, 3, 50
BAR 400,110, 3, 50
BAR 400,230, 3, 180
BOX 50,420,750,570,3
TEXT 75,65,"2",0,1,1,"Date:"
TEXT 425,65,"2",0,1,1,"DATETIME_PLACEHOLDER"
TEXT 75,125,"2",0,1,1,"Material Number:"
TEXT 425,125,"2",0,1,1,"MATERIAL_NUMBER_PLACEHOLDER"
TEXT 75,185,"2",0,1,1,"MATERIAL_NAME_PLACEHOLDER"
TEXT 75,250,"2",0,1,1,"Weight (g):"
TEXT 425,250,"3",0,1,1,"WEIGHT_PLACEHOLDER"
TEXT 75,310,"2",0,1,1,"Unit (g):"
TEXT 425,310,"3",0,1,1,"UNIT_PLACEHOLDER"
TEXT 75,370,"2",0,1,1,"Pcs:"
TEXT 425,370,"3",0,1,1,"PCS_PLACEHOLDER"
BARCODE 150,445,"128",80,1,0,2,2,"SERIAL_PLACEHOLDER"
TEXT 70,580,"2",0,1,1,"AnJi-NYK Logistics (Thailand) Co.Ltd"
PRINT 1
"""

class App(ctk.CTk):
    def __init__(self, employee_id=None):
        super().__init__()
        self.current_employee_id = employee_id
        self.title("โปรแกรมชั่งและบันทึกข้อมูล (v3.2 Final)")
        try:
            self.iconbitmap(resource_path("logo1.ico"))
        except:
            pass
        
        self.gui_queue = queue.Queue()
        
        window_width = 750
        window_height = 900
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        center_x = int(screen_width / 2 - window_width / 2)
        center_y = int(screen_height / 2 - window_height / 2)
        self.geometry(f"{window_width}x{window_height}+{center_x}+{center_y}")

        self.is_locked = False
        self.running = True
        self.status_var = ctk.StringVar(value="กำลังโหลด...")
        self.weight_var = ctk.StringVar(value="0.0")
        self.unit_var = ctk.StringVar(value="0.0")
        self.pcs_var = ctk.StringVar(value="0")
        self.next_serial_var = ctk.StringVar(value="Loading...")
        self.search_var = ctk.StringVar()
        self.found_material_number_var = ctk.StringVar(value="--")
        self.found_material_name_var = ctk.StringVar(value="--")
        self.found_db_id = None
        self.printer_var = ctk.StringVar()

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        main_frame = ctk.CTkScrollableFrame(self)
        main_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        main_frame.grid_columnconfigure(0, weight=1)

        # --- 1. Status Frame ---
        status_frame = ctk.CTkFrame(main_frame)
        status_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        status_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(status_frame, text="สถานะ:", font=ctk.CTkFont(size=18)).grid(row=0, column=0, columnspan=2, padx=15, pady=(10,0), sticky="w")
        self.status_label = ctk.CTkLabel(status_frame, textvariable=self.status_var, font=ctk.CTkFont(size=18, weight="bold"), text_color="orange")
        self.status_label.grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 10), sticky="w")
        ctk.CTkLabel(status_frame, text="ซีเรียลถัดไป:", font=ctk.CTkFont(size=16)).grid(row=2, column=0, padx=15, pady=5, sticky="w")
        self.serial_label = ctk.CTkLabel(status_frame, textvariable=self.next_serial_var, font=ctk.CTkFont(size=16, weight="bold"), text_color="#00FF00")
        self.serial_label.grid(row=2, column=1, padx=15, pady=5, sticky="w")

        # --- 2. Weighing Frame ---
        weighing_frame = ctk.CTkFrame(main_frame)
        weighing_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")
        weighing_frame.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(weighing_frame, text="น้ำหนักรวม (g):", font=ctk.CTkFont(size=20)).grid(row=0, column=0, pady=(10,0))
        self.weight_label = ctk.CTkLabel(weighing_frame, textvariable=self.weight_var, font=ctk.CTkFont(size=48, weight="bold"), text_color="#00FF00")
        self.weight_label.grid(row=1, column=0, pady=(0,10))

        ctk.CTkLabel(weighing_frame, text="น้ำหนัก/ชิ้น (g):", font=ctk.CTkFont(size=20)).grid(row=0, column=1, pady=(10,0))
        self.unit_label = ctk.CTkLabel(weighing_frame, textvariable=self.unit_var, font=ctk.CTkFont(size=48, weight="bold"), text_color="#00FF00")
        self.unit_label.grid(row=1, column=1, pady=(0,10))

        ctk.CTkLabel(weighing_frame, text="จำนวนชิ้น:", font=ctk.CTkFont(size=20)).grid(row=0, column=2, pady=(10,0))
        self.pcs_label = ctk.CTkLabel(weighing_frame, textvariable=self.pcs_var, font=ctk.CTkFont(size=48, weight="bold"), text_color="#00FF00")
        self.pcs_label.grid(row=1, column=2, pady=(0,10))

        # --- 3. Search & Action Frame ---
        search_action_frame = ctk.CTkFrame(main_frame)
        search_action_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")
        search_action_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(search_action_frame, text="ค้นหา Material Number / Material Name:", font=ctk.CTkFont(size=16)).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        self.part_search_entry = ctk.CTkEntry(search_action_frame, font=ctk.CTkFont(size=16), textvariable=self.search_var)
        self.part_search_entry.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="ew")
        
        self.part_search_entry.bind("<Left>", self.handle_key_previous)
        self.part_search_entry.bind("<Right>", self.handle_key_next)

        result_frame = ctk.CTkFrame(search_action_frame, fg_color="transparent")
        result_frame.grid(row=2, column=0, padx=15, pady=0, sticky="ew")
        ctk.CTkLabel(result_frame, text="Material Number:", font=ctk.CTkFont(size=14)).pack(side="left")
        ctk.CTkLabel(result_frame, textvariable=self.found_material_number_var, font=ctk.CTkFont(size=14, weight="bold"), text_color="#00FF00").pack(side="left", padx=5)
        ctk.CTkLabel(result_frame, text="| Name:", font=ctk.CTkFont(size=14)).pack(side="left", padx=5)
        ctk.CTkLabel(result_frame, textvariable=self.found_material_name_var, font=ctk.CTkFont(size=14, weight="bold"), text_color="#00FF00").pack(side="left", padx=5)
        
        # Printer Selection
        ctk.CTkLabel(search_action_frame, text="เลือกเครื่องพิมพ์:", font=ctk.CTkFont(size=16)).grid(row=3, column=0, padx=15, pady=(10, 0), sticky="w")
        try:
            printer_list = [p[2] for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)]
        except:
            printer_list = [DEFAULT_PRINTER_NAME, "TSC TTP-345"]

        current_printer = DEFAULT_PRINTER_NAME if DEFAULT_PRINTER_NAME in printer_list else (printer_list[0] if printer_list else "")
        self.printer_var.set(current_printer)
        self.printer_option = ctk.CTkOptionMenu(search_action_frame, variable=self.printer_var, values=printer_list)
        self.printer_option.grid(row=4, column=0, padx=15, pady=(0, 10), sticky="ew")

        button_frame = ctk.CTkFrame(search_action_frame, fg_color="transparent")
        button_frame.grid(row=5, column=0, padx=15, pady=20, sticky="ew")
        button_frame.grid_columnconfigure((0, 1), weight=1)
        self.save_button = ctk.CTkButton(button_frame, text="บันทึกเท่านั้น", height=50, font=ctk.CTkFont(size=18), fg_color="green", command=self.save_action)
        self.save_button.grid(row=0, column=0, padx=(0, 10), sticky="ew")
        self.print_button = ctk.CTkButton(button_frame, text="บันทึกและพิมพ์", height=50, font=ctk.CTkFont(size=18, weight="bold"), fg_color="#228B22", hover_color="#3CB371", command=self.save_print_and_lock_action)
        self.print_button.grid(row=0, column=1, padx=(10, 0), sticky="ew")

        # --- 4. History & Export ---
        history_frame = ctk.CTkFrame(main_frame)
        history_frame.grid(row=3, column=0, padx=10, pady=10, sticky="nsew")
        history_frame.grid_columnconfigure(0, weight=1)
        history_frame.grid_rowconfigure(1, weight=1)
        history_label = ctk.CTkLabel(history_frame, text="ประวัติการทำงานล่าสุด", font=ctk.CTkFont(size=14, weight="bold"))
        history_label.grid(row=0, column=0, padx=10, pady=(10,5), sticky="w")

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", background="#2a2d2e", foreground="white", fieldbackground="#2a2d2e", borderwidth=0)
        style.configure("Treeview.Heading", background="#565b5e", foreground="white", font=Font(family="Segoe UI", size=11, weight="bold"))
        style.map('Treeview.Heading', background=[('active', '#6c7174')])

        self.history_table = ttk.Treeview(history_frame, columns=("Timestamp", "Material Number", "Material Name", "Pcs", "Employee ID"), show="headings")
        self.history_table.grid(row=1, column=0, sticky="nsew")
        self.history_table.heading("Timestamp", text="วันที่และเวลา")
        self.history_table.heading("Material Number", text="Material Number")
        self.history_table.heading("Material Name", text="Material Name")
        self.history_table.heading("Pcs", text="จำนวน")
        self.history_table.heading("Employee ID", text="รหัสพนักงาน")
        self.history_table.column("Timestamp", width=150, anchor="center")
        self.history_table.column("Material Number", width=150, anchor="center")
        self.history_table.column("Material Name", width=200, anchor="center")
        self.history_table.column("Pcs", width=60, anchor="center")
        self.history_table.column("Employee ID", width=100, anchor="center")

        scrollbar = ctk.CTkScrollbar(history_frame, command=self.history_table.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.history_table.configure(yscrollcommand=scrollbar.set)

        # Export UI
        self.export_options_frame = ctk.CTkFrame(history_frame, fg_color="transparent")
        self.export_options_frame.grid(row=2, column=0, columnspan=2, pady=(10,0), sticky="ew")
        self.export_options_frame.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(self.export_options_frame, text="Export ตั้งแต่:").grid(row=0, column=0, padx=(5,2), pady=5)
        self.start_time_entry = ctk.CTkEntry(self.export_options_frame, placeholder_text="dd/mm/yyyy")
        self.start_time_entry.grid(row=0, column=1, padx=(0,10), sticky="ew")

        ctk.CTkLabel(self.export_options_frame, text="ถึง:").grid(row=0, column=2, padx=(5,2), pady=5)
        self.end_time_entry = ctk.CTkEntry(self.export_options_frame, placeholder_text="dd/mm/yyyy")
        self.end_time_entry.grid(row=0, column=3, padx=5, sticky="ew")
        
        today_str = datetime.now().strftime("%d/%m/%Y")
        self.start_time_entry.insert(0, today_str)
        self.end_time_entry.insert(0, today_str)

        history_button_frame = ctk.CTkFrame(history_frame, fg_color="transparent")
        history_button_frame.grid(row=3, column=0, columnspan=2, pady=(5,10), sticky="ew")
        history_button_frame.grid_columnconfigure((0, 1), weight=1)

        self.refresh_button = ctk.CTkButton(history_button_frame, text="รีเฟรชประวัติ", command=self.refresh_history_table)
        self.refresh_button.grid(row=0, column=0, padx=5, sticky="ew")
        self.export_button = ctk.CTkButton(history_button_frame, text="Export to Excel", fg_color="green", command=self.export_to_excel)
        self.export_button.grid(row=0, column=1, padx=5, sticky="ew")

        main_frame.grid_rowconfigure(3, weight=1)

        # ปุ่มออกจากโปรแกรม (ที่เคยมีปัญหา)
        self.quit_button = ctk.CTkButton(self, text="ออกจากโปรแกรม", fg_color="gray", hover_color="#555555", command=self.on_closing)
        self.quit_button.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")

        self.search_var.trace("w", self.search_material)
        self.update_next_serial_display()
        self.scale_thread = threading.Thread(target=self.scale_reading_thread, daemon=True)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.check_queue()
        self.refresh_history_table()

    def check_queue(self):
        try:
            while True:
                task = self.gui_queue.get_nowait()
                task()
        except queue.Empty:
            pass
        finally:
            self.after(100, self.check_queue)

    def on_closing(self):
        """ฟังก์ชันสำหรับปิดโปรแกรมอย่างถูกต้อง"""
        self.running = False
        if hasattr(self, 'scale_thread'):
            time.sleep(0.1)
        self.destroy()

    def print_label_directly(self, printer_name, data):
        try:
            import win32print
            import win32ui
            import win32con
            from PIL import ImageWin
            import qrcode

            # --- ตั้งค่าขนาดกระดาษ (100x75 mm) ---
            OFFSET_X_MM = 2  
            OFFSET_Y_MM = 2  

            hPrinter = win32print.OpenPrinter(printer_name)
            try:
                hdc = win32ui.CreateDC()
                hdc.CreatePrinterDC(printer_name)
                
                dpi_x = hdc.GetDeviceCaps(win32con.LOGPIXELSX)
                dpi_y = hdc.GetDeviceCaps(win32con.LOGPIXELSY)

                def mm2px_x(mm): return int((mm + OFFSET_X_MM) / 25.4 * dpi_x)
                def mm2px_y(mm): return int((mm + OFFSET_Y_MM) / 25.4 * dpi_y)
                
                def draw_text_box(text, font, x_mm, y_mm, width_mm, height_mm, align="center"):
                    hdc.SelectObject(font)
                    (w, h) = hdc.GetTextExtent(str(text))
                    
                    # คำนวณ Y กึ่งกลาง
                    box_top_px = mm2px_y(y_mm)
                    box_height_px = int(height_mm / 25.4 * dpi_y)
                    pos_y = box_top_px + (box_height_px - h) // 2
                    
                    # คำนวณ X
                    if align == "center":
                        box_left_px = mm2px_x(x_mm)
                        box_width_px = int(width_mm / 25.4 * dpi_x)
                        pos_x = box_left_px + (box_width_px - w) // 2
                    else: # left (บวก padding 2mm)
                        pos_x = mm2px_x(x_mm) + int(2 / 25.4 * dpi_x)
                        
                    hdc.TextOut(pos_x, pos_y, str(text))

                hdc.StartDoc("Weighing Label")
                hdc.StartPage()

                # --- 1. Font Setting (ลดขนาดตัวเลขลงนิดหน่อยเพื่อให้เข้ากับช่องที่เล็กลง) ---
                f_header = win32ui.CreateFont({"name": "Arial", "height": int(2.5 / 25.4 * dpi_y), "weight": 700})
                f_content = win32ui.CreateFont({"name": "Arial", "height": int(3.2 / 25.4 * dpi_y), "weight": 400})
                # ลด f_value จาก 5.0 -> 4.5 เพื่อไม่ให้คับช่องเกินไป
                f_value = win32ui.CreateFont({"name": "Arial", "height": int(4.5 / 25.4 * dpi_y), "weight": 700})
                f_small = win32ui.CreateFont({"name": "Arial", "height": int(2.5 / 25.4 * dpi_y), "weight": 400})
                
                # --- 2. วาดตาราง (Compact Version) ---
                pen = win32ui.CreatePen(win32con.PS_SOLID, 3, 0)
                hdc.SelectObject(pen)

                # [แก้ไขสำคัญ] ลดความสูงแถวเหลือ 7mm (ยกเว้นช่องสุดท้าย)
                # y_pos ใหม่: จบที่ 61mm (ประหยัดที่ได้เยอะมาก)
                y_pos = [2, 9, 16, 23, 30, 37, 44, 61] 
                
                line_x_start = 2
                line_x_mid = 45 
                line_x_end = 98

                # วาดเส้นตาราง
                # Row 1-2
                hdc.Rectangle((mm2px_x(line_x_start), mm2px_y(y_pos[0]), mm2px_x(line_x_end), mm2px_y(y_pos[1])))
                hdc.MoveTo(mm2px_x(line_x_mid), mm2px_y(y_pos[0])); hdc.LineTo(mm2px_x(line_x_mid), mm2px_y(y_pos[1]))

                hdc.Rectangle((mm2px_x(line_x_start), mm2px_y(y_pos[1]), mm2px_x(line_x_end), mm2px_y(y_pos[2])))
                hdc.MoveTo(mm2px_x(line_x_mid), mm2px_y(y_pos[1])); hdc.LineTo(mm2px_x(line_x_mid), mm2px_y(y_pos[2]))

                # Row 3 (Name)
                hdc.Rectangle((mm2px_x(line_x_start), mm2px_y(y_pos[2]), mm2px_x(line_x_end), mm2px_y(y_pos[3])))
                
                # Row 4-6 (Values)
                hdc.Rectangle((mm2px_x(line_x_start), mm2px_y(y_pos[3]), mm2px_x(line_x_end), mm2px_y(y_pos[6])))
                hdc.MoveTo(mm2px_x(line_x_mid), mm2px_y(y_pos[3])); hdc.LineTo(mm2px_x(line_x_mid), mm2px_y(y_pos[6]))
                hdc.MoveTo(mm2px_x(line_x_start), mm2px_y(y_pos[4])); hdc.LineTo(mm2px_x(line_x_end), mm2px_y(y_pos[4]))
                hdc.MoveTo(mm2px_x(line_x_start), mm2px_y(y_pos[5])); hdc.LineTo(mm2px_x(line_x_end), mm2px_y(y_pos[5]))

                # Row 7 (Barcode Box)
                hdc.Rectangle((mm2px_x(line_x_start), mm2px_y(y_pos[6]), mm2px_x(line_x_end), mm2px_y(y_pos[7])))

                # --- 3. ใส่ข้อความ ---
                col_h_w = line_x_mid - line_x_start
                col_v_w = line_x_end - line_x_mid
                col_v_x = line_x_mid
                
                # [แก้ไข] ปรับความสูง row สำหรับคำนวณตำแหน่ง text (7mm)
                h_row = 7 

                # Date
                draw_text_box("Date:", f_header, line_x_start, y_pos[0], col_h_w, h_row, "left")
                draw_text_box(data['datetime'], f_content, col_v_x, y_pos[0], col_v_w, h_row, "center")

                # Mat No
                draw_text_box("Material No:", f_header, line_x_start, y_pos[1], col_h_w, h_row, "left")
                draw_text_box(data['material_number'], f_content, col_v_x, y_pos[1], col_v_w, h_row, "center")

                # Mat Name
                draw_text_box(data['material_name'], f_value, line_x_start, y_pos[2], 96, h_row, "center")
                
                # Values
                draw_text_box("Weight (g):", f_header, line_x_start, y_pos[3], col_h_w, h_row, "left")
                draw_text_box(data['weight'], f_value, col_v_x, y_pos[3], col_v_w, h_row, "center")
                
                draw_text_box("Unit (g):", f_header, line_x_start, y_pos[4], col_h_w, h_row, "left")
                draw_text_box(data['unit'], f_value, col_v_x, y_pos[4], col_v_w, h_row, "center")

                draw_text_box("Pcs:", f_header, line_x_start, y_pos[5], col_h_w, h_row, "left")
                draw_text_box(data['pcs'], f_value, col_v_x, y_pos[5], col_v_w, h_row, "center")

                # --- 4. QR Code & Footer ---
                qr = qrcode.QRCode(version=1, box_size=8, border=2)
                qr.add_data(data['serial'])
                qr.make(fit=True)
                qr_img = qr.make_image(fill_color="black", back_color="white")
                dib = ImageWin.Dib(qr_img)
                
                dest_w = int(12 / 25.4 * dpi_x)
                dest_h = dest_w
                dest_x = mm2px_x(50) - (dest_w // 2)
                
                # [แก้ไข] วาง QR ชิดขอบบนของกล่องสุดท้าย (เริ่มที่ 44mm + 1mm)
                dest_y = mm2px_y(44 + 1) 

                dib.draw(hdc.GetHandleOutput(), (dest_x, dest_y, dest_x + dest_w, dest_y + dest_h))

                # Text S/N (อยู่ใต้ QR ในกล่องเดียวกัน)
                txt_serial = f"RPK: {data['serial']}"
                draw_text_box(txt_serial, f_small, line_x_start, 57, 96, 4, "center") 

                # [แก้ไข] Footer: ดึงขึ้นมาที่ 63mm (จากเดิม 70mm)
                draw_text_box("AnJi-NYK Logistics (Thailand) Co.Ltd", f_small, line_x_start, 63, 96, 3, "center")

                hdc.EndPage()
                hdc.EndDoc()
            finally:
                win32print.ClosePrinter(hPrinter)
                hdc.DeleteDC()
        except Exception as e:
            self.gui_queue.put(lambda: messagebox.showerror("Print Error", f"เกิดข้อผิดพลาด:\n{e}", parent=self))
            
            
    def search_material(self, *args):
        query = self.search_var.get().strip()
        if len(query) < 1:
            self.found_material_number_var.set("--")
            self.found_material_name_var.set("--")
            self.found_db_id = None
            return

        def _search_task():
            try:
                api_url = f"{API_BASE_URL}/api/search-materials"
                params = {'q': query}
                response = requests.get(api_url, params=params, timeout=5)

                if response.status_code == 200:
                    data = response.json()
                    self.gui_queue.put(lambda: self._update_material_display(data, update_search_box=False))
                else:
                    self.gui_queue.put(lambda: self.found_material_number_var.set("ไม่พบ"))
                    self.gui_queue.put(lambda: self.found_material_name_var.set("ไม่พบ"))
                    self.gui_queue.put(lambda: setattr(self, 'found_db_id', None))
            except requests.RequestException as e:
                self.gui_queue.put(lambda: self.found_material_number_var.set("API Error!"))
        threading.Thread(target=_search_task, daemon=True).start()
            
    def handle_key_previous(self, event):
        self.go_to_previous_material()
        return "break" 

    def handle_key_next(self, event):
        self.go_to_next_material()
        return "break"

    def _update_material_display(self, material_data, update_search_box=True):
        if material_data and 'id' in material_data:
            self.found_db_id = material_data.get('id')
            self.found_material_number_var.set(material_data.get('material_number', ''))
            self.found_material_name_var.set(material_data.get('material_name', ''))
            if update_search_box:
                self.search_var.set(material_data.get('material_number', ''))
        else:
            pass

    def go_to_next_material(self):
        if self.found_db_id is None: return
        q = self.search_var.get().strip()
        def _task():
            try:
                url = f"{API_BASE_URL}/api/material/next/{self.found_db_id}"
                resp = requests.get(url, params={'q': q}, timeout=5)
                if resp.status_code == 200:
                    self.gui_queue.put(lambda: self._update_material_display(resp.json()))
            except: pass
        threading.Thread(target=_task, daemon=True).start()

    def go_to_previous_material(self):
        if self.found_db_id is None: return
        q = self.search_var.get().strip()
        def _task():
            try:
                url = f"{API_BASE_URL}/api/material/previous/{self.found_db_id}"
                resp = requests.get(url, params={'q': q}, timeout=5)
                if resp.status_code == 200:
                    self.gui_queue.put(lambda: self._update_material_display(resp.json()))
            except: pass
        threading.Thread(target=_task, daemon=True).start()
            
    def get_and_increment_serial(self):
        try:
            resp = requests.post(f"{API_BASE_URL}/api/create-serial", timeout=5)
            if resp.status_code == 200:
                return resp.json().get('new_serial')
        except: pass
        return None

    def update_next_serial_display(self):
        def _task():
            try:
                resp = requests.get(f"{API_BASE_URL}/api/next-serial", timeout=5)
                if resp.status_code == 200:
                    val = resp.json().get('next_serial', 'N/A')
                    self.gui_queue.put(lambda: self.next_serial_var.set(val))
                else:
                    self.gui_queue.put(lambda: self.next_serial_var.set("API Error"))
            except:
                self.gui_queue.put(lambda: self.next_serial_var.set("API Error"))
        threading.Thread(target=_task, daemon=True).start()

    def save_to_database(self, timestamp, weight, unit, pcs, serial, material_id):
        try:
            payload = {
                'timestamp': timestamp, 'weight': weight, 'unit': unit, 'pcs': pcs,
                'serial': serial, 'material_id': material_id, 'employee_id': self.current_employee_id
            }
            resp = requests.post(f"{API_BASE_URL}/api/save-weighing-data", json=payload, timeout=5)
            return resp.status_code == 201
        except:
            return False

    def save_action(self):
        threading.Thread(target=self._save_action_thread, daemon=True).start()

    def _save_action_thread(self):
        if not self.found_db_id:
            self.gui_queue.put(lambda: self.status_var.set("กรุณาค้นหา Material ก่อน"))
            return

        next_serial = self.get_and_increment_serial()
        if not next_serial: 
            self.gui_queue.put(lambda: self.status_var.set("Error Create Serial"))
            return

        now = datetime.now()
        running_no = f"{int(next_serial):04d}"
        final_serial = f"{now.strftime('%d%m%Y')}{running_no}"

        success = self.save_to_database(
            now.strftime("%Y-%m-%d %H:%M:%S"), float(self.weight_var.get()), float(self.unit_var.get()),
            int(self.pcs_var.get()), final_serial, self.found_db_id
        )

        if success:
            self.gui_queue.put(lambda: self.status_var.set(f"บันทึก S/N: {final_serial} สำเร็จ!"))
            self.gui_queue.put(lambda: self.status_label.configure(text_color="green"))
            self.update_next_serial_display()
            self.refresh_history_table()
        else:
            self.gui_queue.put(lambda: self.status_var.set("บันทึกไม่สำเร็จ"))
            self.gui_queue.put(lambda: self.status_label.configure(text_color="red"))

    def save_print_and_lock_action(self):
        threading.Thread(target=self._save_print_thread, daemon=True).start()

    def _save_print_thread(self):
        try:
            if not self.found_db_id:
                self.gui_queue.put(lambda: self.status_var.set("กรุณาค้นหา Material ก่อน"))
                return

            printer = self.printer_var.get()
            if not printer:
                self.gui_queue.put(lambda: self.status_var.set("กรุณาเลือกเครื่องพิมพ์"))
                return

            next_serial = self.get_and_increment_serial()
            if not next_serial: return

            now = datetime.now()
            running_no = f"{int(next_serial):04d}"
            final_serial = f"{now.strftime('%d%m%Y')}{running_no}"

            success = self.save_to_database(
                now.strftime("%Y-%m-%d %H:%M:%S"), float(self.weight_var.get()), float(self.unit_var.get()),
                int(self.pcs_var.get()), final_serial, self.found_db_id
            )

            if not success:
                self.gui_queue.put(lambda: self.status_var.set("บันทึกไม่สำเร็จ (ไม่พิมพ์)"))
                return

            # เตรียมข้อมูล
            data_for_printing = {
                'datetime': now.strftime("%d/%m/%Y %H:%M:%S"),
                'weight': self.weight_var.get(),
                'unit': self.unit_var.get(),
                'pcs': self.pcs_var.get(),
                'serial': final_serial,
                'material_number': self.found_material_number_var.get(),
                'material_name': self.found_material_name_var.get()
            }

            # สั่งพิมพ์
            self.print_label_directly(printer, data_for_printing)

            self.is_locked = True
            def lock_ui():
                self.status_var.set(f"พิมพ์ S/N: {final_serial} สำเร็จ! นำของออก...")
                self.status_label.configure(text_color="#00FF00")
                self.save_button.configure(state="disabled")
                self.print_button.configure(state="disabled", text="กรุณานำของออกจากเครื่องชั่ง")
            self.gui_queue.put(lock_ui)
            
            self.update_next_serial_display()
            self.refresh_history_table()

        except Exception as e:
            print(f"Print Error: {e}")
            self.gui_queue.put(lambda: self.status_var.set("Error: พิมพ์ไม่ได้"))

    def export_to_excel(self):
        start = self.start_time_entry.get().strip()
        end = self.end_time_entry.get().strip()
        threading.Thread(target=self._export_thread, args=(start, end), daemon=True).start()
    
    def _export_thread(self, start_str, end_str):
        try:
            if not start_str or not end_str:
                today = datetime.now().strftime("%d/%m/%Y")
                start_str, end_str = today, today
            
            api_url = f"{API_BASE_URL}/api/history/range"
            params = {'start': f"{start_str} 00:00", 'end': f"{end_str} 23:59"}
            
            resp = requests.get(api_url, params=params, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                if not data:
                    self.gui_queue.put(lambda: messagebox.showinfo("Info", "ไม่พบข้อมูล", parent=self))
                    return
                
                df = pd.DataFrame(data)
                df.rename(columns={
                    'timestamp': 'วันที่และเวลา', 'employee_id': 'รหัสพนักงาน',
                    'material_number': 'Material Number', 'material_name': 'Material Name',
                    'quantity': 'จำนวน'
                }, inplace=True)
                
                self.gui_queue.put(lambda: self._ask_save_excel(df))
            else:
                self.gui_queue.put(lambda: self.status_var.set("Export Failed"))
        except Exception as e:
            print(e)
            self.gui_queue.put(lambda: self.status_var.set("Export Error"))

    def _ask_save_excel(self, df):
        fn = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if fn:
            try:
                df.to_excel(fn, index=False)
                messagebox.showinfo("Success", f"Saved to {fn}", parent=self)
            except Exception as e:
                messagebox.showerror("Error", f"Save failed: {e}", parent=self)

    def refresh_history_table(self):
        def _task():
            try:
                today = datetime.now().strftime("%d/%m/%Y")
                params = {'start': f"{today} 00:00", 'end': f"{today} 23:59"}
                resp = requests.get(f"{API_BASE_URL}/api/history/range", params=params, timeout=5)
                if resp.status_code == 200:
                    self.gui_queue.put(lambda: self._update_table_ui(resp.json()))
                else:
                    self.gui_queue.put(lambda: self._update_table_ui([]))
            except:
                self.gui_queue.put(lambda: self._update_table_ui([]))
        threading.Thread(target=_task, daemon=True).start()

    def _update_table_ui(self, data):
        for item in self.history_table.get_children():
            self.history_table.delete(item)
        for r in data:
            ts = r.get('timestamp') or r.get('print_time')
            self.history_table.insert("", "end", values=(
                ts, r.get('material_number'), r.get('material_name'), r.get('quantity'), r.get('employee_id')
            ))
        self.update()

    def scale_reading_thread(self):
        ser = None
        last_weight_kg = 0.0
        while self.running:
            try:
                if ser and ser.is_open:
                    raw = ser.readline()
                    if raw:
                        data_str = raw.decode('utf-8', errors='ignore').strip()
                        if 'n/w:' in data_str:
                            val_str = data_str.replace('n/w:', '').replace('kg', '').strip()
                            last_weight_kg = float(val_str)
                        
                        if self.is_locked and last_weight_kg <= ZERO_THRESHOLD:
                            self.is_locked = False
                            def unlock():
                                self.status_var.set("พร้อมสำหรับชั่งชิ้นต่อไป...")
                                self.status_label.configure(text_color="green")
                                self.save_button.configure(state="normal")
                                self.print_button.configure(state="normal", text="บันทึกและพิมพ์")
                            self.gui_queue.put(unlock)

                        if not self.is_locked:
                            if 'n/w:' in data_str:
                                w_val = f"{(last_weight_kg * 1000):.1f}"
                                self.gui_queue.put(lambda: self.weight_var.set(w_val))
                            elif 'u/w:' in data_str:
                                u_val = data_str.replace('u/w:', '').strip()
                                self.gui_queue.put(lambda: self.unit_var.set(f"{float(u_val):.1f}"))
                            elif 'pcs:' in data_str:
                                p_val = data_str.replace('pcs:', '').strip()
                                self.gui_queue.put(lambda: self.pcs_var.set(p_val))
                else:
                    self.gui_queue.put(lambda: self.status_var.set("กำลังค้นหาเครื่องชั่ง..."))
                    self.gui_queue.put(lambda: self.status_label.configure(text_color="orange"))
                    
                    ports = serial.tools.list_ports.comports()
                    scale_port = next((p.device for p in ports if any(k in p.description for k in TARGET_DEVICE_KEYWORDS)), None)
                    
                    if scale_port:
                        self.gui_queue.put(lambda: self.status_var.set(f"เชื่อมต่อ {scale_port}.."))
                        ser = serial.Serial(scale_port, BAUD_RATE, timeout=1)
                        def connected():
                            self.status_var.set("เชื่อมต่อสำเร็จ!")
                            self.status_label.configure(text_color="green")
                        self.gui_queue.put(connected)
                    else:
                        self.gui_queue.put(lambda: self.status_var.set("ไม่พบเครื่องชั่ง"))
                        time.sleep(3)
            except Exception as e:
                print(f"Scale Error: {e}")
                self.gui_queue.put(lambda: self.status_var.set("การเชื่อมต่อหลุด!"))
                self.gui_queue.put(lambda: self.status_label.configure(text_color="red"))
                if ser: ser.close()
                ser = None
                time.sleep(3)

class LoginWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Employee Verification")
        try: self.iconbitmap(resource_path("logo1.ico"))
        except: pass
        self.geometry("350x180")
        self.transient(master)
        self.grab_set()
        
        ctk.CTkLabel(self, text="กรุณาใส่รหัสพนักงาน", font=ctk.CTkFont(size=16)).pack(pady=20)
        self.id_entry = ctk.CTkEntry(self, font=ctk.CTkFont(size=16), width=250)
        self.id_entry.pack(pady=5, padx=20)
        self.id_entry.focus()
        
        ctk.CTkButton(self, text="Enter", command=self.check_login, font=ctk.CTkFont(size=14, weight="bold")).pack(pady=20)
        self.bind('<Return>', self.check_login)
        self.employee_id = None

    def check_login(self, event=None):
        eid = self.id_entry.get()
        if eid in VALID_EMPLOYEE_IDS:
            self.employee_id = eid
            self.destroy()
        else:
            messagebox.showerror("Login Failed", "รหัสพนักงานไม่ถูกต้อง", parent=self)
            self.id_entry.delete(0, 'end')

if __name__ == "__main__":
    app = App()
    app.withdraw()
    login = LoginWindow(master=app)
    app.wait_window(login)

    if login.employee_id:
        app.current_employee_id = login.employee_id
        app.deiconify()
        if app.current_employee_id == 'admin':
            # Admin specific features if needed
            pass
        app.scale_thread.start()
        app.mainloop()
    else:
        app.destroy()