from tools.non_blocking_timer import NonBlockingTimer


class OledMenu:

    SCREEN_HOME = 0
    SCREEN_ZEN = 1
    SCREEN_ALARM = 2
    SCREEN_WIFI = 3
    SCREEN_CLOCK = 4
    SCREEN_COUNT = 5

    DEFAULT_SLEEP_MS = 60000
    DEFAULT_REFRESH_MS = 180
    RESET_OVERLAY_START_MS = 1500
    SOFT_RESET_MS = 7000

    # Inizializza la UI OLED 128x64 (5 schermate, sleep configurabile, PIR/Encoder wake, Day/Night, Soft Reset 7s)
    def __init__(
        self, oled, encoder, pir_sensor, gy2561, dht22,
        zen_controller, alarm_controller, sleep_controller,
        clock_sync, net_manager, config_manager,
    ):
        self._oled = oled
        self._enc = encoder
        self._pir = pir_sensor
        self._gy = gy2561
        self._dht = dht22
        self._zen = zen_controller
        self._alm = alarm_controller
        self._slp = sleep_controller
        self._clk = clock_sync
        self._net = net_manager
        self._cfg = config_manager

        self._scr = 0
        self._sub = None
        self._cur = 0
        self._eh = 7
        self._em = 30
        self._ef = 0
        self._on = True
        self._night = False
        self._dirty = True
        self._last_zen = None
        self._last_blk = False

        ms = int(self._cfg.get("oled_sleep_sec", 60)) * 1000
        self._slp_t = NonBlockingTimer(ms, periodic=False, auto_start=True)
        self._ref_t = NonBlockingTimer(self.DEFAULT_REFRESH_MS, periodic=True, auto_start=True)
        self.set_night_mode(self._gy.is_night_mode() if self._gy else False)

    def set_sleep_timeout_sec(self, seconds):
        self._slp_t.set_interval(max(60, min(300, int(seconds))) * 1000)
        if self._on:
            self._slp_t.start()

    def set_night_mode(self, enabled):
        self._night = bool(enabled)
        if self._oled:
            try:
                self._oled.invert(not self._night)
            except Exception:
                pass
        self._dirty = True

    def is_display_on(self):
        return self._on

    def get_current_screen(self):
        return self._scr

    def get_sub_state(self):
        return self._sub

    def get_edit_field(self):
        return self._ef

    def _start_time_edit(self, sub, h, m, h_mod=24):
        self._eh = int(h) % h_mod
        self._em = int(m) % 60
        self._ef = 0
        self._sub = sub

    def _step_time_edit(self, d, c, h_mod=24):
        if d:
            if self._ef == 0:
                self._eh = (self._eh + d) % h_mod
            else:
                self._em = (self._em + d) % 60
        if c == 1:
            if self._ef == 0:
                self._ef = 1
                return 0
            return 1
        if c >= 2:
            if self._ef == 1:
                self._ef = 0
                return 0
            return -1
        return 0

    def wake_display(self):
        if not self._on:
            self._on = True
            if self._oled:
                try:
                    self._oled.poweron()
                    self._oled.invert(not self._night)
                except Exception:
                    pass
            self._dirty = True
        self._slp_t.start()

    def sleep_display(self):
        if self._on:
            self._on = False
            self._slp_t.stop()
            if self._oled:
                try:
                    self._oled.poweroff()
                except Exception:
                    pass

    def _alarm_items(self):
        items = [
            ("g", "Globale:" + ("ON" if self._alm.is_global_enabled() else "OFF")),
            ("s", "Modalita Sonno"),
            ("a", "+ Nuova Sveglia"),
        ]
        for a in self._alm.get_alarms():
            items.append(("i", "%02d:%02d [%s]" % (a["hour"], a["minute"], "ON" if a["enabled"] else "OFF"), a["id"]))
        items.append(("b", "< Indietro"))
        return items

    def _in_zen(self, d, c):
        z = self._zen
        if not z:
            return False
        st = z.get_state()
        if st == z.STATE_CONFIRM_EARLY_OPEN:
            self._scr = 1
            if d:
                z.toggle_early_open_selection(d)
            if c:
                z.handle_early_open_decision(z.get_early_open_selection())
            self._dirty = True
            return True
        if st == z.STATE_ALERT:
            self._scr = 1
            if c:
                z.dismiss_alert()
                self._dirty = True
            return True
        if self._scr != 1:
            return False
        if st == z.STATE_SET_TIMER:
            if d:
                z.adjust_timer(d)
            if c == 1:
                z.confirm_timer_and_open()
            elif c >= 2:
                z.cancel_setup()
            self._dirty = True
            return True
        if st == z.STATE_WAIT_INSERT:
            if c:
                z.handle_insert_clicks(c)
                self._dirty = True
            return True
        return False

    def _in_sub(self, d, c):
        s = self._sub
        if s == "alarm_menu":
            items = self._alarm_items()
            if d:
                self._cur = (self._cur + d) % len(items)
            if c:
                sel = items[self._cur % len(items)]
                k = sel[0]
                if k == "g":
                    self._alm.set_global_enabled(not self._alm.is_global_enabled())
                elif k == "s":
                    self._slp.start_setup()
                    wh, wm = self._slp.get_wake_time()
                    self._start_time_edit("sleep_setup", wh, wm, 24)
                elif k == "a":
                    h, m = self._clk.get_logical_time() if self._clk else (7, 0)
                    tot = ((h * 60 + m + 5) // 5 * 5) % 1440
                    self._start_time_edit("alarm_add", tot // 60, tot % 60, 24)
                elif k == "i":
                    if c >= 2:
                        self._alm.remove_alarm(sel[2])
                        self._cur = min(self._cur, max(0, len(self._alarm_items()) - 1))
                    else:
                        self._alm.toggle_alarm(sel[2])
                else:
                    self._sub = None
                    self._cur = 0
            self._dirty = True
            return

        if s == "alarm_add":
            res = self._step_time_edit(d, c, 24)
            if res == 1:
                self._alm.upsert_alarm(self._eh, self._em, enabled=True)
                self._sub = "alarm_menu"
            elif res == -1:
                self._sub = "alarm_menu"
            self._dirty = True
            return

        if s == "sleep_setup":
            res = self._step_time_edit(d, c, 24)
            self._slp.set_wake_time(self._eh, self._em)
            if res == 1:
                self._slp.confirm_and_lock()
                self._sub = None
            elif res == -1:
                self._slp.cancel_setup()
                self._sub = "alarm_menu"
            self._dirty = True
            return

        if s == "wifi_select":
            nets = self._net.get_available_known_networks() if self._net else []
            if d:
                self._cur = (self._cur + d) % (len(nets) + 1)
            if c == 1 and self._cur < len(nets):
                self._net.connect_to_ssid(nets[self._cur]["ssid"])
            if c:
                self._sub = None
                self._cur = 0
            self._dirty = True
            return

        if s == "clock_menu":
            if d:
                self._cur = (self._cur + d) % 3
            if c == 1:
                if self._cur == 0:
                    h, m = self._clk.get_logical_time()
                    self._start_time_edit("clock_set_logical", h, m, 24)
                elif self._cur == 1:
                    h, m = self._clk.get_mechanical_time()
                    self._start_time_edit("clock_set_mechanical", h % 12, m, 12)
                else:
                    self._sub = None
                    self._cur = 0
            elif c >= 2:
                self._sub = None
                self._cur = 0
            self._dirty = True
            return

        if s in ("clock_set_logical", "clock_set_mechanical"):
            is_log = s == "clock_set_logical"
            res = self._step_time_edit(d, c, 24 if is_log else 12)
            if res == 1:
                if is_log:
                    self._clk.set_logical_time(self._eh, self._em, 0)
                else:
                    self._clk.set_mechanical_time(self._eh, self._em)
                self._sub = None
            elif res == -1:
                self._sub = "clock_menu"
            self._dirty = True

    def _handle_input(self, d, c):
        if not d and not c:
            return
        if self._slp and self._slp.is_locked():
            if c and self._slp.handle_locked_clicks(c):
                self._sub = None
                self._dirty = True
            return
        if self._alm and self._alm.is_ringing():
            return
        if self._in_zen(d, c):
            return
        if self._sub is not None:
            self._in_sub(d, c)
            return

        if d:
            self._scr = (self._scr + d) % 5
            self._dirty = True
        if c == 1:
            if self._scr == 1 and self._zen and self._zen.get_state() == self._zen.STATE_IDLE:
                self._zen.start_setup()
            elif self._scr == 2 and self._alm:
                self._sub = "alarm_menu"
                self._cur = 0
            elif self._scr == 3 and self._net and not self._net.is_wifi_connected():
                self._net.scan_known_networks()
                self._sub = "wifi_select"
                self._cur = 0
            elif self._scr == 4 and self._clk:
                self._sub = "clock_menu"
                self._cur = 0
            self._dirty = True

    def update(self):
        if self._gy:
            n = self._gy.is_night_mode()
            if n != self._night:
                self.set_night_mode(n)

        ring = bool(self._alm and self._alm.is_ringing())
        z = self._zen
        zst = z.get_state() if z else None
        if zst != self._last_zen:
            self._last_zen = zst
            self._dirty = True
            if z and zst in (z.STATE_CONFIRM_EARLY_OPEN, z.STATE_ALERT, z.STATE_OVERTIME_WAIT):
                self._scr = 1
                self.wake_display()

        if ring:
            self.wake_display()
            ph = self._alm.get_oled_blink_phase()
            if ph != self._last_blk:
                self._last_blk = ph
                self._dirty = True

        if self._pir and self._pir.motion_triggered():
            self.wake_display()

        d = self._enc.consume_delta() if self._enc else 0
        c = self._enc.consume_clicks() if self._enc else 0
        hold = self._enc.get_hold_ms() if self._enc else 0
        rst = hold >= self.RESET_OVERLAY_START_MS

        if d or c or rst:
            was_off = not self._on
            self.wake_display()
            if not was_off or rst:
                self._handle_input(d, c)
            elif self._slp and self._slp.is_locked() and c >= 3:
                self._handle_input(0, c)

        if self._on and not ring and not rst and self._slp_t.is_expired():
            self.sleep_display()
            return False

        if not self._on or not self._oled:
            return False

        if self._dirty or rst or self._ref_t.is_expired():
            self._dirty = False
            self._oled.fill(0)
            if rst:
                self._render_soft_reset_overlay(hold)
            elif ring:
                self._render_alarm_ringing()
            elif self._slp and self._slp.is_locked():
                self._render_sleep_locked()
            elif self._scr == 0:
                self._render_home()
            elif self._scr == 1:
                self._render_zen()
            elif self._scr == 2:
                self._render_alarm()
            elif self._scr == 3:
                self._render_wifi()
            else:
                self._render_clock_recovery()
            self._oled.show()
            return True
        return False

    def _hdr(self, title, right=""):
        o = self._oled
        o.text(title[:16], 0, 0, 1)
        if right:
            o.text(right, max(0, 128 - len(right) * 8), 0, 1)
        o.hline(0, 10, 128, 1)

    def _page(self, title, l1="", l2="", l3="", right=""):
        self._hdr(title, right)
        o = self._oled
        if l1:
            o.text(l1[:16], 0, 16, 1)
        if l2:
            o.text(l2[:16], 0, 32, 1)
        if l3:
            o.text(l3[:16], 0, 50, 1)

    def _time_page(self, title, l1_h, l1_m, h, m, ok_lbl):
        if self._ef == 0:
            self._page(title, l1_h, "   [%02d]: %02d" % (h, m), "1x:Min  2x:Esci")
        else:
            self._page(title, l1_m, "    %02d :[%02d]" % (h, m), "1x:%s 2x:Ore" % ok_lbl)

    def _menu(self, title, labels):
        self._hdr(title)
        start = max(0, self._cur - 3)
        for row, lbl in enumerate(labels[start:start + 4]):
            p = ">" if (start + row) == self._cur else " "
            self._oled.text((p + lbl)[:16], 0, 14 + row * 12, 1)

    def _render_home(self):
        t_str = self._clk.get_formatted_logical_time() if self._clk else "--:--"
        self._hdr("ZENDOCK", t_str)
        o = self._oled
        w = self._net and self._net.is_wifi_connected()
        o.text(("WiFi:" + ((self._net.get_active_ssid() or "OK") if w else "OFF"))[:16], 0, 14, 1)
        cnt = self._alm.get_active_alarm_count() if self._alm else 0
        o.text(("Svgl:ON (%d)" % cnt) if cnt else "Svgl:OFF", 0, 26, 1)
        t = self._dht.get_temperature() if self._dht else None
        h = self._dht.get_humidity() if self._dht else None
        ts = ("%.1fC" % t) if t is not None else "--.-C"
        hs = ("%d%%" % int(round(h))) if h is not None else "--%"
        o.text(("T:%s H:%s" % (ts, hs))[:16], 0, 38, 1)
        if self._zen and self._zen.is_active():
            if self._zen.get_state() == self._zen.STATE_OVERTIME_WAIT:
                s = self._zen.get_extra_closed_seconds()
                o.text("ZEN +%02d:%02d" % (s // 60, s % 60), 0, 52, 1)
            else:
                s = self._zen.get_remaining_seconds()
                o.text("ZEN %02d:%02d" % (s // 60, s % 60), 0, 52, 1)
        else:
            o.text("Ruota: schermate", 0, 52, 1)

    def _render_zen(self):
        z = self._zen
        st = z.get_state() if z else "IDLE"
        if st == z.STATE_IDLE:
            self._page("MODALITA ZEN", "Stato: Pronto", "Default: %dm" % z.get_target_minutes(), "1x: Imposta Zen")
        elif st == z.STATE_SET_TIMER:
            self._page("MODALITA ZEN", "Durata Timer:", "  > %3d min <" % z.get_target_minutes(), "1x:Apri  2x:Esci")
        elif st == z.STATE_WAIT_INSERT:
            self._page("MODALITA ZEN", "Inserisci tel.", "1x: Chiudi+Avvia", "2x: Chiudi+Esci")
        elif st == z.STATE_CLOSING_CHECK:
            self._page("MODALITA ZEN", "Chiusura vano...", "Check Hall + IR")
        elif st == z.STATE_ACTIVE:
            r = z.get_remaining_seconds()
            self._page("MODALITA ZEN", "Sessione attiva", "Resta: %02d:%02d" % (r // 60, r % 60), "Mano: apri prima")
        elif st == z.STATE_CONFIRM_EARLY_OPEN:
            ch = "  NO   >[SI]" if z.get_early_open_selection() else ">[NO]    SI"
            self._page("MODALITA ZEN", "Aprire prima?", ch, "1x: Conferma")
        elif st == z.STATE_OVERTIME_WAIT:
            e = z.get_extra_closed_seconds()
            self._page("MODALITA ZEN", "TEMPO SCADUTO!", "Extra: +%02d:%02d" % (e // 60, e % 60), "Passa mano: apri")
        else:
            self._page("MODALITA ZEN", "! AVVISO ZEN !", z.get_alert_message(), "1x: Chiudi")

    def _render_alarm(self):
        if self._sub == "alarm_menu":
            self._menu("MENU SVEGLIA", [x[1] for x in self._alarm_items()])
        elif self._sub == "alarm_add":
            self._time_page("NUOVA SVEGLIA", "Imposta ORE:", "Imposta MINUTI:", self._eh, self._em, "Salva")
        elif self._sub == "sleep_setup":
            wh, wm = self._slp.get_wake_time()
            self._time_page("MODALITA SONNO", "Fine sonno ORE:", "Fine sonno MIN:", wh, wm, "Blocca")
        else:
            st = "ON" if (self._alm and self._alm.is_global_enabled()) else "OFF"
            cnt = self._alm.get_active_alarm_count() if self._alm else 0
            self._page("SVEGLIA & SONNO", "Stato: " + st, "Sveglie att: %d" % cnt, "1x: Gestisci")

    def _render_wifi(self):
        if self._sub == "wifi_select":
            nets = self._net.get_available_known_networks() if self._net else []
            self._menu("RETI CONOSCIUTE", ["%s %d" % (n["ssid"][:10], n["rssi"]) for n in nets] + ["< Indietro"])
        elif self._net and self._net.is_wifi_connected():
            self._page(
                "WI-FI & EMQX",
                "SSID:" + (self._net.get_active_ssid() or "OK"),
                self._net.get_ip() or "-",
                "MQTT: " + ("OK" if self._net.is_mqtt_connected() else "OFF"),
            )
        else:
            known = self._net.get_available_known_networks() if self._net else []
            saved = self._cfg.get_public_wifi_info().get("ssids", []) if self._cfg else []
            cnt = len(known) if known else len(saved)
            self._page("WI-FI & EMQX", "Non connesso", "Reti note: %d" % cnt, "1x: Scansiona")

    def _render_clock_recovery(self):
        if self._sub == "clock_menu":
            self._menu("IMPOSTA ORA", ["Orario Logico", "Recovery Mecc.", "< Indietro"])
        elif self._sub == "clock_set_logical":
            self._time_page("ORARIO LOGICO", "Imposta ORE:", "Imposta MINUTI:", self._eh, self._em, "Salva")
        elif self._sub == "clock_set_mechanical":
            self._time_page("RECOVERY LANC.", "Lancette ORE:", "Lancette MIN:", self._eh or 12, self._em, "Allin.")
        else:
            ls = self._clk.get_formatted_logical_time() if self._clk else "--:--"
            ms = self._clk.get_formatted_mechanical_time() if self._clk else "--:--"
            bot = "Allineamento..." if (self._clk and self._clk.is_aligning()) else "1x: Modifica"
            self._page("OROLOGIO / REC.", "Logico: " + ls, "Mecc.:  " + ms, bot)

    def _render_sleep_locked(self):
        wh, wm = self._slp.get_wake_time()
        self._hdr("MODALITA SONNO")
        o = self._oled
        o.text("BLOCCO ATTIVO", 0, 16, 1)
        o.text("Sveglia: %02d:%02d" % (wh, wm), 0, 28, 1)
        o.text("Passati: %dm" % self._slp.get_elapsed_minutes(), 0, 40, 1)
        o.text("3x CLICK: ESCI", 0, 54, 1)

    def _render_alarm_ringing(self):
        t = self._clk.get_formatted_logical_time() if self._clk else "--:--"
        o = self._oled
        c = 0 if self._alm.get_oled_blink_phase() else 1
        if c == 0:
            o.fill_rect(0, 0, 128, 64, 1)
        o.text("*** SVEGLIA ***", 4, 8, c)
        o.text("     " + t, 4, 28, c)
        o.text("SCUOTI PER STOP", 4, 48, c)

    def _render_soft_reset_overlay(self, hold_ms):
        self._hdr("! SOFT RESET !")
        o = self._oled
        rem = (max(0, self.SOFT_RESET_MS - int(hold_ms)) + 999) // 1000
        o.text("Riavvio tra %ds" % rem, 8, 18, 1)
        o.rect(8, 34, 112, 12, 1)
        w = int(108 * min(1.0, max(0.0, float(hold_ms) / self.SOFT_RESET_MS)))
        if w > 0:
            o.fill_rect(10, 36, w, 8, 1)
        o.text("Rilascia:annulla", 0, 52, 1)
