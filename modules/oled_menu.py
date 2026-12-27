from tools.non_blocking_timer import NonBlockingTimer


class OledMenu:

    SCREEN_HOME = 0
    SCREEN_ZEN = 1
    SCREEN_ALARM = 2
    SCREEN_WIFI = 3
    SCREEN_CLOCK = 4
    SCREEN_COUNT = 5

    DEFAULT_SLEEP_MS = 60000
    DEFAULT_REFRESH_MS = 500
    SLEEP_EXIT_FEEDBACK_MS = 2500
    RESET_OVERLAY_START_MS = 1500
    SOFT_RESET_MS = 7000

    # Inizializza la UI OLED 128x64 (5 schermate, sleep configurabile, PIR/Encoder wake, Day/Night, Soft Reset 7s)
    def __init__(
        self, oled, encoder, pir_sensor, gy2561, dht22,
        zen_controller, alarm_controller, sleep_controller,
        clock_sync, net_manager, config_manager,
    ):
        self._oled = oled
        self._encoder = encoder
        self._pir = pir_sensor
        self._gy2561 = gy2561
        self._dht22 = dht22
        self._zen = zen_controller
        self._alarm = alarm_controller
        self._sleep = sleep_controller
        self._clock_sync = clock_sync
        self._net = net_manager
        self._config = config_manager

        self._screen = 0
        self._sub_state = None
        self._cursor = 0
        self._edit_hour = 7
        self._edit_min = 30
        self._edit_field = 0
        self._display_on = True
        self._night_mode = False
        self._dirty = True
        self._last_zen_state = None
        self._last_blink = False
        self._sleep_exit_min = 0

        sleep_ms = int(self._config.get("oled_sleep_sec", 60)) * 1000
        self._sleep_timer = NonBlockingTimer(sleep_ms, periodic=False, auto_start=True)
        self._refresh_timer = NonBlockingTimer(self.DEFAULT_REFRESH_MS, periodic=True, auto_start=True)
        self._feedback_timer = NonBlockingTimer(self.SLEEP_EXIT_FEEDBACK_MS, periodic=False)
        self.set_night_mode(self._gy2561.is_night_mode() if self._gy2561 else False)

    # Aggiorna il timeout di spegnimento automatico OLED (60-300 s)
    def set_sleep_timeout_sec(self, seconds):
        self._sleep_timer.set_interval(max(60, min(300, int(seconds))) * 1000)
        if self._display_on:
            self._sleep_timer.start()

    # Attiva/disattiva la modalita notte invertendo i colori del display
    def set_night_mode(self, enabled):
        self._night_mode = bool(enabled)
        if self._oled:
            try:
                self._oled.invert(not self._night_mode)
            except Exception:
                pass
        self._dirty = True

    def is_display_on(self):
        return self._display_on

    def get_current_screen(self):
        return self._screen

    def get_sub_state(self):
        return self._sub_state

    def get_edit_field(self):
        return self._edit_field

    # Helper per la modifica a due passi (prima ore, poi minuti) con ritorno al chiamante
    def _start_time_edit(self, sub_state, hour, minute, hour_mod=24):
        self._edit_hour = int(hour) % hour_mod
        self._edit_min = int(minute) % 60
        self._edit_field = 0
        self._sub_state = sub_state

    def _step_time_edit(self, delta, clicks, hour_mod=24):
        if delta:
            if self._edit_field == 0:
                self._edit_hour = (self._edit_hour + delta) % hour_mod
            else:
                self._edit_min = (self._edit_min + delta) % 60
        if clicks == 1:
            if self._edit_field == 0:
                self._edit_field = 1
                return 0
            return 1
        if clicks >= 2:
            if self._edit_field == 1:
                self._edit_field = 0
                return 0
            return -1
        return 0

    # Riaccende il display da standby hardware e riavvia il timer di sleep
    def wake_display(self):
        if not self._display_on:
            self._display_on = True
            if self._oled:
                try:
                    self._oled.poweron()
                    self._oled.invert(not self._night_mode)
                except Exception:
                    pass
            self._dirty = True
        self._sleep_timer.start()

    def sleep_display(self):
        if self._display_on:
            self._display_on = False
            self._sleep_timer.stop()
            if self._oled:
                try:
                    self._oled.poweroff()
                except Exception:
                    pass

    def _alarm_items(self):
        items = [
            ("g", "Globale:" + ("ON" if self._alarm.is_global_enabled() else "OFF")),
            ("s", "Modalita Sonno"),
            ("a", "+ Nuova Sveglia"),
        ]
        for alarm in self._alarm.get_alarms():
            items.append(("i", "%02d:%02d [%s]" % (alarm["hour"], alarm["minute"], "ON" if alarm["enabled"] else "OFF"), alarm["id"]))
        items.append(("b", "< Indietro"))
        return items

    # Gestisce l'input encoder quando la Modalita Zen richiede interazione utente
    def _in_zen(self, delta, clicks):
        zen = self._zen
        if not zen:
            return False
        state = zen.get_state()
        if state == zen.STATE_CONFIRM_EARLY_OPEN:
            self._screen = 1
            if delta:
                zen.toggle_early_open_selection(delta)
            if clicks:
                zen.handle_early_open_decision(zen.get_early_open_selection())
            self._dirty = True
            return True
        if state == zen.STATE_ALERT:
            self._screen = 1
            if clicks:
                zen.dismiss_alert()
                self._dirty = True
            return True
        if self._screen != 1:
            return False
        if state == zen.STATE_SET_TIMER:
            if delta:
                zen.adjust_timer(delta)
            if clicks == 1:
                zen.confirm_timer_and_open()
            elif clicks >= 2:
                zen.cancel_setup()
            self._dirty = True
            return True
        if state == zen.STATE_WAIT_INSERT:
            if clicks:
                zen.handle_insert_clicks(clicks)
                self._dirty = True
            return True
        return False

    # Gestisce navigazione e conferma nei sottomenu (sveglie, sonno, Wi-Fi, orologio)
    def _in_sub(self, delta, clicks):
        sub = self._sub_state
        if sub == "alarm_menu":
            items = self._alarm_items()
            if delta:
                self._cursor = (self._cursor + delta) % len(items)
            if clicks:
                selected = items[self._cursor % len(items)]
                kind = selected[0]
                if kind == "g":
                    self._alarm.set_global_enabled(not self._alarm.is_global_enabled())
                elif kind == "s":
                    self._sleep.start_setup()
                    wake_h, wake_m = self._sleep.get_wake_time()
                    self._start_time_edit("sleep_setup", wake_h, wake_m, 24)
                elif kind == "a":
                    hour, minute = self._clock_sync.get_logical_time() if self._clock_sync else (7, 0)
                    total_min = ((hour * 60 + minute + 5) // 5 * 5) % 1440
                    self._start_time_edit("alarm_add", total_min // 60, total_min % 60, 24)
                elif kind == "i":
                    if clicks >= 2:
                        self._alarm.remove_alarm(selected[2])
                        self._cursor = min(self._cursor, max(0, len(self._alarm_items()) - 1))
                    else:
                        self._alarm.toggle_alarm(selected[2])
                else:
                    self._sub_state = None
                    self._cursor = 0
            self._dirty = True
            return

        if sub == "alarm_add":
            res = self._step_time_edit(delta, clicks, 24)
            if res == 1:
                self._alarm.upsert_alarm(self._edit_hour, self._edit_min, enabled=True)
                self._sub_state = "alarm_menu"
            elif res == -1:
                self._sub_state = "alarm_menu"
            self._dirty = True
            return

        if sub == "sleep_setup":
            res = self._step_time_edit(delta, clicks, 24)
            self._sleep.set_wake_time(self._edit_hour, self._edit_min)
            if res == 1:
                self._sleep.confirm_and_lock()
                self._sub_state = None
            elif res == -1:
                self._sleep.cancel_setup()
                self._sub_state = "alarm_menu"
            self._dirty = True
            return

        if sub == "wifi_select":
            nets = self._net.get_available_known_networks() if self._net else []
            if delta:
                self._cursor = (self._cursor + delta) % (len(nets) + 1)
            if clicks == 1 and self._cursor < len(nets):
                self._net.connect_to_ssid(nets[self._cursor]["ssid"])
            if clicks:
                self._sub_state = None
                self._cursor = 0
            self._dirty = True
            return

        if sub == "clock_menu":
            if delta:
                self._cursor = (self._cursor + delta) % 3
            if clicks == 1:
                if self._cursor == 0:
                    hour, minute = self._clock_sync.get_logical_time()
                    self._start_time_edit("clock_set_logical", hour, minute, 24)
                elif self._cursor == 1:
                    hour, minute = self._clock_sync.get_mechanical_time()
                    self._start_time_edit("clock_set_mechanical", hour % 12, minute, 12)
                else:
                    self._sub_state = None
                    self._cursor = 0
            elif clicks >= 2:
                self._sub_state = None
                self._cursor = 0
            self._dirty = True
            return

        if sub in ("clock_set_logical", "clock_set_mechanical"):
            is_logical = sub == "clock_set_logical"
            res = self._step_time_edit(delta, clicks, 24 if is_logical else 12)
            if res == 1:
                if is_logical:
                    self._clock_sync.set_logical_time(self._edit_hour, self._edit_min, 0)
                else:
                    self._clock_sync.set_mechanical_time(self._edit_hour, self._edit_min)
                self._sub_state = None
            elif res == -1:
                self._sub_state = "clock_menu"
            self._dirty = True

    # Smista rotazione e click dell'encoder tra sblocco sonno, Zen, sottomenu e 5 schermate principali
    def _handle_input(self, delta, clicks):
        if not delta and not clicks:
            return
        if self._feedback_timer.is_running():
            self._feedback_timer.stop()
            self._dirty = True
        if self._sleep and self._sleep.is_locked():
            if clicks:
                elapsed_min = self._sleep.get_elapsed_minutes()
                if self._sleep.handle_locked_clicks(clicks):
                    self._sub_state = None
                    self._sleep_exit_min = elapsed_min
                    self._feedback_timer.start()
                    self._dirty = True
            return
        if self._alarm and self._alarm.is_ringing():
            return
        if self._in_zen(delta, clicks):
            return
        if self._sub_state is not None:
            self._in_sub(delta, clicks)
            return

        if delta:
            self._screen = (self._screen + delta) % self.SCREEN_COUNT
            self._dirty = True
        if clicks == 1:
            if self._screen == 1 and self._zen and self._zen.get_state() == self._zen.STATE_IDLE:
                self._zen.start_setup()
            elif self._screen == 2 and self._alarm:
                self._sub_state = "alarm_menu"
                self._cursor = 0
            elif self._screen == 3 and self._net and not self._net.is_wifi_connected():
                self._net.scan_known_networks()
                self._sub_state = "wifi_select"
                self._cursor = 0
            elif self._screen == 4 and self._clock_sync:
                self._sub_state = "clock_menu"
                self._cursor = 0
            self._dirty = True

    # Ciclo principale UI: tema notte, sveglia/PIR wake, input encoder, timeout sleep e rendering OLED
    def update(self):
        if self._gy2561:
            night = self._gy2561.is_night_mode()
            if night != self._night_mode:
                self.set_night_mode(night)

        ringing = bool(self._alarm and self._alarm.is_ringing())
        zen = self._zen
        zen_state = zen.get_state() if zen else None
        if zen_state != self._last_zen_state:
            self._last_zen_state = zen_state
            self._dirty = True
            if zen and zen_state in (zen.STATE_CONFIRM_EARLY_OPEN, zen.STATE_ALERT, zen.STATE_OVERTIME_WAIT):
                self._screen = 1
                self.wake_display()

        if ringing:
            self.wake_display()
            phase = self._alarm.get_oled_blink_phase()
            if phase != self._last_blink:
                self._last_blink = phase
                self._dirty = True

        if self._pir and self._pir.motion_triggered():
            self.wake_display()

        if self._feedback_timer.is_running() and self._feedback_timer.is_expired():
            self._dirty = True

        delta = self._encoder.consume_delta() if self._encoder else 0
        clicks = self._encoder.consume_clicks() if self._encoder else 0
        hold_ms = self._encoder.get_hold_ms() if self._encoder else 0
        reset_overlay = hold_ms >= self.RESET_OVERLAY_START_MS

        if delta or clicks or reset_overlay:
            was_off = not self._display_on
            self.wake_display()
            if not was_off or reset_overlay:
                self._handle_input(delta, clicks)
            elif self._sleep and self._sleep.is_locked() and clicks >= 3:
                self._handle_input(0, clicks)

        if self._display_on and not ringing and not reset_overlay and self._sleep_timer.is_expired():
            self.sleep_display()
            return False

        if not self._display_on or not self._oled:
            return False

        if self._dirty or reset_overlay or self._refresh_timer.is_expired():
            self._dirty = False
            self._oled.fill(0)
            if reset_overlay:
                self._render_soft_reset_overlay(hold_ms)
            elif ringing:
                self._render_alarm_ringing()
            elif self._feedback_timer.is_running():
                self._render_sleep_exited()
            elif self._sleep and self._sleep.is_locked():
                self._render_sleep_locked()
            elif self._screen == 0:
                self._render_home()
            elif self._screen == 1:
                self._render_zen()
            elif self._screen == 2:
                self._render_alarm()
            elif self._screen == 3:
                self._render_wifi()
            else:
                self._render_clock_recovery()
            self._oled.show()
            return True
        return False

    # Helper grafici comuni (intestazione, pagina a 3 righe, selettore HH:MM, menu scorrevole)
    def _hdr(self, title, right=""):
        oled = self._oled
        oled.text(title[:16], 0, 0, 1)
        if right:
            oled.text(right, max(0, 128 - len(right) * 8), 0, 1)
        oled.hline(0, 10, 128, 1)

    def _page(self, title, line1="", line2="", line3="", right=""):
        self._hdr(title, right)
        oled = self._oled
        if line1:
            oled.text(line1[:16], 0, 16, 1)
        if line2:
            oled.text(line2[:16], 0, 32, 1)
        if line3:
            oled.text(line3[:16], 0, 50, 1)

    def _time_page(self, title, label_h, label_m, hour, minute, ok_label):
        if self._edit_field == 0:
            self._page(title, label_h, "   [%02d]: %02d" % (hour, minute), "1x:Min  2x:Esci")
        else:
            self._page(title, label_m, "    %02d :[%02d]" % (hour, minute), "1x:%s 2x:Ore" % ok_label)

    def _menu(self, title, labels):
        self._hdr(title)
        start = max(0, self._cursor - 3)
        for row, label in enumerate(labels[start:start + 4]):
            prefix = ">" if (start + row) == self._cursor else " "
            self._oled.text((prefix + label)[:16], 0, 14 + row * 12, 1)

    def _render_home(self):
        time_str = self._clock_sync.get_formatted_logical_time() if self._clock_sync else "--:--"
        self._hdr("ZENDOCK", time_str)
        oled = self._oled
        wifi_ok = self._net and self._net.is_wifi_connected()
        wifi_str = ("WiFi:" + (self._net.get_active_ssid() or "OK")) if wifi_ok else "WiFi:OFF"
        alarm_cnt = self._alarm.get_active_alarm_count() if self._alarm else 0
        alarm_str = ("Sveglia: ON (%d)" % alarm_cnt) if alarm_cnt else "Sveglia: OFF"
        temp = self._dht22.get_temperature() if self._dht22 else None
        hum = self._dht22.get_humidity() if self._dht22 else None
        temp_str = ("%.1fC" % temp) if temp is not None else "--.-C"
        hum_str = ("%d%%" % int(round(hum))) if hum is not None else "--%"
        env_str = "T:%s H:%s" % (temp_str, hum_str)

        if self._zen and self._zen.is_active():
            oled.text(wifi_str[:16], 0, 14, 1)
            oled.text(alarm_str[:16], 0, 26, 1)
            oled.text(env_str[:16], 0, 38, 1)
            if self._zen.get_state() == self._zen.STATE_OVERTIME_WAIT:
                secs = self._zen.get_extra_closed_seconds()
                oled.text("ZEN +%02d:%02d" % (secs // 60, secs % 60), 0, 52, 1)
            else:
                secs = self._zen.get_remaining_seconds()
                oled.text("ZEN %02d:%02d" % (secs // 60, secs % 60), 0, 52, 1)
        else:
            oled.text(wifi_str[:16], 0, 16, 1)
            oled.text(alarm_str[:16], 0, 31, 1)
            oled.text(env_str[:16], 0, 46, 1)

    def _render_zen(self):
        zen = self._zen
        state = zen.get_state() if zen else "IDLE"
        if state == zen.STATE_IDLE:
            self._page("MODALITA ZEN", "Stato: Pronto", "Default: %dm" % zen.get_target_minutes(), "1x: Imposta Zen")
        elif state == zen.STATE_SET_TIMER:
            self._page("MODALITA ZEN", "Durata Timer:", "  > %3d min <" % zen.get_target_minutes(), "1x:Apri  2x:Esci")
        elif state == zen.STATE_WAIT_INSERT:
            self._page("MODALITA ZEN", "Inserisci tel.", "1x: Chiudi+Avvia", "2x: Chiudi+Esci")
        elif state == zen.STATE_CLOSING_CHECK:
            self._page("MODALITA ZEN", "Chiusura vano...", "Check Hall + IR")
        elif state == zen.STATE_ACTIVE:
            rem_s = zen.get_remaining_seconds()
            self._page("MODALITA ZEN", "Sessione attiva", "Resta: %02d:%02d" % (rem_s // 60, rem_s % 60), "Mano: apri prima")
        elif state == zen.STATE_CONFIRM_EARLY_OPEN:
            choice = "  NO   >[SI]" if zen.get_early_open_selection() else ">[NO]    SI"
            self._page("MODALITA ZEN", "Aprire prima?", choice, "1x: Conferma")
        elif state == zen.STATE_OVERTIME_WAIT:
            extra_s = zen.get_extra_closed_seconds()
            self._page("MODALITA ZEN", "TEMPO SCADUTO!", "Extra: +%02d:%02d" % (extra_s // 60, extra_s % 60), "Passa mano: apri")
        else:
            self._page("MODALITA ZEN", "! AVVISO ZEN !", zen.get_alert_message(), "1x: Chiudi")

    def _render_alarm(self):
        if self._sub_state == "alarm_menu":
            self._menu("MENU SVEGLIA", [item[1] for item in self._alarm_items()])
        elif self._sub_state == "alarm_add":
            self._time_page("NUOVA SVEGLIA", "Imposta ORE:", "Imposta MINUTI:", self._edit_hour, self._edit_min, "Salva")
        elif self._sub_state == "sleep_setup":
            wake_h, wake_m = self._sleep.get_wake_time()
            self._time_page("MODALITA SONNO", "Fine sonno ORE:", "Fine sonno MIN:", wake_h, wake_m, "Blocca")
        else:
            status = "ON" if (self._alarm and self._alarm.is_global_enabled()) else "OFF"
            cnt = self._alarm.get_active_alarm_count() if self._alarm else 0
            self._page("SVEGLIA & SONNO", "Stato: " + status, "Attive: %d" % cnt, "1x: Gestisci")

    def _render_wifi(self):
        if self._sub_state == "wifi_select":
            nets = self._net.get_available_known_networks() if self._net else []
            self._menu("RETI CONOSCIUTE", ["%s %d" % (net["ssid"][:10], net["rssi"]) for net in nets] + ["< Indietro"])
        elif self._net and self._net.is_wifi_connected():
            self._page(
                "WI-FI & EMQX",
                "SSID:" + (self._net.get_active_ssid() or "OK"),
                self._net.get_ip() or "-",
                "MQTT: " + ("OK" if self._net.is_mqtt_connected() else "OFF"),
            )
        else:
            known = self._net.get_available_known_networks() if self._net else []
            saved = self._config.get_public_wifi_info().get("ssids", []) if self._config else []
            cnt = len(known) if known else len(saved)
            self._page("WI-FI & EMQX", "Non connesso", "Reti note: %d" % cnt, "1x: Scansiona")

    def _render_clock_recovery(self):
        if self._sub_state == "clock_menu":
            self._menu("IMPOSTA ORA", ["Orario Digitale", "Regola Lancette", "< Indietro"])
        elif self._sub_state == "clock_set_logical":
            self._time_page("ORARIO DIGITALE", "Imposta ORE:", "Imposta MINUTI:", self._edit_hour, self._edit_min, "Salva")
        elif self._sub_state == "clock_set_mechanical":
            self._time_page("REGOLA LANCETTE", "Lancette ORE:", "Lancette MIN:", self._edit_hour or 12, self._edit_min, "Salva")
        else:
            logical_str = self._clock_sync.get_formatted_logical_time() if self._clock_sync else "--:--"
            mech_str = self._clock_sync.get_formatted_mechanical_time() if self._clock_sync else "--:--"
            bottom = "Allineamento..." if (self._clock_sync and self._clock_sync.is_aligning()) else "1x: Modifica"
            self._page("OROLOGIO", "Ora: " + logical_str, "Lancette: " + mech_str, bottom)

    # Schermate dedicate a blocco sonno, feedback uscita anticipata, sveglia attiva e soft reset
    def _render_sleep_locked(self):
        wake_h, wake_m = self._sleep.get_wake_time()
        self._hdr("MODALITA SONNO")
        oled = self._oled
        oled.text("BLOCCO ATTIVO", 0, 16, 1)
        oled.text("Sveglia: %02d:%02d" % (wake_h, wake_m), 0, 28, 1)
        oled.text("Passati: %dm" % self._sleep.get_elapsed_minutes(), 0, 40, 1)
        oled.text("3x CLICK: ESCI", 0, 54, 1)

    def _render_sleep_exited(self):
        self._page(
            "MODALITA SONNO",
            "Sonno interrotto",
            "Durata: %d min" % self._sleep_exit_min,
            "Sveglia rimossa",
        )

    def _render_alarm_ringing(self):
        time_str = self._clock_sync.get_formatted_logical_time() if self._clock_sync else "--:--"
        oled = self._oled
        color = 0 if self._alarm.get_oled_blink_phase() else 1
        if color == 0:
            oled.fill_rect(0, 0, 128, 64, 1)
        oled.text("*** SVEGLIA ***", 4, 8, color)
        oled.text("     " + time_str, 4, 28, color)
        oled.text("SCUOTI PER STOP", 4, 48, color)

    def _render_soft_reset_overlay(self, hold_ms):
        self._hdr("! SOFT RESET !")
        oled = self._oled
        rem_sec = (max(0, self.SOFT_RESET_MS - int(hold_ms)) + 999) // 1000
        oled.text("Riavvio tra %ds" % rem_sec, 8, 18, 1)
        oled.rect(8, 34, 112, 12, 1)
        bar_w = int(108 * min(1.0, max(0.0, float(hold_ms) / self.SOFT_RESET_MS)))
        if bar_w > 0:
            oled.fill_rect(10, 36, bar_w, 8, 1)
        oled.text("Rilascia:annulla", 0, 52, 1)
