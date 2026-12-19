# Piano di Implementazione Definitivo — ZenDock (ESP32 MicroPython + EMQX + Node-RED)

> [!IMPORTANT]
> **Stato Attuale:** Questo documento definisce l'architettura completa e aggiornata di **ZenDock** recependo tutte le specifiche funzionali di **ZenMode**, **Multi-Sveglia**, **Modalità Sonno**, **UI OLED**, **Orologio Meccanico con persistenza Flash/Recovery**, i **risultati del collaudo hardware sui 12 driver** (`tools/`, `sensors/`, `test/` già implementati e tarati) e lo stack **Docker (EMQX + Node-RED Dashboard 2.0)** comprensivo dei controlli di **setup dinamico dei sensori in range definiti** richiesti dalla traccia.

---

## 1. Specifica Funzionale Completa & Decisioni Architetturali

### 1.1 Modalità ZenDock (Focus & Vano Smartphone)
1. **Impostazione Timer & Apertura Vano:** dalla schermata *Modalità ZenDock* si imposta la durata del timer Zen tramite rotazione dell'encoder; alla conferma (pressione encoder) il servo apre automaticamente il cassetto (`10°`) per l'inserimento dello smartphone.
2. **Chiusura a 1 o 2 Pressioni dell'Encoder:**
   - **1 pressione (Single Click):** chiude il vano (`180°`) e avvia la sequenza di controllo e partenza ZenMode.
   - **2 pressioni (Double Click):** chiude il vano (`180°`) ed **esce dalla Modalità Zen** (annullamento pulito).
3. **Controllo Chiusura Fisica (Sensore Hall 49E `DO` su `GPIO 23`, `1 = chiuso / 0 = aperto`):**
   - Se lo stato logico del servo è *chiuso*, ma il sensore Hall rileva che il vano è fisicamente *rimasto aperto* (blocco meccanico o mancata chiusura entro timeout, oppure apertura imprevista durante la sessione): **forza la riapertura** del vano (`10°`), mostra un **avviso su OLED**, emette un suono di errore e, se la Modalità Zen era avviata, **esce automaticamente dalla Modalità Zen** registrando `door_fault`.
4. **Controllo Presenza Telefono (Doppio Sensore IR `GPIO 35`, `GPIO 36/VP`):**
   - Eseguito *una volta confermata la chiusura fisica del vano*:
     - **Telefono NON rilevato:** mostra avviso su OLED, emette suono sul Buzzer ed **esce dalla Modalità Zen**.
     - **Telefono rilevato:** avvia il timer Zen e visualizza il **tempo Zen residuo** sull'OLED.
5. **Interazione Ultrasuoni (`HC-SR04`, `TRIG 18`, `ECHO 34`) — Rilevamento Mano:**
   - **Caso A — Dopo la fine del timer Zen (`OVERTIME_WAIT`):** allo scadere del timer il cassetto resta chiuso finché l'utente non passa la mano sul sensore ultrasuoni per aprire il cassetto. Il sistema registra il **tempo extra (`extra_closed_s`)** in cui il vano è rimasto chiuso oltre il timer e lo invia alla dashboard Node-RED.
   - **Caso B — Prima della fine del timer Zen (`ACTIVE` → `CONFIRM_EARLY_OPEN`):** se rileva la mano, chiede **conferma tramite encoder** su OLED per aprire il vano anticipatamente (annullabile o con timeout automatico di ritorno al countdown). Se confermato, apre il vano, registra l'**apertura anticipata** (`early_opened`, minuti effettivi vs target) e la comunica a Node-RED.
6. **Segnalazione LED (`GPIO 17`) con Arbitraggio di Priorità:**
   - Il LED segnala la presenza del telefono all'interno del vano (luce fissa quando rilevato da IR).
   - **Gerarchia di priorità gestita da `LedManager`:**
     1. **Massima:** Sveglia che suona (lampeggiamento sincronizzato con Buzzer e schermo OLED).
     2. **Media:** Breve avviso/errore (es. Hall fault / telefono assente).
     3. **Base:** Presenza smartphone nel vano (LED acceso fisso).

### 1.2 Modalità Sveglia & Modalità Sonno
1. **Multi-Sveglia & Coesistenza con ZenDock:**
   - Premendo su *Modalità Sveglia* si accede al menu dedicato (ON/OFF e gestione di **più sveglie** configurabili con encoder).
   - Può **coesistere contemporaneamente** con una sessione ZenDock attiva.
   - **Sincronizzazione bidirezionale con Node-RED:** elenco sveglie gestibile sia da ESP32 che dalla Dashboard Node-RED (`zendock/alarms/state` ↔ `zendock/alarms/set`).
