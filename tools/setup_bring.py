"""Run interactively on the Pi. Never pass the Bring! password in shell arguments."""
import argparse
import asyncio
import getpass
import json
import logging
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bring_sync import BringError, load_config


async def configure(path):
    import aiohttp
    from bring_api import Bring
    logging.getLogger("bring_api").setLevel(logging.CRITICAL)
    if path.exists():
        raise BringError("Die Konfigurationsdatei existiert bereits. Sie wurde nicht überschrieben.")
    email = input("Bring!-E-Mail: ").strip()
    password = getpass.getpass("Bring!-Passwort (wird nicht angezeigt): ")
    if not email or not password:
        raise BringError("E-Mail und Passwort werden benötigt.")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            bring = Bring(session, email, password)
            await asyncio.wait_for(bring.login(), timeout=25)
            lists = (await bring.load_lists()).lists
            if not lists:
                raise BringError("Das Konto hat keine Einkaufslisten.")
            for index, item in enumerate(lists, 1):
                print(f"{index}. {item.name}")
            try:
                selected = int(input("Welche bestehende Liste verbinden? Nummer: ")) - 1
                if not 0 <= selected < len(lists):
                    raise ValueError()
            except ValueError:
                raise BringError("Ungültige Listenauswahl.") from None
            choice = lists[selected]
            # A read verifies list access; setup does not add or complete articles.
            await bring.get_list(choice.listUuid)
    except BringError:
        raise
    except Exception:
        raise BringError("Anmeldung oder Listenabruf fehlgeschlagen. Es wurde keine Konfiguration gespeichert.") from None
    config = {"email": email, "password": password, "list_uuid": choice.listUuid, "list_name": choice.name}
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False)
    load_config(path)
    print("Bestehende Liste verbunden. Zugangsdaten wurden nur in der geschützten Serverdatei gespeichert.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        asyncio.run(configure(args.config))
    except ImportError:
        parser.exit(1, "Bitte zuerst requirements-bring.txt mit Python 3.11 oder neuer installieren.\n")
    except (BringError, OSError) as error:
        message = str(error) if isinstance(error, BringError) else "Die Konfiguration konnte nicht gespeichert werden. Bitte Dateirechte und Speicherort prüfen."
        parser.exit(1, message + "\n")
    except (KeyboardInterrupt, EOFError):
        parser.exit(1, "Einrichtung abgebrochen.\n")


if __name__ == "__main__":
    main()
