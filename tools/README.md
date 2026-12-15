# DESP tools

## esptool 5.3.1 (stub-compatible)

PlatformIO’nun `tool-esptool` 2.50400.0 paketi esptool **5.4.0** getirir; bu sürümde stub flasher bu kartta başarısız olur.

Proje-yerel çözüm:

```bash
./scripts/bootstrap_esptool531.sh
```

`platformio.ini` içindeki varsayılan `esp32dev` ortamı `post:scripts/use_esptool_531.py` ile bu ikiliyi kullanır.

Yedek: `pio run -e esp32dev_nostub -t upload` → paket 5.4.0 + `--no-stub`.