2. **Modalità Sonno (nel menu Sveglia):**
   - Selezionando *Modalità Sonno*, il sistema chiede **a che ora far finire la Modalità Sonno** e **imposta automaticamente una sveglia a quell'ora**.
   - Una volta confermato l'orario, il sistema entra in **blocco completo** (`SLEEP_LOCKED`) e registra il tempo trascorso.
   - **Interruzione anticipata:** richiede **3 pressioni dell'encoder (Triple Click)**; il sistema si sblocca, rimuove/disattiva la sveglia automatica del sonno e registra **solo il tempo effettivamente passato** (`interrupted_early = true`).
   - **Completamento:** allo scattare/spegnimento della sveglia del sonno registra l'intera durata (`interrupted_early = false`).
   - **Widget "Qualità del Sonno" su Node-RED:** nella sezione Sveglia della Dashboard Node-RED, alimentato dai record `sleep_session`.
3. **Suoneria & Spegnimento Sveglia:**
   - **Segnalazione:** combinazione sincronizzata di **LED lampeggiante** (priorità massima su presenza telefono) + **Buzzer** (suono sempre uniforme Giorno/Notte) + **lampeggiamento schermo OLED con l'orario**.
   - **Spegnimento:** tramite **scuotimento dell'accelerometro MPU-6050** (*Shake-to-Stop*).

### 1.3 Interfaccia Utente (OLED 128×64) & Sensori Ambientali
- **5 Schermate Principali (navigazione circolare con Encoder):**
  1. **`HOME`:** orario digitale (`HH:MM`), stato Wi-Fi (`Connesso`/`Non connesso`), stato Sveglia (`Almeno 1 attiva`/`Tutte disattivate`), temperatura (`°C`) e umidità (`%`) da DHT22.
  2. **`ZENDOCK`:** impostazione timer Zen, apertura/chiusura vano (1/2 click), stato countdown, avvisi Hall/IR, conferma apertura anticipata.
  3. **`SVEGLIA`:** toggle ON/OFF, gestione multi-sveglia (aggiungi/modifica/elimina) e sotto-schermata **`MODALITÀ SONNO`**.
  4. **`WI-FI`:** mostra la rete attualmente connessa; se **non connesso**, mostra le **reti conosciute** (ricevute/salvate in `wifi.json` via Node-RED) **attualmente disponibili** nello scan Wi-Fi, permettendo la connessione.
  5. **`OROLOGIO / RECOVERY`:** impostazione separata di **Orario Logico** (aggiornabile anche via Wi-Fi) e **Orario Meccanico (Schermata Recovery)** per riallineare manualmente le lancette fisiche in caso di disallineamento.
- **Gestione Display & Tema:**
  - Accensione display via **PIR (`GPIO 39/VN`)** quando rileva presenza vicina **oppure** tramite uso dell'**Encoder** (o eventi sveglia/avvisi).
  - Spegnimento automatico dopo **1 minuto (60 secondi)** dall'ultima interazione (configurabile da Node-RED nel range **1 – 5 minuti**, ossia `60 – 300 s`).
  - **Tema Chiaro / Scuro (GY-2561 con isteresi):** controlla **esclusivamente lo schermo OLED**: Giorno = sfondo bianco e scritte nere (`oled.invert(True)`); Notte = sfondo nero e scritte bianche (`oled.invert(False)`).
- **Soft Reset 7 Secondi:** pressione continua per **7 secondi** del pulsante encoder (`GPIO 19`) **in qualsiasi schermata o modalità** (inclusa Modalità Sonno bloccata!) → overlay countdown annullabile prima dei 7s → salvataggio stato Flash → `machine.reset()`.

### 1.4 Orologio Meccanico Sincronizzato (Step Motor + Persistenza Flash + Auto-Recovery)
- **Doppia rappresentazione temporale gestita da `ClockSync` + `Clock`:**
  - **Orario Logico (`logical_minutes`):** mantenuto dall'RTC, impostabile da UI o aggiornato automaticamente via Wi-Fi (`zendock/time/sync` / NTP).
  - **Orario Meccanico (`mechanical_minutes`):** posizione fisica reale delle lancette (`0..719`, formato 12h), salvata in memoria Flash (`clock_state.json`) con scrittura atomica.
