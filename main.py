from modules import Sportello

# --- CONFIGURAZIONE ---
PIN_SDA = 21
PIN_SCL = 22
PIN_STEPPER = [25, 26, 27, 14]
PIN_SERVO = 13
PIN_BUZZER = 16
PIN_LED = 17
PIN_DHT = 4
PIN_ULTRASONIC_TRIG = 18
PIN_ULTRASONIC_ECHO = 34
PIN_IR1 = 35
PIN_IR2 = 36
PIN_PIR = 39
PIN_ENCODER_CLK = 32
PIN_ENCODER_DT = 33
PIN_ENCODER_BTN = 19
PIN_HALL_SENSOR = 23

# Inizializza lo sportello (default: chiuso=150°, aperto=10°, parte chiuso)
sportello = Sportello(PIN_SERVO)

print(f"Test Sportello avviato. Stato iniziale: CHIUSO ({sportello.get_angolo()}°).")
print("Comandi disponibili: 'open', 'close', 'toggle', 'stato', 'q' per uscire.")

try:
    while True:
        comando = input("Comando > ").strip().lower()

        if comando == "open":
            sportello.apri()
            print(f"Sportello APERTO ({sportello.get_angolo()}°)")
        elif comando == "close":
            sportello.chiudi()
            print(f"Sportello CHIUSO ({sportello.get_angolo()}°)")
        elif comando == "toggle":
            sportello.toggle()
            stato = "APERTO" if sportello.is_aperto() else "CHIUSO"
            print(f"Sportello {stato} ({sportello.get_angolo()}°)")
        elif comando == "stato":
            stato = "APERTO" if sportello.is_aperto() else "CHIUSO"
            print(f"Stato attuale: {stato} ({sportello.get_angolo()}°)")
        elif comando == "q":
            break
        else:
            print("Comando non valido. Usa 'open', 'close', 'toggle', 'stato' o 'q'.")
finally:
    sportello.deinit()
    print("Sportello disattivato.")