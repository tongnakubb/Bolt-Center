import customtkinter as ctk
import requests
from tkinter import ttk, filedialog, messagebox
from tkinter.font import Font
import threading
import time
import serial
import serial.tools.list_ports
from datetime import datetime
import win32print
import pandas as pd

# --- ⚙️ การตั้งค่า ---
DEFAULT_PRINTER_NAME = "ZDesigner GT800 (ZPL)" 
TARGET_DEVICE_KEYWORD = 'USB Serial Port' 
BAUD_RATE = 9600
ZERO_THRESHOLD = 0.005
API_BASE_URL = "http://192.168.111.42:5000"

# -----------------------------
# --- 📝 TEMPLATES ---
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

TSC_TEMPLATE = """
SIZE 100 mm, 75 mm
GAP 3 mm, 0 mm
DIRECTION 1
CLS
; --- Frames ---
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
; --- Data ---
TEXT 75,65,"0",0,10,10,"Date:"
TEXT 425,65,"0",0,10,10,"DATETIME_PLACEHOLDER"
TEXT 75,125,"0",0,10,10,"Material Number:"
TEXT 425,125,"0",0,10,10,"MATERIAL_NUMBER_PLACEHOLDER"
TEXT 75,185,"0",0,10,10,"MATERIAL_NAME_PLACEHOLDER"
TEXT 75,250,"0",0,12,12,"Weight (g):"
TEXT 425,250,"0",0,12,12,"WEIGHT_PLACEHOLDER"
TEXT 75,310,"0",0,12,12,"Unit (g):"
TEXT 425,310,"0",0,12,12,"UNIT_PLACEHOLDER"
TEXT 75,370,"0",0,12,12,"Pcs:"
TEXT 425,370,"0",0,12,12,"PCS_PLACEHOLDER"
BARCODE 150,445,"128",80,1,0,3,3,"SERIAL_PLACEHOLDER"
TEXT 70,580,"0",0,9,9,"AnJi-NYK Logistics (Thailand) Co.Ltd"
PRINT 1
"""

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ระบบชั่งน้ำหนัก (Login)")
        
        # Setup Window
        window_width = 650
        window_height = 950
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        center_x = int(screen_width / 2 - window_width / 2)
        center_y = int(screen_height / 2 - window_height / 2)
        self.geometry(f"{window_width}x{window_height}+{center_x}+{center_y}")

        # --- Variables (Initialize) ---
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
        self.employee_id_var = ctk.StringVar()
        self.start_date_var = ctk.StringVar()
        self.end_date_var = ctk.StringVar()

        # --- Grid Config ---
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # เรียกหน้า Login ขึ้นมาก่อน
        self.show_login_screen()

        # Bind ปิดโปรแกรม
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def show_login_screen(self):
        # สร้าง Frame สำหรับ Login
        self.login_frame = ctk.CTkFrame(self, width=400, height=300)
        self.login_frame.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(self.login_frame, text="เข้าสู่ระบบ / Login", font=ctk.CTkFont(size=24, weight="bold")).pack(pady=(30, 20))

        ctk.CTkLabel(self.login_frame, text="กรุณากรอกรหัสพนักงาน:", font=ctk.CTkFont(size=16)).pack(pady=(0, 5))
        
        self.login_entry = ctk.CTkEntry(self.login_frame, textvariable=self.employee_id_var, width=250, height=40, font=ctk.CTkFont(size=16), placeholder_text="Employee ID")
        self.login_entry.pack(pady=10)
        self.login_entry.bind("<Return>", lambda event: self.verify_login()) # กด Enter เพื่อ Login ได้เลย

        login_btn = ctk.CTkButton(self.login_frame, text="เข้าใช้งาน", width=250, height=45, font=ctk.CTkFont(size=18, weight="bold"), fg_color="green", hover_color="darkgreen", command=self.verify_login)
        login_btn.pack(pady=20)

    def verify_login(self):
        emp_id = self.employee_id_var.get().strip()
        if not emp_id:
            messagebox.showwarning("แจ้งเตือน", "กรุณากรอกรหัสพนักงานก่อนเข้าใช้งาน")
            return
        
        # Login ผ่าน -> ทำลายหน้า Login ทิ้ง แล้วสร้างหน้าหลัก
        self.login_frame.destroy()
        self.title(f"โปรแกรมชั่งและบันทึกข้อมูล - ผู้ใช้งาน: {emp_id}")
        self.setup_main_interface()

    def setup_main_interface(self):
        # --- Main Interface Code (Moved from __init__) ---
        
        # Main Scrollable Frame
        main_frame = ctk.CTkScrollableFrame(self)
        main_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        main_frame.grid_columnconfigure(0, weight=1)

        # --- 1. Status & Info Section ---
        status_frame = ctk.CTkFrame(main_frame)
        status_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        status_frame.grid_columnconfigure(1, weight=1)
        
        # แสดงชื่อพนักงานที่ Login เข้ามา (Read-only)
        ctk.CTkLabel(status_frame, text="พนักงาน:", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=15, pady=(10,5), sticky="w")
        emp_label = ctk.CTkLabel(status_frame, textvariable=self.employee_id_var, font=ctk.CTkFont(size=16), text_color="#00FF00")
        emp_label.grid(row=0, column=1, padx=15, pady=(10,5), sticky="w")

        ctk.CTkLabel(status_frame, text="สถานะ:", font=ctk.CTkFont(size=18)).grid(row=1, column=0, padx=15, pady=(5,0), sticky="w")
        self.status_label = ctk.CTkLabel(status_frame, textvariable=self.status_var, font=ctk.CTkFont(size=18, weight="bold"), text_color="orange")
        self.status_label.grid(row=2, column=0, columnspan=2, padx=15, pady=(0, 10), sticky="w")
        
        ctk.CTkLabel(status_frame, text="ซีเรียลถัดไป:", font=ctk.CTkFont(size=16)).grid(row=3, column=0, padx=15, pady=5, sticky="w")
        self.serial_label = ctk.CTkLabel(status_frame, textvariable=self.next_serial_var, font=ctk.CTkFont(size=16, weight="bold"), text_color="#00FF00")
        self.serial_label.grid(row=3, column=1, padx=15, pady=5, sticky="w")

        # --- 2. Weighing Section ---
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

        # --- 3. Material & Printer Section ---
        search_action_frame = ctk.CTkFrame(main_frame)
        search_action_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")
        search_action_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(search_action_frame, text="ค้นหา Material Number / Material Name:", font=ctk.CTkFont(size=16)).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        self.part_search_entry = ctk.CTkEntry(search_action_frame, font=ctk.CTkFont(size=16), textvariable=self.search_var)
        self.part_search_entry.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="ew")
        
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
        except Exception:
            printer_list = [DEFAULT_PRINTER_NAME, "TSC TTP-345"]
        
        current_printer = DEFAULT_PRINTER_NAME if DEFAULT_PRINTER_NAME in printer_list else (printer_list[0] if printer_list else "")
        self.printer_var = ctk.StringVar(value=current_printer)
        self.printer_option = ctk.CTkOptionMenu(search_action_frame, variable=self.printer_var, values=printer_list)
        self.printer_option.grid(row=4, column=0, padx=15, pady=(0, 10), sticky="ew")

        # Action Buttons
        button_frame = ctk.CTkFrame(search_action_frame, fg_color="transparent")
        button_frame.grid(row=5, column=0, padx=15, pady=20, sticky="ew")
        button_frame.grid_columnconfigure((0, 1), weight=1)
        self.save_button = ctk.CTkButton(button_frame, text="บันทึกเท่านั้น", height=50, font=ctk.CTkFont(size=18), fg_color="green", command=self.save_action)
        self.save_button.grid(row=0, column=0, padx=(0, 10), sticky="ew")
        self.print_button = ctk.CTkButton(button_frame, text="บันทึกและพิมพ์", height=50, font=ctk.CTkFont(size=18, weight="bold"), fg_color="#228B22", hover_color="#3CB371", command=self.save_print_and_lock_action)
        self.print_button.grid(row=0, column=1, padx=(10, 0), sticky="ew")

        # --- 4. History & Export Section ---
        history_frame = ctk.CTkFrame(main_frame)
        history_frame.grid(row=3, column=0, padx=10, pady=10, sticky="nsew")
        history_frame.grid_columnconfigure(0, weight=1)
        history_frame.grid_rowconfigure(1, weight=1) 

        history_label = ctk.CTkLabel(history_frame, text="ประวัติการทำงาน (ล่าสุด)", font=ctk.CTkFont(size=14, weight="bold"))
        history_label.grid(row=0, column=0, padx=10, pady=(10,5), sticky="w")

        # Table
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", background="#2a2d2e", foreground="white", fieldbackground="#2a2d2e", borderwidth=0)
        style.configure("Treeview.Heading", background="#565b5e", foreground="white", font=Font(family="Segoe UI", size=11, weight="bold"))
        style.map('Treeview.Heading', background=[('active', '#6c7174')])

        columns = ("Time", "Employee ID", "Material Number", "Material Name", "Pcs")
        self.history_table = ttk.Treeview(history_frame, columns=columns, show="headings", height=10)
        self.history_table.grid(row=1, column=0, sticky="nsew", padx=5)
        
        self.history_table.heading("Time", text="เวลา")
        self.history_table.heading("Employee ID", text="รหัสพนักงาน")
        self.history_table.heading("Material Number", text="Material Number")
        self.history_table.heading("Material Name", text="Material Name")
        self.history_table.heading("Pcs", text="จำนวน")
        
        self.history_table.column("Time", width=120, anchor="center")
        self.history_table.column("Employee ID", width=100, anchor="center")
        self.history_table.column("Material Number", width=120, anchor="center")
        self.history_table.column("Material Name", width=180, anchor="center")
        self.history_table.column("Pcs", width=60, anchor="center")

        scrollbar = ctk.CTkScrollbar(history_frame, command=self.history_table.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.history_table.configure(yscrollcommand=scrollbar.set)

        # Export Bar
        export_frame = ctk.CTkFrame(history_frame, fg_color="transparent")
        export_frame.grid(row=3, column=0, columnspan=2, pady=10, sticky="ew")
        
        refresh_button = ctk.CTkButton(export_frame, text="รีเฟรชตาราง", width=100, command=self.refresh_history_table)
        refresh_button.pack(side="right", padx=5)

        ctk.CTkLabel(export_frame, text="Export จาก:").pack(side="left", padx=(5, 2))
        self.start_date_entry = ctk.CTkEntry(export_frame, width=90, placeholder_text="dd/mm/yyyy")
        self.start_date_entry.pack(side="left", padx=2)
        
        ctk.CTkLabel(export_frame, text="ถึง:").pack(side="left", padx=2)
        self.end_date_entry = ctk.CTkEntry(export_frame, width=90, placeholder_text="dd/mm/yyyy")
        self.end_date_entry.pack(side="left", padx=2)
        
        export_button = ctk.CTkButton(export_frame, text="Export Excel", width=100, fg_color="green", hover_color="darkgreen", command=self.export_to_excel_action)
        export_button.pack(side="left", padx=10)

        # --- Quit ---
        self.quit_button = ctk.CTkButton(self, text="ออกจากโปรแกรม", fg_color="gray", hover_color="#555555", command=self.on_closing)
        self.quit_button.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")

        # --- Init Background Tasks (Start ONLY after Login) ---
        self.search_var.trace("w", self.search_material) 
        self.update_next_serial_display()
        self.scale_thread = threading.Thread(target=self.scale_reading_thread, daemon=True)
        self.scale_thread.start()
        
        # Set Today's Date
        today_str = datetime.now().strftime("%d/%m/%Y")
        self.start_date_entry.insert(0, today_str)
        self.end_date_entry.insert(0, today_str)
        
        self.refresh_history_table()

    # --- Functions ---
    def search_material(self, *args):
        query = self.search_var.get().strip()
        if not query:
            self.found_material_number_var.set("--")
            self.found_material_name_var.set("--")
            self.found_db_id = None
            return

        def _search_task():
            try:
                api_url = f"{API_BASE_URL}/api/search-materials"
                params = {'q': query}
                response = requests.get(api_url, params=params, timeout=2)
                
                if response.status_code == 200:
                    result = response.json()
                    self.after(0, lambda: self.found_material_number_var.set(result.get('material_number', 'Error')))
                    self.after(0, lambda: self.found_material_name_var.set(result.get('material_name', '')))
                    self.found_db_id = result.get('id')
                else:
                    self.after(0, lambda: self.found_material_number_var.set("ไม่พบ"))
                    self.after(0, lambda: self.found_material_name_var.set("ไม่พบ"))
                    self.found_db_id = None
            except:
                pass

        threading.Thread(target=_search_task, daemon=True).start()

    def get_and_increment_serial(self):
        try:
            api_url = f"{API_BASE_URL}/api/create-serial"
            response = requests.post(api_url, timeout=3)
            if response.status_code == 200:
                return response.json().get('new_serial')
            else:
                self.after(0, lambda: self.status_var.set("ผิดพลาด: สร้าง S/N ไม่ได้!"))
                return None
        except Exception as e:
            print(f"Serial Error: {e}")
            self.after(0, lambda: self.status_var.set("ผิดพลาด: เชื่อมต่อ API ไม่ได้!"))
            return None

    def update_next_serial_display(self):
        def _task():
            try:
                api_url = f"{API_BASE_URL}/api/next-serial"
                response = requests.get(api_url, timeout=3)
                if response.status_code == 200:
                    val = response.json().get('next_serial', 'N/A')
                    self.after(0, lambda: self.next_serial_var.set(val))
                else:
                    self.after(0, lambda: self.next_serial_var.set("API Error"))
            except:
                self.after(0, lambda: self.next_serial_var.set("API Error"))
        threading.Thread(target=_task, daemon=True).start()

    def save_to_database(self, timestamp, weight, unit, pcs, serial, material_id):
        try:
            api_url = f"{API_BASE_URL}/api/save-weighing-data"
            payload = {
                'timestamp': timestamp,
                'weight': weight,
                'unit': unit,
                'pcs': pcs,
                'serial': serial,
                'material_id': material_id,
                'employee_id': self.employee_id_var.get() # Send Employee ID
            }
            response = requests.post(api_url, json=payload, timeout=3)
            return response.status_code == 201
        except Exception as e:
            print(f"Save Error: {e}")
            return False

    def save_action(self):
        threading.Thread(target=self._save_action_thread, daemon=True).start()

    def _save_action_thread(self):
        now = datetime.now()
        db_id_to_save = self.found_db_id
        
        if not db_id_to_save:
            self.after(0, lambda: self.status_var.set("กรุณาค้นหา Material ก่อน"))
            return
            
        next_serial = self.get_and_increment_serial()
        if not next_serial: return

        success = self.save_to_database(
            now.strftime("%Y-%m-%d %H:%M:%S"),
            float(self.weight_var.get()),
            float(self.unit_var.get()),
            int(self.pcs_var.get()),
            next_serial,
            db_id_to_save
        )

        if success:
            self.after(0, lambda: self.status_var.set(f"บันทึก S/N: {next_serial} สำเร็จ!"))
            self.after(0, lambda: self.status_label.configure(text_color="green"))
            self.update_next_serial_display()
            self.refresh_history_table()
        else:
            self.after(0, lambda: self.status_var.set("บันทึกไม่สำเร็จ"))
            self.after(0, lambda: self.status_label.configure(text_color="red"))

    def save_print_and_lock_action(self):
        threading.Thread(target=self._save_print_thread, daemon=True).start()

    def _save_print_thread(self):
        try:
            now = datetime.now()
            db_id_to_save = self.found_db_id
            
            if not db_id_to_save:
                self.after(0, lambda: self.status_var.set("กรุณาค้นหา Material ก่อน"))
                return

            printer_name = self.printer_var.get()
            if not printer_name:
                self.after(0, lambda: self.status_var.set("กรุณาเลือกเครื่องพิมพ์"))
                return

            next_serial = self.get_and_increment_serial()
            if not next_serial: return

            success = self.save_to_database(
                now.strftime("%Y-%m-%d %H:%M:%S"),
                float(self.weight_var.get()),
                float(self.unit_var.get()),
                int(self.pcs_var.get()),
                next_serial,
                db_id_to_save
            )
            
            if not success:
                self.after(0, lambda: self.status_var.set("บันทึก DB ไม่สำเร็จ (ไม่พิมพ์)"))
                return

            template = TSC_TEMPLATE if "TSC" in printer_name else ZPL_TEMPLATE
            final_data = template.replace("DATETIME_PLACEHOLDER", now.strftime("%d/%m/%Y %H:%M:%S"))
            final_data = final_data.replace("WEIGHT_PLACEHOLDER", self.weight_var.get())
            final_data = final_data.replace("UNIT_PLACEHOLDER", self.unit_var.get())
            final_data = final_data.replace("PCS_PLACEHOLDER", self.pcs_var.get())
            final_data = final_data.replace("SERIAL_PLACEHOLDER", str(next_serial))
            final_data = final_data.replace("MATERIAL_NUMBER_PLACEHOLDER", self.found_material_number_var.get())
            final_data = final_data.replace("MATERIAL_NAME_PLACEHOLDER", self.found_material_name_var.get())

            hPrinter = win32print.OpenPrinter(printer_name)
            try:
                hJob = win32print.StartDocPrinter(hPrinter, 1, ("Label Print", None, "RAW"))
                try:
                    win32print.StartPagePrinter(hPrinter)
                    win32print.WritePrinter(hPrinter, final_data.encode('utf-8'))
                    win32print.EndPagePrinter(hPrinter)
                finally:
                    win32print.EndDocPrinter(hPrinter)
            finally:
                win32print.ClosePrinter(hPrinter)

            self.is_locked = True
            self.after(0, lambda: self.status_var.set(f"พิมพ์ S/N: {next_serial} สำเร็จ! นำของออก..."))
            self.after(0, lambda: self.status_label.configure(text_color="cyan"))
            self.after(0, lambda: self.save_button.configure(state="disabled"))
            self.after(0, lambda: self.print_button.configure(state="disabled", text="กรุณานำของออกจากเครื่องชั่ง"))
            
            self.update_next_serial_display()
            self.refresh_history_table()

        except Exception as e:
            print(f"Print Error: {e}")
            self.after(0, lambda: self.status_var.set("Error: พิมพ์ไม่ได้"))

    def on_closing(self):
        self.running = False
        self.destroy()

    def refresh_history_table(self):
        def _task():
            try:
                api_url = f"{API_BASE_URL}/api/history/range"
                today_str = datetime.now().strftime("%d/%m/%Y")
                params = {'start': f"{today_str} 00:00", 'end': f"{today_str} 23:59"}
                
                response = requests.get(api_url, params=params, timeout=3)
                if response.status_code == 200:
                    self.after(0, lambda: self._update_table_ui(response.json()))
                else:
                    self.after(0, lambda: self._update_table_ui([]))
            except:
                self.after(0, lambda: self._update_table_ui([]))
        threading.Thread(target=_task, daemon=True).start()

    def export_to_excel_action(self):
        start_str = self.start_date_entry.get().strip()
        end_str = self.end_date_entry.get().strip()
        threading.Thread(target=self._export_thread, args=(start_str, end_str), daemon=True).start()

    def _export_thread(self, start_str, end_str):
        try:
            if not start_str or not end_str:
                today_str = datetime.now().strftime("%d/%m/%Y")
                start_str = today_str
                end_str = today_str
            
            api_url = f"{API_BASE_URL}/api/history/range"
            params = {'start': f"{start_str} 00:00", 'end': f"{end_str} 23:59"}

            response = requests.get(api_url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if not data:
                    self.after(0, lambda: self.status_var.set("ไม่มีข้อมูลให้ Export"))
                    return

                df = pd.DataFrame(data)
                
                rename_map = {
                    'print_time': 'Date/Time', 'timestamp': 'Date/Time',
                    'employee_id': 'Employee ID',
                    'material_number': 'Material Number',
                    'material_name': 'Material Name',
                    'quantity': 'Quantity', 'pcs': 'Quantity'
                }
                df = df.rename(columns=rename_map)
                cols = ['Date/Time', 'Employee ID', 'Material Number', 'Material Name', 'Quantity']
                cols = [c for c in cols if c in df.columns]
                df = df[cols]

                self.after(0, lambda: self._ask_save_file(df))
            else:
                 self.after(0, lambda: self.status_var.set("ดึงข้อมูลไม่สำเร็จ"))

        except Exception as e:
            print(f"Export Error: {e}")
            self.after(0, lambda: self.status_var.set("เกิดข้อผิดพลาดในการ Export"))

    def _ask_save_file(self, df):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            title="บันทึกไฟล์ Excel"
        )
        if file_path:
            try:
                df.to_excel(file_path, index=False)
                self.status_var.set(f"Export สำเร็จ ({len(df)} รายการ)")
                self.status_label.configure(text_color="green")
            except Exception as e:
                messagebox.showerror("Export Error", f"บันทึกไฟล์ไม่สำเร็จ: {e}")

    def _update_table_ui(self, data_to_display):
        for item in self.history_table.get_children():
            self.history_table.delete(item)

        for record in data_to_display:
            time_val = record.get('print_time') or record.get('timestamp')
            self.history_table.insert("", "end", values=(
                time_val,
                record.get('employee_id', ''), 
                record.get('material_number'), 
                record.get('material_name'),   
                record.get('quantity')
            ))
        self.update()

    def scale_reading_thread(self):
        ser = None
        last_weight_kg = 0.0
        while self.running:
            try:
                if ser and ser.is_open:
                    raw_data = ser.readline()
                    if raw_data:
                        data_string = raw_data.decode('utf-8', errors='ignore').strip()
                        if 'n/w:' in data_string:
                            value_str = data_string.replace('n/w:', '').replace('kg', '').strip()
                            last_weight_kg = float(value_str)
                        
                        if self.is_locked and last_weight_kg <= ZERO_THRESHOLD:
                            self.is_locked = False
                            self.after(0, lambda: self.status_var.set("พร้อมสำหรับชั่งชิ้นต่อไป..."))
                            self.after(0, lambda: self.status_label.configure(text_color="green"))
                            self.after(0, lambda: self.save_button.configure(state="normal"))
                            self.after(0, lambda: self.print_button.configure(state="normal", text="บันทึกและพิมพ์"))
                        
                        if not self.is_locked:
                            if 'n/w:' in data_string:
                                self.after(0, lambda: self.weight_var.set(f"{(last_weight_kg * 1000):.1f}"))
                            elif 'u/w:' in data_string:
                                value_str = data_string.replace('u/w:', '').strip()
                                self.after(0, lambda: self.unit_var.set(f"{float(value_str):.1f}"))
                            elif 'pcs:' in data_string:
                                value_str = data_string.replace('pcs:', '').strip()
                                self.after(0, lambda: self.pcs_var.set(value_str))
                else:
                    self.after(0, lambda: self.status_var.set("กำลังค้นหาเครื่องชั่ง..."))
                    self.after(0, lambda: self.status_label.configure(text_color="orange"))
                    
                    ports = serial.tools.list_ports.comports()
                    scale_port = next((p.device for p in ports if TARGET_DEVICE_KEYWORD in p.description), None)
                    
                    if scale_port:
                        self.after(0, lambda: self.status_var.set(f"กำลังเชื่อมต่อที่ {scale_port}..."))
                        ser = serial.Serial(scale_port, BAUD_RATE, timeout=1)
                        self.after(0, lambda: self.status_var.set("เชื่อมต่อสำเร็จ!"))
                        self.after(0, lambda: self.status_label.configure(text_color="green"))
                    else:
                        self.after(0, lambda: self.status_var.set("ไม่พบเครื่องชั่ง..."))
                        time.sleep(3)
            except Exception as e:
                print(f"Error in scale thread: {e}")
                self.after(0, lambda: self.status_var.set("การเชื่อมต่อหลุด!"))
                self.after(0, lambda: self.status_label.configure(text_color="red"))
                if ser: ser.close()
                ser = None
                time.sleep(3)

if __name__ == "__main__":
    app = App()
    app.mainloop()