- **Aggiornamento ogni minuto:** a ogni minuto trascorso l'ESP32 muove lo `StepMotor` (in modo **100% non bloccante**) e salva la nuova posizione meccanica raggiunta in `clock_state.json`.
- **Recovery automatico al boot:** all'avvio legge `mechanical_minutes` dalla Flash, lo confronta con l'orario logico corrente e, se diverso, comanda automaticamente lo `StepMotor` sul percorso più breve (`smart_move_to`, `-360..+360` min) fino al riallineamento completo.
- **Schermata Recovery manuale:** consente di dichiarare l'ora effettivamente mostrata dalle lancette fisiche; aggiorna `mechanical_minutes` su Flash e lascia che il motore riallinei automaticamente all'orario logico.

### 1.5 Decisioni Tecniche Infrastrutturali Confermate
| # | Area | Decisione |
| :-: | :--- | :--- |
| 1 | **Broker MQTT Docker** | **EMQX 5** (`emqx/emqx:5`, porta `1883` + Dashboard web `18083`, volume `./data/emqx`). |
| 2 | **Client MQTT ESP32** | **`umqtt.simple`** incapsulata nel `NetManager` 100% non bloccante. |
| 3 | **Polarità Hall 49E `DO` & IR** | **Verificati su hardware:** Hall `1 = chiuso / 0 = aperto` (`hall_active_low = False`); IR `AND` + `ir_active_low = True` (entrambi comunque invertibili a caldo via `config.json` e Node-RED). |
| 4 | **`night_mode` (GY-2561)** | Solo tema OLED (Giorno bianco/nero vs Notte nero/bianco); soglia default **15 lux** (isteresi **5 lux**), tarabile da Node-RED nel range **10–50 lux**. Buzzer sempre uniforme. |
| 5 | **Node-RED UI & Storage** | **FlowFuse Dashboard 2.0** (`@flowfuse/node-red-dashboard`) con **controlli setup sensori vincolati a range** + **file JSONL mensili** (`./data/stats/stats_YYYY-MM.jsonl`). |
| 6 | **`Potentiometer.py`** | **Eliminato definitivamente**. |

### 1.6 Taratura Hardware Verificata & Parametri Configurabili da Node-RED

#### A. Esito Collaudo Hardware sui 12 Driver (`test/runner.py`)
| # | Driver / Sensore | Stato Collaudo | Taratura & Note Hardware Confermate |
| :-: | :--- | :---: | :--- |
| 1 | `Mpu6050` (`0x68`) | OK | Valori medi a riposo: `Accel(g) = (+0.008, -0.001, -0.940)`. Soglia Anti-Tamper confermata **`0.45 g`**; sensibilità Shake-to-Stop aumentata a **`0.8 g`**. |
| 2 | `Buzzer` (`GPIO 16`) | OK | Tono basso poco udibile; frequenza squillante ottimale confermata a **`880 Hz`** (nuovo default). |
| 3 | `Dht22Sensor` (`GPIO 4`) | OK | Funzionante senza errori. |
| 4 | `RotaryEncoder` (`32/33/19`) | OK | Rotazione e pulsante 100% funzionanti. Invertito il segno nella ISR affinché la rotazione **oraria (CW)** restituisca **`+1` (scorri destra/avanti)** e **antioraria (CCW)** restituisca **`-1` (scorri sinistra/indietro)**. |
| 5 | `Gy2561` (`0x39`) | OK | Soglia Giorno/Notte tarata a **`15 lux`** (isteresi **`5 lux`**, quindi Notte `<= 15 lux` / Giorno `>= 20 lux`). |
| 6 | `HallSensor` (`GPIO 23`) | OK | Polarità fisica confermata: **`1 = chiuso`**, **`0 = aperto`** → default aggiornato a **`active_low = False`**. |
| 7 | `IrDock` (`GPIO 35/36`) | OK | Entrambi IR1 e IR2 riconoscono correttamente lo smartphone (`logic = "AND"`, `active_low = True`). |
| 8 | `Led` (`GPIO 17`) | OK | Funzionante (PWM, fade, blink). |
| 9 | `PirSensor` (`GPIO 39`) | OK (filtro software tarato) | Impulsi da lontano durano `800–900 ms`, movimenti frontali fino a `3700 ms`: impostata **finestra di wake-up `1500 – 3700 ms`** (`min_pulse_ms=1500`, `max_pulse_ms=3700`) che scarta gli impulsi lontani e limita segnali bloccati alti; validato insieme al risveglio/reset tramite Encoder nel **Test 13 (`PirOledTest`)**. |
| 10 | `Servo` / `Sportello` (`GPIO 13`) | OK | Angoli meccanici confermati: **`10° = aperto`**, **`180° = chiuso`**. |
| 11 | `StepMotor` (`25/26/27/14`) | OK | Funzionante. |
| 12 | `Ultrasonic` (`TRIG 18 / ECHO 34`) | OK | Calibrato bene; soglia default riconoscimento mano impostata a **`10.0 cm`**. |

