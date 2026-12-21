# Guida Installazione Docker — ZenDock (EMQX 5.8 + Node-RED Dashboard 2.0)

Questa guida spiega passo passo come avviare su **Windows**, **macOS** o **Linux** l'infrastruttura locale di **ZenDock**:
- **EMQX 5.8** — Broker MQTT (porte `1883` MQTT, `8083` WebSocket, `18083` Console Web)
- **Node-RED + FlowFuse Dashboard 2.0** — Flussi, persistenza JSONL e Dashboard web (porta `1880`)

> **Nota importante:** **NON** devi installare EMQX né Node-RED manualmente sul tuo computer. Docker scarica, configura e avvia tutto in automatico leggendo `docker/docker-compose.yml` e `docker/nodered/Dockerfile`.

---

## 1. Installare Docker sul tuo sistema operativo

Scegli la sezione corrispondente al tuo PC.

### A. Windows 10 / 11

1. **Installa WSL 2 (prerequisito di Docker Desktop):**
   Apri **PowerShell come Amministratore** (tasto destro su Start → *Terminale (Amministratore)*) ed esegui:
   ```powershell
   wsl --install
   ```
   **Riavvia il PC** al termine. *(Se al riavvio si apre una finestra di Ubuntu che chiede username e password, impostali e poi chiudi la finestra).*

