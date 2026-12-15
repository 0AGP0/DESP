"""Override PlatformIO UPLOADER with project-local esptool 5.3.1 after env setup."""
Import("env")

from pathlib import Path

esptool = Path(env["PROJECT_DIR"]) / "tools" / "esptool-5.3.1" / "bin" / "esptool"
if not esptool.is_file():
    print(
        "ERROR: missing tools/esptool-5.3.1 — run scripts/bootstrap_esptool531.sh"
    )
    env.Exit(1)

# Must run as post: script so this wins over platform builder defaults.
env.Replace(UPLOADER=str(esptool))
print("DESP: using project-local esptool 5.3.1 ->", esptool)
print("DESP: UPLOADER now", env.subst("$UPLOADER"))