#### B. Setup Dinamico dei Sensori da Dashboard Node-RED (Requisito di Traccia)
La Dashboard Node-RED permette di modificare a runtime (con validazione sia su UI che su ESP32 in `ConfigManager` e persistenza in `config.json`) i seguenti parametri all'interno di **range definiti**:

| Sensore / Attuatore | Chiave `config.json` / MQTT | Controllo Node-RED | Range / Valori Ammessi | Default |
| :--- | :--- | :--- | :--- | :--- |
| **Luminosità (`Gy2561`)** | `lux_night_threshold` | Slider (step `1 lux`) | **`10 – 50 lux`** | **`15 lux`** *(isteresi `5 lux`)* |
| **Ultrasuoni (`Ultrasonic`)** | `hand_distance_cm` | Slider (step `1 cm`) | **`5 – 20 cm`** | **`10 cm`** |
| **Buzzer — Tono (`Buzzer`)** | `buzzer_freq_hz` | Slider (step `20 Hz`) | **`600 – 2400 Hz`** | **`880 Hz`** |
| **Buzzer — Melodia (`Buzzer`)** | `buzzer_melody` | Dropdown / Selettore | **`classic`**, **`chime`**, **`arpeggio`**, **`urgent`**, **`zen`** | **`classic`** |
| **Display OLED — Sleep (`OledMenu`)** | `oled_sleep_sec` | Slider (step `1 min` / `60 s`) | **`1 – 5 min`** (`60 – 300 s`) | **`1 min`** (`60 s`) |

> **Melodie pre-programmate (`Buzzer.MELODIES`):**
> - `classic`: `"A5:180 REST:80 A5:180 REST:80 A5:250"`
> - `chime`: `"E5:160 G5:160 C6:280"`
> - `arpeggio`: `"C5:120 E5:120 G5:120 C6:240"`
> - `urgent`: `"C6:100 REST:60 A5:100 REST:60 C6:100 REST:60 A5:100"`
> - `zen`: `"G5:220 E5:220 C5:320"`

---

## 2. Architettura di Cartelle e Classi Predisposte

```text
ZenDock/
├── main.py                        # Orchestratore principale (19 GPIO, loop 100% non bloccante)
├── docs/
│   └── implementation_plan.md     # Piano architetturale condiviso con il team
├── driver/
│   └── ssd1306.py                 # Driver OLED di terze parti (INVARIATO)
├── tools/                         # Utility trasversali riusabili
│   ├── __init__.py
│   ├── non_blocking_timer.py      # NonBlockingTimer (periodic / one-shot su ticks_ms)
│   ├── debouncer.py               # Debouncer (50-100ms anti-rimbalzo / anti-glitch Wi-Fi)
│   └── hysteresis_switch.py       # HysteresisSwitch (isteresi Lux Day/Night)
├── sensors/                       # Layer Hardware (12 driver PEP 8 joined_lower)
│   ├── __init__.py
│   ├── buzzer.py                  # Buzzer (coda non bloccante, profilo uniforme)
│   ├── dht22.py                   # Dht22Sensor (GPIO 4, cache + gestione OSError)
│   ├── gy2561.py                  # Gy2561 (I2C 0x39, Lux TSL2561 + isteresi)
│   ├── hall_sensor.py             # HallSensor (GPIO 23 DO, polling + Debouncer)
│   ├── ir_dock.py                 # IrDock (GPIO 35/36, polling + Debouncer, AND/OR)
│   ├── led.py                     # Led (GPIO 17 PWM, animazioni non bloccanti)
│   ├── mpu6050.py                 # Mpu6050 (I2C 0x68, Shake-to-Stop + Anti-Tamper)
│   ├── pir_sensor.py              # PirSensor (GPIO 39 VN, polling + Debouncer)
│   ├── rotary_encoder.py          # RotaryEncoder (CLK 32/DT 33 ISR; SW 19 1/2/3 click + hold 7s)
│   ├── servo.py                   # Servo (GPIO 13 PWM 50Hz + auto-release)
│   ├── step_motor.py              # StepMotor (GPIO 25/26/27/14, passi non bloccanti)
│   └── ultrasonic.py              # Ultrasonic (TRIG 18 / ECHO 34, mano pre/post Zen)
├── modules/                       # Layer Applicativo, Infrastruttura & UI
│   ├── __init__.py
│   ├── config_manager.py          # ConfigManager (config.json, wifi.json, clock_state.json atomici)
│   ├── stats_buffer.py            # StatsBuffer (stats_buffer.jsonl FIFO 7gg con ACK)
│   ├── net_manager.py             # NetManager (multi-Wi-Fi + scan conosciute + umqtt.simple)
│   ├── led_manager.py             # LedManager (priorita: Sveglia blink > Avvisi > Telefono IR)
│   ├── sportello.py               # Sportello (Servo + HallSensor feedback fisico)
│   ├── clock.py                   # Clock (28BYJ-48 non bloccante, GEAR_RATIO = 3.75)
│   ├── clock_sync.py              # ClockSync (orario logico vs meccanico, flash/min, recovery boot)
│   ├── zen_controller.py          # ZenController (timer, 1/2 click, Hall/IR, ultrasuoni pre/post)
│   ├── alarm_controller.py        # AlarmController (multi-sveglia sync Node-RED, Shake-to-Stop)
│   ├── sleep_controller.py        # SleepController (Modalita Sonno, blocco, 3 click, Qualita Sonno)
│   └── oled_menu.py               # OledMenu (5 schermate, sleep 60s, Day/Night, blink, reset 7s)
├── docker/                        # Infrastruttura Locale PC Hotspot
│   ├── docker-compose.yml         # EMQX 5 + Node-RED Dashboard 2.0 (Fase 5)
│   ├── nodered/                   # Dockerfile + flows.json (Fase 5)
│   └── data/                      # Volumi persistenti locali (emqx/, nodered/, stats/)
└── _Laboratory/
    └── Lab1.py                    # Esercizio storico isolato
```