2. **Installa Docker Desktop:**
   Da PowerShell esegui:
   ```powershell
   winget install -e --id Docker.DockerDesktop
   ```
   *(In alternativa scarica l'installer dal sito ufficiale: https://www.docker.com/products/docker-desktop/)*.

3. **Avvia Docker Desktop:**
   - Apri **Docker Desktop** dal menu Start.
   - Accetta i termini di servizio *(puoi saltare il login cliccando **Skip** / **Continue without signing in**)*.
   - Attendi che in basso a sinistra compaia **`Engine running`** in verde.

4. **Apri le porte nel Firewall di Windows** *(necessario per far collegare l'ESP32 al PC)*:
   Da **PowerShell come Amministratore**:
   ```powershell
   New-NetFirewallRule -DisplayName "ZenDock MQTT 1883" -Direction Inbound -LocalPort 1883 -Protocol TCP -Action Allow
   New-NetFirewallRule -DisplayName "ZenDock Node-RED 1880" -Direction Inbound -LocalPort 1880 -Protocol TCP -Action Allow
   ```

5. **Verifica installazione:**
   ```powershell
   docker --version
   docker compose version
   ```

---

### B. macOS (Apple Silicon M1/M2/M3/M4 e Intel)

1. **Installa Docker Desktop for Mac:**
   - Con Homebrew:
     ```bash
     brew install --cask docker
     ```
   - Oppure scarica l'installer (.dmg per *Apple Silicon* o *Intel*) da https://www.docker.com/products/docker-desktop/.
2. Apri l'app **Docker** da *Applicazioni*, accetta i termini *(puoi saltare il login)* e attendi che l'icona nella barra in alto indichi **`Docker Desktop is running`**.
3. *(Se hai il Firewall di macOS attivo in Impostazioni di Sistema → Rete → Firewall, consenti le connessioni in ingresso a Docker quando richiesto).*
4. **Verifica installazione:**
   ```bash
   docker --version
   docker compose version
   ```
   *(Entrambe le immagini `emqx/emqx:5.8` e `nodered/node-red:latest` supportano nativamente sia `arm64`/Apple Silicon che `amd64`/Intel).*

---

### C. Linux (Ubuntu / Debian / Fedora / Arch)

1. **Installa Docker Engine e il plugin Docker Compose:**
   - **Ubuntu / Debian** (script ufficiale Docker):
     ```bash
     curl -fsSL https://get.docker.com | sh
     ```
   - **Fedora:**
     ```bash
     sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
     sudo systemctl enable --now docker
     ```
   - **Arch Linux:**
     ```bash
     sudo pacman -S --needed docker docker-compose
     sudo systemctl enable --now docker
     ```

2. **Abilita il tuo utente a usare Docker senza `sudo`:**
   ```bash
   sudo usermod -aG docker $USER
   newgrp docker
   ```
   *(Se necessario, effettua logout e login dal sistema).*

3. **Apri le porte nel firewall (se attivo):**
   - Con `ufw` (Ubuntu/Debian):
     ```bash
     sudo ufw allow 1883/tcp
     sudo ufw allow 1880/tcp
     ```
   - Con `firewalld` (Fedora):
     ```bash
     sudo firewall-cmd --permanent --add-port=1883/tcp
     sudo firewall-cmd --permanent --add-port=1880/tcp
     sudo firewall-cmd --reload
     ```

4. **Verifica installazione:**
   ```bash
   docker --version
   docker compose version
   ```

---

## 2. Avviare lo Stack ZenDock (tutti i sistemi operativi)

1. Clona o aggiorna il repository:
   ```bash
   git clone <URL_DEL_REPO> ZenDock
   cd ZenDock/docker
   ```
   *(Se hai già il repo, fai prima `git pull` e poi entra nella cartella `docker`).*

2. Avvia **EMQX 5.8** e **Node-RED Dashboard 2.0**:
   ```bash
   docker compose up -d --build
   ```
   Al primo avvio impiegherà circa **1–3 minuti** per scaricare le immagini e installare `@flowfuse/node-red-dashboard` dentro il container.

3. Controlla che entrambi i container siano attivi:
   ```bash
   docker ps
   ```
   Devi vedere:
   - `zendock-emqx` → stato `Up ... (healthy)`
   - `zendock-nodered` → stato `Up ...`

---

## 3. Indirizzi Web e Porte

Una volta avviato lo stack, apri nel browser:

| Servizio | Indirizzo | Note / Credenziali |
| :--- | :--- | :--- |
| **Dashboard ZenDock 2.0** | `http://localhost:1880/dashboard` | 4 schede: *Live & Controllo*, *ZenDock & Ambiente*, *Sveglia & Qualità Sonno*, *Sistema, Rete & Taratura* |
| **Editor Node-RED** | `http://localhost:1880` | Modifica e debug dei flussi (`docker/nodered/flows.json`) |
| **Console Broker EMQX 5.8** | `http://localhost:18083` | Login di default: utente **`admin`**, password **`public`** |
| **Broker MQTT (per ESP32)** | `<IP_DEL_TUO_PC>:1883` | Porta TCP standard MQTT (WebSocket su `8083`) |

---

## 4. Test rapido senza ESP32 (Simulatore MQTT incluso)

Nel repository è incluso un simulatore ESP32 in Python puro (`docker/simulate_esp32.py`, **zero dipendenze esterne**).

Dalla cartella principale `ZenDock`:

- **Test automatico E2E + popolamento dati demo** *(verifica `time/sync`, `stats/sync` ↔ `stats/ack` e deduplica JSONL)*:
  ```bash
  # Windows
  python docker/simulate_esp32.py --once

  # macOS / Linux
  python3 docker/simulate_esp32.py --once
  ```
  Output atteso: tutti e 3 i controlli in **`PASS`**.

- **Modalità interattiva LIVE** *(simula un ESP32 connesso che invia telemetria ogni 3s e reagisce in tempo reale a tutti i bottoni, slider, sveglie, Wi-Fi e comandi della Dashboard)*:
  ```bash
  # Windows
  python docker/simulate_esp32.py --live

  # macOS / Linux
  python3 docker/simulate_esp32.py --live
  ```
  Premi **`Ctrl+C`** per fermare il simulatore (invierà automaticamente `offline` prima di chiudersi).

---

## 5. Collegare l'ESP32 fisico al tuo PC

1. **Trova l'IP locale del tuo PC** sulla rete/hotspot a cui si collega l'ESP32:
   - **Windows:** `ipconfig` *(con Hotspot Mobile di Windows l'IP è quasi sempre `192.168.137.1`)*
   - **macOS:** `ipconfig getifaddr en0`
   - **Linux:** `hostname -I`

2. Crea il tuo file locale `wifi.json` nella root del progetto (partendo da `wifi.json.example`):
   ```json
   {
     "networks": [
       {
         "ssid": "NOME_HOTSPOT_PC",
         "password": "TUA_PASSWORD_HOTSPOT",
         "mqtt_broker": "192.168.137.1",
         "mqtt_port": 1883
       },
       {
         "ssid": "NOME_WIFI_CASA",
         "password": "TUA_PASSWORD_CASA",
         "mqtt_broker": "192.168.1.7"
       }
     ],
     "mqtt_broker": "192.168.137.1",
     "mqtt_port": 1883,
     "mqtt_user": "",
     "mqtt_pass": "",
     "client_id": "zendock-esp32"
   }
   ```
   *(I campi `mqtt_broker` e `mqtt_port` dentro ciascuna rete sono opzionali: se omessi, ZenDock usa quelli globali di fallback in fondo al file. Il file `wifi.json` è in `.gitignore` per non pubblicare le tue password su GitHub).*

3. Carica `wifi.json` sull'ESP32 insieme al firmware: non appena l'ESP32 si connette al Wi-Fi, comparirà **`ESP32 ONLINE`** nella scheda *Live & Controllo*.

---

## 6. Comandi Docker utili di tutti i giorni

Tutti i comandi vanno eseguiti dentro la cartella `ZenDock/docker`:

| Azione | Comando |
| :--- | :--- |
| Avviare lo stack | `docker compose up -d` |
| Ricostruire dopo modifiche a `Dockerfile` | `docker compose up -d --build` |
| Ricaricare modifiche a `flows.json` dopo `git pull` | `docker compose restart nodered` |
| Vedere i log in tempo reale | `docker compose logs -f` |
| Vedere solo i log di Node-RED | `docker compose logs -f nodered` |
| Fermare lo stack (mantiene i dati) | `docker compose down` |
| Verificare i client MQTT connessi a EMQX | `docker exec zendock-emqx emqx ctl clients list` |

I dati locali persistenti (non tracciati da Git) vengono salvati in:
- `docker/data/emqx/` — stato broker EMQX
- `docker/data/nodered/` — stato runtime Node-RED
- `docker/data/stats/stats_YYYY-MM.jsonl` — storico mensile delle statistiche ricevute dall'ESP32

*(Per azzerare i dati di test demo prima di usare l'ESP32 reale, elimina i file `stats_*.jsonl` in `docker/data/stats/` e fai `docker compose restart nodered`).*

---

## 7. Risoluzione problemi comuni

- **`port is already allocated` su `1883` o `1880`:**
  Hai già un altro broker MQTT (es. Mosquitto) o un'istanza locale di Node-RED in esecuzione sul PC. Fermali prima di lanciare `docker compose up -d`.
- **Windows — Docker Desktop non parte o errore WSL 2:**
  Verifica che la virtualizzazione hardware (**Intel VT-x** / **AMD-V**) sia abilitata nel BIOS e che `wsl --status` risponda senza errori. Esegui `wsl --update` da PowerShell come Amministratore se richiesto.
- **L'ESP32 non riesce a connettersi al broker MQTT (`1883`):**
  1. Controlla che il Firewall del PC consenta il traffico TCP in ingresso sulla porta `1883` (vedi Sezione 1).
  2. Verifica che `mqtt_broker` in `wifi.json` corrisponda esattamente all'IP attuale del PC.
  3. Evita reti universitarie/pubbliche con *Client Isolation* (impediscono ai dispositivi sulla stessa rete di parlarsi): usa l'**Hotspot del PC** o un router personale.
- **Linux — errori di permessi sulle cartelle `docker/data/*`:**
  Assicurati che le cartelle esistano e siano scrivibili dal container (`emqx` e `node-red` usano UID `1000`):
  ```bash
  sudo chown -R 1000:1000 docker/data/emqx docker/data/nodered docker/data/stats
  ```
