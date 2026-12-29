# Evolve · Hardware-Rekonstruktion

**Offen · 29.12.2026** · SKY-EVOLVE-B-RCWB mit Tuya CBU / BK7231N

- [x] Herstellerunterlagen, FCC-Dokumente, Community-Berichte und Platinenfotos abgleichen.
- [x] CBU-Pins, Firmware und NANO-Prüfstand vergleichen. Einen editierbaren KiCad-Teilschaltplan anlegen.
- [ ] Versorgung vom USB-C-Eingang bis 3V3 und CEN prüfen.
- [ ] Originalkabel mit Taster und Anzeige getrennt von der Hauptplatine untersuchen.
- [ ] UART, RGBW-, Laser- und Motortreiber bis zu ihren Anschlüssen verfolgen.
- [ ] Messbefunde in KiCad übernehmen und die Netze mit der Platine abgleichen.

[Recovery](../../README.md#recovery-roadmap-für-den-evolve) · [Tasterdiagnose](emulator-roadmap.md#usb-c-button-findings-log-and-investigation-plan-2026-12-28) · [Verdrahtung](wiring.md)

## Befund am Board QS-337CL_Main.PCB REV1.6

Auf der [Lötseite](../../images/evolve-pcb-rear-pinout.png) das Foto für lesbare Schrift um 180° drehen. Die USB-C-Buchse liegt dann rechts unten. [Bestückungsseite](../../images/evolve-pcb-front.png) und [Pad-Detail](../../images/evolve-pcb-pad-detail.png) dienen zum Gegenprüfen. Die Fotos zeigen keine vollständige Leiterbahnführung unter Bauteilen. Die Bestückungsseite ist am Rand abgeschnitten.

| Bereich | Sichtbarer Aufdruck | Offene Frage |
| --- | --- | --- |
| USB-C | KEY, LED, GND, +5V | Welche Buchsenkontakte, Schutzbauteile und CBU-Pins gehören dazu? |
| Versorgung | 4.3V, 3V3 | Welche Regler und Zwischenstufen verbinden die Messpunkte? |
| Fünfpoliger Anschluss | W, B, G, R, VCC | Welche Treiber liegen zwischen PWM und Kontakt? |
| Zwei seitliche Anschlüsse | IN / 1.8V und IN / 7.8V | Welcher Kabelbaum führt zu Motor bzw. Laser? |
| Servicepads | Reset, GND, RX, TX, 3V3 | Durchgang zum Modul an dieser Revision bestätigen. |

Die Spannungsangaben sind Aufdrucke. Sie sind weder Messwerte noch Anweisungen zur Einspeisung. KEY und LED sind die ersten Suchpunkte für zwei getrennte Signalwege. Die Beschriftung allein belegt weder eine USB-Datenleitung noch die Polarität.

## KiCad und Prüfstand

Den [gesamten Projektordner](../../hardware/evolve) zusammenhalten und [evolve.kicad_pro](../../hardware/evolve/evolve.kicad_pro) öffnen. Der [Teilplan](../../hardware/evolve/evolve.kicad_sch) enthält das CBU mit allen 21 Modulanschlüssen. TP1–TP5 sind lokale Bezeichner in Leserichtung des Detailfotos. Die fünf Netze folgen der [bisherigen UART-Belegung](wiring.md#pcb-connections). Sie wurden am Gerät noch nicht einzeln durchgemessen.

| Signal | CBU-Pin | BK7231N | NANO-Pin |
| --- | --- | --- | --- |
| TP1 Reset | 18 | CEN | 13 oder 18 |
| TP2 GND | 13 | GND | 14 oder 19 |
| TP3 RX / TP4 TX | 16 / 15 | P10 / P11 | 17 / 16 |
| TP5 3V3 | 14 | 3V3 | 2 |
| UART2 RX / TX | 6 / 7 | P1 / P0 | 22 / 23 |
| Taster / Anzeige laut YAML, beide offen | 1 / 21 | P14 / P15 | 27 / 29 |
| Rot / Grün / Blau / Weiß | 10 / 11 / 12 / 19 | P6 / P26 / P24 / P9 | 26 / 6 / 7 / 20 |
| Laser / Motor laut YAML | 8 / 9 | P8 / P7 | 24 / 25 |

Verglichen mit [Tuya CBU](https://developer.tuya.com/en/docs/iot/cbu-module-datasheet?id=Ka07pykl5dk4u), [Tuya Sandwich NANO BK7231N](https://developer.tuya.com/en/docs/iot/tuya-sandwich-wifi-and-ble-soc-board-BK7231N?id=Kao72e6net3bs) und [v0.3-dev](../../firmware/esphome/galaxy-evolve-v0.3-dev.yaml). Die Tabelle vergleicht Funktionen. Die Platinen nicht miteinander verbinden.

**Prüfstand offen.** Tuya beschreibt S2 als Taster, der P9 auf Low zieht. P9 ist hier der Weiß-Ausgang. Vor dessen Ansteuerung Beschaltung der tatsächlichen NANO-Revision prüfen und den Konflikt auflösen. Für sechs PWM-Signale einen Logikanalysator oder LEDs mit passenden Vorwiderständen einsetzen. Motor und Laser bleiben am Prüfstand ausgespart. Ein separater Taster an P14 simuliert nur die YAML-Annahme.

**Prüfung mit KiCad 10.0.8** · PDF und XML-Netzliste exportiert. Die fünf Zweipunktnetze entsprechen der Tabelle. ERC meldet genau 16 offene CBU-Pins und keine weiteren Befunde. Unbekannte Anschlüsse bleiben bewusst offen, bis ihr Verlauf geklärt ist. Alle Pins sind für die Bestandsaufnahme passiv modelliert. Damit sind Treiberkonflikte und Spannungspegel nicht geprüft.

## Messfolge am Original

1. **Vorbereitung.** Platinenrevision und beide Seiten vollständig senkrecht fotografieren. Makros von USB-C, Regleraufdrucken, CBU-Rändern und Steckern ergänzen. Vor Öffnen oder Umstecken alle Spannungsquellen einschließlich UART trennen. [Laser elektrisch abstecken](flash.md#disconnect-the-laser), bevor das offene Gerät versorgt wird.
2. **Kabel allein, stromlos.** USB-A frei lassen. USB-C-Buchsen-Breakout mit einzeln zugänglichen Kontakten verwenden. Vorher Eigenverbindungen und Widerstände des Breakouts erfassen. VBUS und GND bis USB-A zuordnen. Widerstandsänderungen der übrigen Kontakte gegen GND, VBUS und untereinander bei losgelassenem und gedrücktem Taster erfassen. Stecker wenden und wiederholen. Keine Änderung schließt aktive Elektronik im Kabel nicht aus.
3. **Platine allein, stromlos.** Passives USB-C-Stecker-Breakout einsetzen. Kontakte bis KEY und LED verfolgen. Von dort beide Richtungen zu Widerständen, Transistoren und CBU prüfen. P14 und P15 sind Kandidaten. Bei fehlendem Durchgang den nächsten Bauteilanschluss dokumentieren. Auch die fünf Servicepads prüfen. Widerstand nur spannungsfrei messen.
4. **Versorgung zuerst.** Mit Originalnetzteil und Originalkabel GND als Bezug verwenden. +5V am Eingang, 3V3 am Modul und CEN beim Einschalten prüfen. Der FT232 bleibt als Stromquelle getrennt. Bei fehlender oder instabiler Versorgung oder dauerhaft niedrigem CEN die Versorgung bzw. Reset-Schaltung untersuchen, bevor die [Recovery](../../README.md#recovery-roadmap-für-den-evolve) weitergeht.
5. **Signal und Funktion.** Bei stabiler Versorgung KEY und LED zunächst hochohmig messen. Erst nach Pegelprüfung geeigneten Analysator anschließen. Ruhe, kurzen Druck, Halten und Loslassen mit CBU-Pegeln und Versorgung vergleichen. Falls die API wieder erreichbar ist, Star Button zusätzlich aufzeichnen. Die Firmware v0.3-dev deaktiviert serielle Logs. Stille an UART2 bleibt mehrdeutig.
6. **Treiber und Abnahme.** Kabelziele mechanisch identifizieren, anschließend stromlos jeden Ausgang über Treiber und Zwischenbauteile zurückverfolgen. Für jedes neue Netz Foto, Bauteilkennung, Endpunkte und Messbefund ergänzen. Erst danach KiCad aktualisieren und die Netzliste erneut abgleichen.

| Revision / Foto | Steckerorientierung | Endpunkte | Zustand | Messart und Wert | Schlussfolgerung |
| --- | --- | --- | --- | --- | --- |
| offen | – | – | – | – | Noch keine Messung |

## Quellenlage

Ein vollständiger Originalschaltplan für diese Revision oder das Kabel ließ sich in öffentlich auffindbaren Hersteller- und FCC-Unterlagen nicht belegen. [BlissLights](https://blisslights.com/products/evolve-cloud-usb-cord-replacement) nennt ein gemeinsames USB-A-auf-USB-C-Tasterkabel für Evolve und Cloud. Im [Elektroda-Thread](https://www.elektroda.com/rtvforum/topic3984240.html) werden ein funktionierender Kabeltaster bei ausgefallener Anzeige und eine Konfiguration mit GPIO14 beschrieben. Das liefert Anhaltspunkte für die Messung. Die Zuordnung der Anzeige zu GPIO15 stammt aus dem Projekt und bleibt unbestätigt.