### Diagramma Architetturale e Flussi Principali

```mermaid
flowchart TD
    subgraph Tools["tools/"]
        NBT["NonBlockingTimer"]
        DEB["Debouncer"]
        HYS["HysteresisSwitch"]
    end

    subgraph Sensors["sensors/ (12 Driver / 19 GPIO)"]
        GY["Gy2561 (0x39)"]
        MPU["Mpu6050 (0x68)"]
        OLED_DRV["driver/ssd1306.py (0x3C)"]
        HALL["HallSensor (GPIO 23 DO)"]
        IR["IrDock (GPIO 35, 36)"]
        PIR["PirSensor (GPIO 39)"]
        US["Ultrasonic (18, 34)"]
        DHT["Dht22Sensor (GPIO 4)"]
        ENC["RotaryEncoder (32/33 ISR, 19 Multi-Click + 7s)"]
        STEP["StepMotor (25,26,27,14)"]
        SRV["Servo (GPIO 13)"]
        BUZ["Buzzer (GPIO 16)"]
        LED["Led (GPIO 17)"]
    end

    subgraph Modules["modules/"]
        CFG["ConfigManager (config/wifi/clock_state)"]
        BUF["StatsBuffer (FIFO 7gg)"]
        NET["NetManager (Wi-Fi Scan + umqtt.simple)"]
        LM["LedManager (Priorita LED)"]
        SPR["Sportello"]
        CLK["Clock"]
        CSYNC["ClockSync (Logico vs Meccanico + Recovery)"]
        ZEN["ZenController"]
        ALM["AlarmController (Multi-Sveglia)"]
        SLP["SleepController (Modalita Sonno)"]
        UI["OledMenu (5 Schermate + 60s Sleep)"]
    end

    subgraph Docker["Docker PC Hotspot"]
        EMQX["EMQX 5 (1883 / 18083)"]
        NR["Node-RED Dashboard 2.0 (1880)"]
        JSONL["./data/stats/stats_YYYY-MM.jsonl"]
    end

    MAIN["main.py (Loop Non Bloccante + Soft Reset 7s)"]

    Tools --> Sensors
    Tools --> Modules
    MAIN --> CFG
    MAIN --> BUF
    MAIN --> NET
    MAIN --> LM
    MAIN --> CSYNC
    MAIN --> ZEN
    MAIN --> ALM
    MAIN --> SLP
    MAIN --> UI

    LM --> LED
    SPR --> SRV
    SPR --> HALL
    CLK --> STEP
    CSYNC --> CLK
    CSYNC --> CFG

    ZEN --> IR
    ZEN --> SPR
    ZEN --> HALL
    ZEN --> US
    ZEN --> BUZ
    ZEN --> LM
    ZEN --> BUF

    ALM --> MPU
    ALM --> BUZ
    ALM --> LM
    ALM --> BUF
    ALM --> CFG

    SLP --> ALM
    SLP --> BUF

    UI --> OLED_DRV
    UI --> ENC
    UI --> PIR
    UI --> GY
    UI --> DHT
    UI --> ZEN
    UI --> ALM
    UI --> SLP
    UI --> CSYNC
    UI --> NET

    NET <--> EMQX
    EMQX <--> NR
    NR <--> JSONL
```

