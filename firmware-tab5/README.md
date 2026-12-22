# Tab5 conversation UI

Landscape split-pane for M5Stack Tab5. Left: session list. Right: current conversation. The board joins 2.4 GHz Wi-Fi and pulls conversation snapshots from the Mac LAN service (`bridge/tab5_http.py`). USB is only needed to flash.

## Host tests

```bash
make -C firmware-tab5/host_test test
```

## Build

```bash
. ~/esp/esp-idf/export.sh
cd firmware-tab5
idf.py set-target esp32p4
idf.py build
```

ESP-IDF 5.4.2 is required.

## Live data

Keep the Mac on the same 2.4 GHz Wi-Fi and run:

```bash
/Users/yanx/ESP32/CodexPet/.venv/bin/python bridge/tab5_http.py
```

The Tab5 joins the Wi-Fi stored in the local CodexPet secrets file, finds the Mac by UDP discovery, and pulls `GET /tab5/snapshot`. USB serial is not used after flashing.

## Flash later

This overwrites the factory demo.

```bash
idf.py -p PORT flash monitor
```

Restore factory firmware with M5Burner and the Tab5 factory image.