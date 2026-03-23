import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox
import mysql.connector
import threading
import win32print
import win32ui
import win32con
from PIL import ImageWin, Image
import io
import datetime
import queue
import qrcode
import os

# --- ⚙️ การตั้งค่า ---
DEFAULT_PRINTER_NAME = "ZDesigner GT800 (ZPL)"
DB_CONFIG = {
    "host": "192.168.111.52",
    "port": 3307,
    "database": "anji_db",
    "user": "root",
    "password": "Anji@12345"
}

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Bolt Center - Label Print System")
        self.geometry("1100x800")
        ctk.set_appearance_mode("light") 
        
        self.gui_queue = queue.Queue()
        self.running = True

        # --- Variables ---
        self.search_var = ctk.StringVar()
        self.box_no_var = ctk.StringVar(value="1/1")
        self.printer_var = ctk.StringVar()
        
        # Data Variables (สำหรับ Preview บนหน้าจอ)
        self.line_name_var = ctk.StringVar(value="LINE --") # เพิ่มตัวแปรคุมชื่อ LINE
        self.part_no_var = ctk.StringVar(value="--")
        self.part_name_var = ctk.StringVar(value="--")
        self.model_var = ctk.StringVar(value="--")
        self.uloc_var = ctk.StringVar(value="--")
        self.supply_dolly_var = ctk.StringVar(value="--")
        self.supply_location_var = ctk.StringVar(value="--")
        self.found_db_id = None
        
        # คิวรอพิมพ์
        self.print_queue_data = []

        self.setup_ui()
        self.check_queue()

    def get_db_connection(self):
        try:
            return mysql.connector.connect(**DB_CONFIG)
        except Exception as e:
            print(f"DB Connection Error: {e}")
            return None

    def create_qr_image(self, data_text, size=50):
        if not data_text or data_text == "--":
            empty_img = Image.new('RGB', (size, size), color='white')
            return ctk.CTkImage(light_image=empty_img, size=(size, size))
            
        qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=4, border=1)
        qr.add_data(data_text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").get_image()
        return ctk.CTkImage(light_image=img, size=(size, size))

    def setup_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)

        # ================= LEFT PANEL (Controls & Queue) =================
        left_frame = ctk.CTkFrame(self, corner_radius=15, fg_color="#f8f9fa")
        left_frame.grid(row=0, column=0, padx=15, pady=15, sticky="nsew")
        
        # Title
        header_lbl = ctk.CTkLabel(left_frame, text="Label Print System", font=ctk.CTkFont(size=24, weight="bold"), text_color="#333333")
        header_lbl.pack(pady=(20, 10))

        # --- 1. Input Section ---
        input_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        input_frame.pack(fill="x", padx=25, pady=(5, 10))

        # Box No 
        box_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        box_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(box_frame, text="Box No:", font=ctk.CTkFont(size=16, weight="bold"), text_color="#555555").pack(side="left")
        ctk.CTkEntry(box_frame, textvariable=self.box_no_var, font=ctk.CTkFont(size=16), width=100, height=35).pack(side="left", padx=(15, 0))

        # Search / Scan 
        ctk.CTkLabel(input_frame, text="สแกน Part Number :", font=ctk.CTkFont(size=16, weight="bold"), text_color="#1976D2").pack(anchor="w")
        
        self.search_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        self.search_frame.pack(fill="x", pady=(5, 0)) 
        
        self.search_entry = ctk.CTkEntry(self.search_frame, textvariable=self.search_var, font=ctk.CTkFont(size=20), height=45, placeholder_text="สแกนบาร์โค้ดที่นี่...")
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", self.search_material)
        self.search_entry.bind("<KeyRelease>", self.on_search_key_release)
        self.search_entry.focus()
        
        search_btn = ctk.CTkButton(self.search_frame, text="ค้นหา", font=ctk.CTkFont(size=16, weight="bold"), width=70, height=45, fg_color="#1976D2", hover_color="#1565C0", command=self.search_material)
        search_btn.pack(side="left", padx=(10, 0))

        self.suggestion_frame = ctk.CTkScrollableFrame(left_frame, height=120, fg_color="#ffffff", border_width=1, border_color="#cccccc", corner_radius=5)

        # --- 2. Print Queue Table ---
        queue_header_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        queue_header_frame.pack(fill="x", padx=25, pady=(15, 5))
        
        self.queue_label_var = ctk.StringVar(value="รอพิมพ์ 0 ")
        ctk.CTkLabel(queue_header_frame, textvariable=self.queue_label_var, font=ctk.CTkFont(size=18, weight="bold"), text_color="#333333").pack(side="left")
        
        ctk.CTkButton(queue_header_frame, text="🗑️ ล้างคิว", font=ctk.CTkFont(size=14, weight="bold"), fg_color="#ef4444", hover_color="#dc2626", width=80, height=30, command=self.clear_queue).pack(side="right")

        queue_tree_frame = ctk.CTkFrame(left_frame, height=150)
        queue_tree_frame.pack(fill="x", padx=25)
        queue_tree_frame.pack_propagate(False)

        style = ttk.Style()
        style.theme_use("default")
        self.queue_table = ttk.Treeview(queue_tree_frame, columns=("No", "Part No", "Box"), show="headings")
        self.queue_table.heading("No", text="No")
        self.queue_table.heading("Part No", text="Part Number")
        self.queue_table.heading("Box", text="Box")
        self.queue_table.column("No", width=40, anchor="center")
        self.queue_table.column("Part No", width=160, anchor="w")
        self.queue_table.column("Box", width=60, anchor="center")
        self.queue_table.pack(fill="both", expand=True)

        # --- 3. Printer & Print A4 Button ---
        print_action_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        print_action_frame.pack(fill="x", padx=25, pady=(20, 10))
        
        ctk.CTkLabel(print_action_frame, text="เลือกเครื่องพิมพ์ A4:", font=ctk.CTkFont(size=14, weight="bold"), text_color="#555555").pack(anchor="w")
        try: printer_list = [p[2] for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)]
        except: printer_list = [DEFAULT_PRINTER_NAME]
        self.printer_var.set(printer_list[0] if printer_list else "")
        ctk.CTkOptionMenu(print_action_frame, variable=self.printer_var, values=printer_list, font=ctk.CTkFont(size=14), height=35).pack(fill="x", pady=(5, 15))

        self.print_btn = ctk.CTkButton(print_action_frame, text=" พิมพ์ 0", font=ctk.CTkFont(size=22, weight="bold"), height=60, fg_color="#22c55e", hover_color="#16a34a", text_color="white", command=self.print_action)
        self.print_btn.pack(fill="x")
        self.print_btn.configure(state="disabled")

        # ================= RIGHT PANEL (Preview & Info) =================
        right_frame = ctk.CTkFrame(self, corner_radius=10, fg_color="transparent")
        right_frame.grid(row=0, column=1, padx=10, pady=15, sticky="nsew")
        right_frame.grid_rowconfigure(0, weight=1)
        right_frame.grid_columnconfigure(0, weight=1)

        # Label Preview Card
        preview_card = ctk.CTkFrame(right_frame, corner_radius=15, fg_color="white", border_width=2, border_color="#E0E0E0")
        preview_card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))

        header_frame = ctk.CTkFrame(preview_card, fg_color="#FF4B4B", corner_radius=0)
        header_frame.pack(fill="x", pady=(10,0), padx=10)
        ctk.CTkLabel(header_frame, text="Bolt Center", font=ctk.CTkFont(size=24, weight="bold"), text_color="white").pack(side="left", padx=20, pady=10)
        
        # [แก้ตรงนี้] ผูกตัวหนังสือเข้ากับตัวแปร self.line_name_var 
        ctk.CTkLabel(header_frame, textvariable=self.line_name_var, font=ctk.CTkFont(size=24, weight="bold"), text_color="white").pack(side="right", padx=20, pady=10)

        details_frame = ctk.CTkFrame(preview_card, fg_color="transparent")
        details_frame.pack(fill="both", expand=True, padx=20, pady=20)
        details_frame.grid_columnconfigure(1, weight=1) 
        details_frame.grid_columnconfigure(2, weight=0) 

        def create_grid_row(parent, row_index, label_text, var):
            ctk.CTkLabel(parent, text=label_text, font=ctk.CTkFont(size=18, weight="bold"), width=150, anchor="w", text_color="#555555").grid(row=row_index, column=0, pady=8, sticky="w")
            ctk.CTkLabel(parent, textvariable=var, font=ctk.CTkFont(size=18), text_color="black").grid(row=row_index, column=1, pady=8, sticky="w", padx=10)

        create_grid_row(details_frame, 0, "Part no:", self.part_no_var)
        create_grid_row(details_frame, 1, "Part name:", self.part_name_var)
        create_grid_row(details_frame, 2, "MODEL:", self.model_var)
        create_grid_row(details_frame, 3, "ULOC:", self.uloc_var)
        create_grid_row(details_frame, 4, "Supply Dolly:", self.supply_dolly_var)
        create_grid_row(details_frame, 5, "Supply Location:", self.supply_location_var)

        self.part_qr_label = ctk.CTkLabel(details_frame, text="")
        self.part_qr_label.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(10, 0))
        self.supply_qr_label = ctk.CTkLabel(details_frame, text="")
        self.supply_qr_label.grid(row=4, column=2, rowspan=2, sticky="se", padx=(10, 0))

        empty_qr = self.create_qr_image("--")
        self.part_qr_label.configure(image=empty_qr)
        self.supply_qr_label.configure(image=empty_qr)

        # History Table
        history_frame = ctk.CTkFrame(right_frame, height=150)
        history_frame.grid(row=1, column=0, sticky="ew")
        history_frame.grid_propagate(False)
        history_frame.grid_columnconfigure(0, weight=1)
        history_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(history_frame, text="ประวัติการพิมพ์ (สำเร็จแล้ว)", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=5)
        self.history_table = ttk.Treeview(history_frame, columns=("Time", "Part No", "Box No"), show="headings")
        self.history_table.heading("Time", text="เวลา")
        self.history_table.heading("Part No", text="Part Number")
        self.history_table.heading("Box No", text="Box No")
        self.history_table.column("Time", width=120, anchor="center")
        self.history_table.column("Part No", width=200, anchor="center")
        self.history_table.column("Box No", width=80, anchor="center")
        self.history_table.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0,10))

    def check_queue(self):
        try:
            while True:
                task = self.gui_queue.get_nowait()
                task()
        except queue.Empty:
            pass
        finally:
            self.after(100, self.check_queue)

    def on_search_key_release(self, event):
        if event.keysym in ('Up', 'Down', 'Left', 'Right', 'Return'): return
        query = self.search_var.get().strip()
        if len(query) < 2:
            self.suggestion_frame.pack_forget()
            return
        threading.Thread(target=self._fetch_suggestions, args=(query,), daemon=True).start()

    def _fetch_suggestions(self, query):
        conn = self.get_db_connection()
        if conn:
            try:
                cursor = conn.cursor(dictionary=True)
                sql = """
                    SELECT TRIM(material_number) as part_number, material_name as part_name_eng 
                    FROM material 
                    WHERE material_number LIKE %s OR material_name LIKE %s 
                    LIMIT 8
                """
                search_term = f"%{query}%"
                cursor.execute(sql, (search_term, search_term))
                results = cursor.fetchall()
                self.gui_queue.put(lambda: self._update_suggestions(results))
            except: pass
            finally: conn.close()

    def _update_suggestions(self, results):
        for widget in self.suggestion_frame.winfo_children(): widget.destroy()
        if results:
            self.suggestion_frame.pack(fill="x", padx=20, pady=(0, 10), after=self.search_frame)
            for r in results:
                name = r['part_name_eng'] if r['part_name_eng'] else "No Name"
                display_text = f"{r['part_number']} | {name}"
                btn = ctk.CTkButton(self.suggestion_frame, text=display_text, fg_color="transparent", text_color="#333333", hover_color="#e0e0e0", anchor="w", font=ctk.CTkFont(size=14), command=lambda t=display_text: self.on_suggestion_select(t))
                btn.pack(fill="x", pady=2)
        else:
            self.suggestion_frame.pack_forget()

    def on_suggestion_select(self, selected_text):
        part_number = selected_text.split(" | ")[0].strip()
        self.search_var.set(part_number)
        self.suggestion_frame.pack_forget()
        self.search_material() 

    def search_material(self, event=None):
        query = self.search_var.get().strip()
        self.suggestion_frame.pack_forget() 
        if not query:
            return

        def _task():
            conn = self.get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor(dictionary=True)
                    sql = """
                        SELECT 
                            m.id AS part_id, 
                            TRIM(m.material_number) AS part_number, 
                            m.material_name AS part_name_eng, 
                            pf.model, 
                            pf.uloc, 
                            pf.supply_dolly, 
                            pf.supply_location
                        FROM material m 
                        LEFT JOIN pfep pf ON m.id = pf.material_id
                        WHERE TRIM(m.material_number) = %s 
                        LIMIT 1
                    """
                    cursor.execute(sql, (query,))
                    result = cursor.fetchone()
                    if result: 
                        self.gui_queue.put(lambda: self.update_display_and_queue(result))
                    else:
                        self.gui_queue.put(lambda: self.show_error("ไม่พบข้อมูล", f"ไม่พบ Part Number '{query}' ในระบบ"))
                        self.gui_queue.put(self.reset_display)
                except Exception as e: self.gui_queue.put(lambda: self.show_error("DB Error", str(e)))
                finally: conn.close()
            else: self.gui_queue.put(lambda: self.show_error("Connection Error", "เชื่อมต่อฐานข้อมูลไม่ได้"))
        threading.Thread(target=_task, daemon=True).start()

    def update_display_and_queue(self, data):
        self.found_db_id = data['part_id']
        part_no_val = data['part_number'] or "--"
        sup_loc_val = data['supply_location'] or "--"
        
        # --- อัปเดตชื่อ LINE บนหน้าจอ ---
        if sup_loc_val and sup_loc_val != "--":
            line_prefix = sup_loc_val.split("-")[0]
            self.line_name_var.set(f"LINE {line_prefix}")
        else:
            self.line_name_var.set("LINE --")

        self.part_no_var.set(part_no_val)
        self.part_name_var.set(data['part_name_eng'] or "--")
        self.model_var.set(data['model'] or "--")
        self.uloc_var.set(data['uloc'] or "--")
        self.supply_dolly_var.set(data['supply_dolly'] or "--")
        self.supply_location_var.set(sup_loc_val)
        
        self.part_qr_label.configure(image=self.create_qr_image(part_no_val))
        self.supply_qr_label.configure(image=self.create_qr_image(sup_loc_val))
        
        queue_item = {
            "part_no": part_no_val,
            "part_name": data['part_name_eng'] or "--",
            "model": data['model'] or "--",
            "uloc": data['uloc'] or "--",
            "supply_dolly": data['supply_dolly'] or "--",
            "box_no": self.box_no_var.get(),
            "supply_location": sup_loc_val
        }
        self.print_queue_data.append(queue_item)
        self.update_queue_ui()
        
        self.search_var.set("")
        self.search_entry.focus()

    def reset_display(self):
        self.found_db_id = None
        self.line_name_var.set("LINE --") # รีเซ็ตชื่อหน้าจอ
        self.part_no_var.set("--")
        self.part_name_var.set("--")
        self.model_var.set("--")
        self.uloc_var.set("--")
        self.supply_dolly_var.set("--")
        self.supply_location_var.set("--")
        empty_qr = self.create_qr_image("--")
        self.part_qr_label.configure(image=empty_qr)
        self.supply_qr_label.configure(image=empty_qr)

    def show_error(self, title, msg):
        messagebox.showerror(title, msg, parent=self)

    def update_queue_ui(self):
        for item in self.queue_table.get_children():
            self.queue_table.delete(item)
            
        for i, item in enumerate(self.print_queue_data):
            self.queue_table.insert("", "end", values=(i+1, item["part_no"], item["box_no"]))
            
        count = len(self.print_queue_data)
        self.queue_label_var.set(f"🛒 คิวรอพิมพ์ ({count} ดวง)")
        
        if count > 0:
            self.print_btn.configure(state="normal", text=f"พิมพ์ A4 ({count} )")
        else:
            self.print_btn.configure(state="disabled", text="พิมพ์ A4 (0)")

    def clear_queue(self):
        self.print_queue_data.clear()
        self.update_queue_ui()

    def print_action(self):
        if not self.print_queue_data: return
        printer = self.printer_var.get()
        threading.Thread(target=self._execute_print_a4, args=(printer, list(self.print_queue_data)), daemon=True).start()
        self.clear_queue() 

    def _execute_print_a4(self, printer_name, queue_data):
        try:
            hPrinter = win32print.OpenPrinter(printer_name)
            hdc = win32ui.CreateDC()
            hdc.CreatePrinterDC(printer_name)
            
            dpi_x = hdc.GetDeviceCaps(win32con.LOGPIXELSX)
            dpi_y = hdc.GetDeviceCaps(win32con.LOGPIXELSY)

            def mm2px_x(mm): return int(mm / 25.4 * dpi_x)
            def mm2px_y(mm): return int(mm / 25.4 * dpi_y)
            
            f_header = win32ui.CreateFont({"name": "Arial", "height": mm2px_y(6), "weight": 700})
            f_label = win32ui.CreateFont({"name": "Arial", "height": mm2px_y(4), "weight": 700})
            f_name_val = win32ui.CreateFont({"name": "Arial", "height": mm2px_y(3.2), "weight": 700, "italic": 1})
            f_data_val = win32ui.CreateFont({"name": "Arial", "height": mm2px_y(3.2), "weight": 400})
            f_footer = win32ui.CreateFont({"name": "Arial", "height": mm2px_y(2.5), "weight": 400})

            pen_thick = win32ui.CreatePen(win32con.PS_SOLID, 5, 0)
            pen_thin = win32ui.CreatePen(win32con.PS_SOLID, 2, 0)

            def draw_text(text, font, x_mm, y_mm):
                hdc.SelectObject(font)
                hdc.TextOut(mm2px_x(x_mm), mm2px_y(y_mm), str(text))

            def draw_text_centered(text, font, base_x_mm, y_mm, width_mm):
                hdc.SelectObject(font)
                (w, h) = hdc.GetTextExtent(str(text))
                start_px = mm2px_x(base_x_mm)
                width_px = int(width_mm / 25.4 * dpi_x)
                pos_x = start_px + (width_px - w) // 2
                hdc.TextOut(pos_x, mm2px_y(y_mm), str(text))

            def draw_qr_on_paper(data_text, x_mm, y_mm, size_mm=6):
                if not data_text or data_text == "--": return
                try:
                    qr = qrcode.QRCode(version=1, box_size=4, border=1)
                    qr.add_data(data_text)
                    qr.make(fit=True)
                    img = qr.make_image(fill_color="black", back_color="white").get_image()
                    dib = ImageWin.Dib(img)
                    dest_w = mm2px_x(size_mm)
                    dest_h = mm2px_y(size_mm)
                    dest_x = mm2px_x(x_mm)
                    dest_y = mm2px_y(y_mm)
                    dib.draw(hdc.GetHandleOutput(), (dest_x, dest_y, dest_x + dest_w, dest_y + dest_h))
                except Exception as e: print(f"QR Error: {e}")

            hdc.StartDoc("Bolt Center A4 Labels")

            LABELS_PER_PAGE = 8
            MARGIN_X = 1    
            MARGIN_Y = 5    
            LABEL_W = 92    
            LABEL_H = 67    
            GAP_X = 10      
            GAP_Y = 3       

            for i, data in enumerate(queue_data):
                if i % LABELS_PER_PAGE == 0:
                    hdc.StartPage()

                pos_on_page = i % LABELS_PER_PAGE
                col = pos_on_page % 2
                row = pos_on_page // 2

                base_x = MARGIN_X + col * (LABEL_W + GAP_X)
                base_y = MARGIN_Y + row * (LABEL_H + GAP_Y)

                hdc.SelectObject(pen_thick)
                hdc.Rectangle((mm2px_x(base_x + 2), mm2px_y(base_y + 2), mm2px_x(base_x + LABEL_W), mm2px_y(base_y + LABEL_H)))

                hdc.SelectObject(pen_thin)
                hdc.MoveTo(mm2px_x(base_x + 2), mm2px_y(base_y + 12)); hdc.LineTo(mm2px_x(base_x + LABEL_W), mm2px_y(base_y + 12))
                
                y_lines = [26, 33, 39, 45, 51, 63]
                for y in y_lines:
                    hdc.MoveTo(mm2px_x(base_x + 2), mm2px_y(base_y + y)); hdc.LineTo(mm2px_x(base_x + LABEL_W), mm2px_y(base_y + y))

                line_box_x = 68
                hdc.MoveTo(mm2px_x(base_x + line_box_x), mm2px_y(base_y + 45)); hdc.LineTo(mm2px_x(base_x + line_box_x), mm2px_y(base_y + 51))

                draw_text("Bolt Center", f_header, base_x + 4, base_y + 4)
                
                sup_loc = data["supply_location"]
                if sup_loc and sup_loc != "--":
                    line_prefix = sup_loc.split("-")[0] 
                    line_text = f"LINE {line_prefix}"
                else:
                    line_text = "LINE --" 
                
                draw_text(line_text, f_header, base_x + 58, base_y + 4)

                draw_text("Part no : ", f_label, base_x + 4, base_y + 17)
                draw_text(data["part_no"], f_header, base_x + 22, base_y + 16.5)

                draw_text("Part name : ", f_label, base_x + 4, base_y + 27.5)
                draw_text(data["part_name"], f_name_val, base_x + 25, base_y + 28)

                draw_text("MODEL : ", f_label, base_x + 4, base_y + 34)
                draw_text(data["model"], f_name_val, base_x + 22, base_y + 34.5)

                draw_text("ULOC : ", f_label, base_x + 4, base_y + 40)
                draw_text(data["uloc"], f_data_val, base_x + 18, base_y + 40.5)

                draw_text("Supply Dolly : ", f_label, base_x + 4, base_y + 46)
                draw_text(data["supply_dolly"], f_data_val, base_x + 29, base_y + 46.5)
                draw_text(f"Box no : {data['box_no']}", f_label, base_x + 70, base_y + 46)

                draw_text("Supply Location : ", f_label, base_x + 4, base_y + 55)
                draw_text(data["supply_location"], f_data_val, base_x + 36, base_y + 55.5)

                draw_text_centered("AnJi-NYK logistics (Thailand) Co., Ltd.", f_footer, base_x, base_y + 64, LABEL_W)

                draw_qr_on_paper(data["part_no"], x_mm=base_x + 78, y_mm=base_y + 12.5, size_mm=13)
                draw_qr_on_paper(data["supply_location"], x_mm=base_x + 78, y_mm=base_y + 52.5, size_mm=10)

                if (i + 1) % LABELS_PER_PAGE == 0 or i == len(queue_data) - 1:
                    hdc.EndPage()

            hdc.EndDoc()
            win32print.ClosePrinter(hPrinter)
            hdc.DeleteDC()

            now_str = datetime.datetime.now().strftime("%H:%M:%S")
            for d in queue_data:
                self.gui_queue.put(lambda d=d: self.history_table.insert("", 0, values=(now_str, d["part_no"], d["box_no"])))
            self.gui_queue.put(lambda: messagebox.showinfo("Success", f"สั่งพิมพ์ A4 ({len(queue_data)} ดวง) เรียบร้อยแล้ว!", parent=self))

        except Exception as e:
            self.gui_queue.put(lambda: messagebox.showerror("Print Error", f"ไม่สามารถพิมพ์ได้:\n{str(e)}", parent=self))

if __name__ == "__main__":
    app = App()
    app.mainloop()