---

## 3. Contratti MQTT & Schema Record Statistici Unificati

### 3.1 Topic MQTT (EMQX ↔ ESP32 ↔ Node-RED)

| Topic | Direzione | QoS / Retain | Contenuto Principale |
| :--- | :--- | :--- | :--- |
| `zendock/status/lwt` | ESP32 → EMQX | QoS 1 / Retain | `"online"` / LWT `"offline"` |
| `zendock/telemetry` | ESP32 → EMQX | QoS 0 / No Retain | `ts`, `temp`, `hum`, `lux`, `night_mode`, `zen_state`, `zen_rem_s`, `door_cmd`, `door_phys_closed`, `ir_phone`, `alarm_active_count`, `alarm_ringing`, `sleep_locked`, `clock_logical`, `clock_mech`, `buf_count`, `ssid`, `rssi` |
| `zendock/cmd` | Node-RED → ESP32 | QoS 1 / No Retain | Comandi remoti (`zen_start`, `zen_stop`, `door_open`, `door_close`, `alarm_stop`, `clock_set_logical`, `clock_set_mechanical`, `sync_now`, `soft_reset`) |
| `zendock/time/sync` | Node-RED → ESP32 | QoS 1 / Retain | `{"epoch": ..., "tz_offset_s": 3600, "iso": "..."}` (aggiorna orario logico e attiva riallineamento lancette se necessario) |
| `zendock/alarms/set` | Node-RED → ESP32 | QoS 1 / No Retain | Lista/modifica/toggle/eliminazione multi-sveglia sincronizzata con ESP32 |
| `zendock/alarms/state` | ESP32 → EMQX | QoS 1 / Retain | Stato completo delle sveglie locali + flag ON/OFF globale |
| `zendock/config/set` | Node-RED → ESP32 | QoS 1 / No Retain | Aggiornamento parametri validati nei range: `lux_night_threshold` (`10–50`), `hand_distance_cm` (`5–20`), `buzzer_freq_hz` (`600–2400`), `buzzer_melody` (`classic`/`chime`/`arpeggio`/`urgent`/`zen`), `oled_sleep_sec` (`60–300`, ossia `1–5 min`), più `ir_logic`, `ir_active_low`, `hall_active_low`, `lux_hysteresis`, `shake_threshold_g`, ecc. |
| `zendock/config/state` | ESP32 → EMQX | QoS 1 / Retain | Configurazione attiva su `config.json` |
| `zendock/wifi/set` | Node-RED → ESP32 | QoS 1 / No Retain | Aggiunta/rimozione/aggiornamento SSID + password e IP broker in `wifi.json` |
| `zendock/wifi/list` | ESP32 → EMQX | QoS 1 / Retain | Rete attiva + elenco SSID salvati (senza password) + reti note rilevate |
| `zendock/stats/sync` | ESP32 → EMQX | QoS 1 / No Retain | Batch record da `stats_buffer.jsonl`: `{"batch_id": N, "records": [...]}` |
| `zendock/stats/ack` | Node-RED → ESP32 | QoS 1 / No Retain | Conferma salvataggio su `./data/stats/stats_YYYY-MM.jsonl`: `{"batch_id": N, "acked_ids": [...]}` |

### 3.2 Schema dei 4 Tipi di Record Statistici (`stats_buffer.jsonl` → `stats_YYYY-MM.jsonl`)

1. **`zen_session`:**
   ```json
   {"id": 101, "type": "zen_session", "ts": 1797516500, "start_ts": 1797512900, "target_min": 60, "actual_min": 60, "extra_closed_s": 420, "early_open_attempts": 1, "outcome": "completed", "door_faults": 0, "ir_mode": "AND"}
   ```
   *(Campi chiave richiesti: `extra_closed_s` per il tempo in più a vano chiuso dopo fine timer, `outcome`: `"completed"` / `"early_opened"` / `"no_phone"` / `"door_fault"`).*
