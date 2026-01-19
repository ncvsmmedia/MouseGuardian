import time
import threading
import socket
import requests
import json
import os
import sys
import ctypes
from ctypes import wintypes
import win32api
import win32con

# === НАСТРОЙКИ (ЗАМЕНИТЕ НА СВОИ) ===
TELEGRAM_BOT_TOKEN = "YOUR_BOT_TOKEN"
TELEGRAM_CHAT_ID = "YOUR_CHAT_ID"
# ====================================

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

# Константы для отслеживания устройств
DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVTYP_DEVICEINTERFACE = 0x00000005
GUID_DEVINTERFACE_MOUSE = "{4d1e55b2-f16f-11cf-88cb-001111000030}"

class DEV_BROADCAST_DEVICEINTERFACE(ctypes.Structure):
    _fields_ = [
        ('dbcc_size', wintypes.DWORD),
        ('dbcc_devicetype', wintypes.DWORD),
        ('dbcc_reserved', wintypes.DWORD),
        ('dbcc_classguid', ctypes.c_byte * 16),
        ('dbcc_name', wintypes.WCHAR * 256)
    ]

class MouseMonitor:
    def __init__(self):
        self.computer_name = socket.gethostname()
        self.start_time = time.time()
        self.last_disconnect = 0
        self.disconnect_time = None
        self.hwnd = None
        
    def _send_telegram(self, message):
        """Отправка сообщения в Telegram с обработкой ошибок"""
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            payload = {
                'chat_id': TELEGRAM_CHAT_ID,
                'text': message,
                'parse_mode': 'HTML'
            }
            requests.post(url, json=payload, timeout=3)
        except Exception as e:
            with open('mouse_monitor_errors.log', 'a') as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Telegram error: {str(e)}\n")

    def _create_window(self):
        """Создание скрытого окна для получения системных событий"""
        def wnd_proc(hwnd, msg, wparam, lparam):
            if msg == win32con.WM_DEVICECHANGE:
                if wparam == DBT_DEVICEARRIVAL or wparam == DBT_DEVICEREMOVECOMPLETE:
                    dbhdr = ctypes.cast(lparam, ctypes.POINTER(DEV_BROADCAST_DEVICEINTERFACE)).contents
                    if dbhdr.dbcc_devicetype == DBT_DEVTYP_DEVICEINTERFACE:
                        guid = ''.join(f'{b:02x}' for b in dbhdr.dbcc_classguid)
                        if GUID_DEVINTERFACE_MOUSE[1:-1].lower() in guid.lower():
                            self._handle_mouse_event(wparam == DBT_DEVICEREMOVECOMPLETE)
            return win32api.DefWindowProc(hwnd, msg, wparam, lparam)
        
        wc = win32api.WNDCLASS()
        wc.lpfnWndProc = wnd_proc
        wc.lpszClassName = "MouseMonitorClass"
        class_atom = win32api.RegisterClass(wc)
        
        self.hwnd = win32api.CreateWindow(
            class_atom, "MouseMonitor", 0, 0, 0, 0, 0,
            0, 0, wc.hInstance, None
        )
        
        # Регистрация для уведомлений об устройствах
        filter_ = ctypes.create_string_buffer(
            b"\\?\USB#VID_*&PID_*#{4d1e55b2-f16f-11cf-88cb-001111000030}"
        )
        user32.RegisterDeviceNotificationA(
            self.hwnd,
            ctypes.byref(ctypes.create_string_buffer(b'\x05\x00\x00\x00' + b'\x00'*20)),
            0x00000001  # DEVICE_NOTIFY_WINDOW_HANDLE
        )

    def _handle_mouse_event(self, is_disconnect):
        current_time = time.time()
        uptime = current_time - self.start_time
        
        if is_disconnect:
            self.disconnect_time = current_time
            message = (
                f"⚠️ <b>Мышь отключена</b>\n"
                f"🖥️ ПК: {self.computer_name}\n"
                f"⏱️ Аптайм: {uptime:.1f} сек"
            )
            self._send_telegram(message)
        elif self.disconnect_time:
            downtime = current_time - self.disconnect_time
            status = "⚡ Быстрое переподключение" if downtime < 2 else "✅ Мышь подключена"
            message = (
                f"{status}\n"
                f"🖥️ ПК: {self.computer_name}\n"
                f"⏱️ Аптайм: {uptime:.1f} сек\n"
                f"🔴 Длительность отключения: {downtime:.3f} сек"
            )
            self._send_telegram(message)
            self.disconnect_time = None

    def _message_loop(self):
        """Основной цикл обработки сообщений Windows"""
        try:
            while True:
                win32api.PumpWaitingMessages()
                time.sleep(0.01)  # Минимальная задержка для снижения нагрузки
        except Exception as e:
            with open('mouse_monitor_errors.log', 'a') as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Critical error: {str(e)}\n")

    def start(self):
        """Запуск монитора в фоновом потоке"""
        # Установка низкого приоритета процесса
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000040)  # BELOW_NORMAL_PRIORITY_CLASS
        
        self._create_window()
        thread = threading.Thread(target=self._message_loop, daemon=True)
        thread.start()
        print("✅ Мониторинг мыши запущен (событийный режим)")
        return thread

if __name__ == "__main__":
    # Проверка настроек
    if "YOUR_BOT_TOKEN" in TELEGRAM_BOT_TOKEN or "YOUR_CHAT_ID" in TELEGRAM_CHAT_ID:
        print("❌ ОШИБКА: Необходимо указать реальные данные Telegram бота!")
        print("1. Создайте бота через @BotFather в Telegram")
        print("2. Получите токен и свой chat_id (@userinfobot)")
        print("3. Замените значения в начале скрипта")
        sys.exit(1)
    
    monitor = MouseMonitor()
    monitor.start()
    
    print("Нажмите Ctrl+C для остановки...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n⏹️ Мониторинг остановлен")