2. **`alarm_event`:**
   ```json
   {"id": 102, "type": "alarm_event", "ts": 1797577200, "alarm_id": 1, "scheduled_ts": 1797577140, "stopped_ts": 1797577200, "ring_duration_s": 60, "stop_method": "shake"}
   ```
3. **`sleep_session` (per Widget "Qualità del Sonno"):**
   ```json
   {"id": 103, "type": "sleep_session", "ts": 1797577200, "start_ts": 1797548400, "target_end_ts": 1797577200, "actual_end_ts": 1797575400, "target_min": 480, "actual_min": 450, "interrupted_early": true}
   ```
4. **`env_sample` (DHT22 + GY-2561):**
   ```json
   {"id": 104, "type": "env_sample", "ts": 1797578100, "temp_c": 21.4, "hum_pct": 48.5, "lux": 12.3, "night_mode": true}
   ```

---

## 4. Roadmap Gerarchica di Implementazione (Macro-Fasi e Sotto-Fasi)

### Macro-Fase 1 — Foundation (`tools/`) & Refactoring Attuatori/Meccanica — COMPLETATA
- **1.1 — Utility `tools/` (COMPLETATA):** implementati `NonBlockingTimer`, `Debouncer`, `HysteresisSwitch` + test unitari (rimosso `tools/timer.py` legacy).
- **1.2 — Attuatori Non Bloccanti (`servo.py`, `led.py`, `buzzer.py`) (COMPLETATA):** auto-release PWM servo, migrazione `Led` a `NonBlockingTimer`, `Buzzer` con coda melodie non bloccante (tono configurabile `600–2400 Hz`, default `880 Hz` + set `MELODIES` a note fisse), implementazione `LedManager` (priorità Sveglia > Avvisi > Telefono IR).
- **1.3 — Stepper, Orologio & Sportello (`step_motor.py`, `clock.py`, `sportello.py`) (COMPLETATA):** rimozione di ogni `utime.sleep()` da `StepMotor`/`Clock` tramite `NonBlockingTimer`; integrazione verifica fisica `HallSensor` (`1 = chiuso`, `0 = aperto`) in `Sportello` con angoli `10°` aperto / `180°` chiuso.

### Macro-Fase 2 — Driver Sensori Hardware (`sensors/`) — COMPLETATA & COLLAUDATA
- **2.1 — Bus I2C (`gy2561.py`, `mpu6050.py`):** driver TSL2561 (`0x39`, default `15 lux` / isteresi `5 lux`, range `10–50 lux`) + `HysteresisSwitch`; driver MPU-6050 (`0x68`, Shake `0.8 g`, Tamper `0.45 g`).
- **2.2 — Ingressi Digitali Polling/Debounce (`hall_sensor.py`, `ir_dock.py`, `pir_sensor.py`):** polling + `Debouncer` (`HallSensor` con `active_low=False`, `IrDock` con `AND`/`active_low=True`, `PirSensor` su `GPIO 39` con finestra di wake-up `1500–3700 ms` anti-falsi trigger lontani).
- **2.3 — Temporizzati & Protocollo (`dht22.py`, `ultrasonic.py`):** wrapper robusto `dht.DHT22` su `GPIO 4` con cache; driver `HC-SR04` (`GPIO 18`/`34`, timeout 12 ms + mediana, mano default `10 cm`, range `5–20 cm`).
- **2.4 — Encoder Multi-Click & Soft Reset 7s (`rotary_encoder.py`):** ISR minimale solo interi su `CLK`/`DT` (`32`/`33`, polarità allineata `+1 CW / -1 CCW`); polling su `SW` (`19`) per **1/2/3 click** e **hold > 7s**.

### Macro-Fase 3 — Persistenza Flash, Orologio Sincronizzato & Rete (`modules/`) — COMPLETATA
- **3.1 — Persistenza Atomica (`config_manager.py`) (COMPLETATA):** gestione `config.json`, `wifi.json`, `clock_state.json` con scrittura atomica `.tmp` + `os.rename()`/`os.replace()`, validazione range Node-RED e mascheramento password Wi-Fi.
- **3.2 — Buffer Statistico 7gg (`stats_buffer.py`) (COMPLETATA):** `stats_buffer.jsonl` FIFO in streaming per `zen_session`, `alarm_event`, `sleep_session`, `env_sample` con `peek_batch()` e cancellazione atomica solo su `acknowledge()`.
- **3.3 — Orologio Logico vs Meccanico (`clock_sync.py`) (COMPLETATA):** avanzamento 1/minuto non bloccante con salvataggio Flash `clock_state.json`, riallineamento automatico al boot, supporto `zendock/time/sync` (epoch + tz), impostazione separata orario logico e recovery manuale meccanico.
- **3.4 — Rete Multi-Wi-Fi & EMQX (`net_manager.py`) (COMPLETATA):** scan non bloccante reti conosciute disponibili per pagina UI Wi-Fi, riconnessione multi-rete con backoff esponenziale + **`umqtt.simple`** non bloccante, LWT, sync bidirezionale sveglie/config/Wi-Fi/orario e batch/ACK statistiche — zero reboot.

### Macro-Fase 4 — Controller Applicativi, UI OLED 5 Schermate & `main.py` — COMPLETATA
- **4.1 — `zen_controller.py` (COMPLETATA):** macchina a stati completa (`IDLE` → `SET_TIMER` → `WAIT_INSERT` [1 click chiudi+avvia / 2 click chiudi+esci] → `CLOSING_CHECK` [Hall fault = riapertura forzata + uscita; IR assente = avviso + suono + uscita] → `ACTIVE` [countdown + mano su ultrasuoni → conferma encoder apertura anticipata] → `OVERTIME_WAIT` [mano su ultrasuoni apre vano + log `extra_closed_s`]).
- **4.2 — `alarm_controller.py` & `sleep_controller.py` (COMPLETATA):** gestione multi-sveglia sincronizzata con Node-RED (coesistente con ZenDock), Shake-to-Stop via MPU-6050, coordinamento LED blink (priorità massima) + Buzzer + blink OLED; Modalità Sonno con sveglia automatica, blocco totale, sblocco anticipato a **3 click encoder** e registrazione `sleep_session`.
- **4.3 — `oled_menu.py` (COMPLETATA):** 5 schermate (`HOME`, `ZENDOCK`, `SVEGLIA` + sub-menu `MODALITÀ SONNO`, `WI-FI` con reti conosciute disponibili, `OROLOGIO/RECOVERY`), sleep display configurabile `60–300 s` (default `60 s`), risveglio PIR + Encoder, tema Day/Night da GY-2561, blink orario sveglia e overlay Soft Reset > 7s in qualsiasi modalità.
- **4.4 — `main.py` (COMPLETATA):** orchestratore finale non bloccante `ZenDockApp` sui 19 GPIO, hot-apply configurazioni da Node-RED, comandi MQTT remoti, telemetria, campionamento ambientale, `gc.collect()` cadenzato e sequenza sicura di Soft Reset.

### Macro-Fase 5 — Infrastruttura Docker (EMQX + Node-RED Dashboard 2.0) & Test E2E — INFRASTRUTTURA COMPLETATA
- **5.1 — Stack Docker (COMPLETATA):** `docker/docker-compose.yml` (**EMQX 5** + **Node-RED** con `@flowfuse/node-red-dashboard`), `docker/nodered/Dockerfile`, `docker/nodered/settings.js` e volumi `./data/{emqx,nodered,stats}`.
- **5.2 — Flussi Node-RED (COMPLETATA):** `docker/nodered/flows.json` con persistenza JSONL mensile `./data/stats/stats_YYYY-MM.jsonl` + deduplica + `zendock/stats/ack`, sync bidirezionale multi-sveglia, invio credenziali Wi-Fi e `zendock/time/sync`.
- **5.3 — Dashboard 2.0 (4 Schede) (COMPLETATA):**
  1. *Live & Controllo* (Home remota, sportello Hall, IR, DHT22, Lux, stato orologio logico/meccanico)
  2. *ZenDock & Ambiente* (statistiche ZenMode inclusi **tempo extra vano chiuso post-timer** e **aperture anticipate**, storico Temperatura/Umidità/Lux)
  3. *Sveglia & Qualità del Sonno* (gestione multi-sveglia sincronizzata + **Widget dedicato "Qualità del Sonno"** su `sleep_session` settimanale/mensile)
  4. *Sistema, Rete & Taratura* (**slider setup sensori in range**: luminosità `10–50 lux`, ultrasuoni `5–20 cm`, tono buzzer `600–2400 Hz` + selettore melodie `classic`/`chime`/`arpeggio`/`urgent`/`zen`, tempo spegnimento OLED `1–5 min`; gestione reti Wi-Fi `wifi/set`, polarità IR a caldo, sync orario, Soft Reset)
- **5.4 — Collaudo E2E:** verifica hardware completa di tutti i flussi (1/2/3 click, Hall riapertura forzata, ultrasuoni pre/post timer, blackout + auto-riallineamento lancette, Modalità Sonno, offline/ACK su EMQX).
