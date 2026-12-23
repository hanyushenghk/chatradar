"""ChatRadar local HTTP service. Data is private to the OS user, not encrypted."""
import argparse
from pathlib import Path
import threading

# Keep public imports used by V0.3 integrations and test doubles. New code
# imports its dependencies from the owning module, never from this launcher.
import os
import sys
import ai
import importer
import recognition
from api.assets import WEB
from api.gateway import Handler, create_server
from src.contracts import ROOT, SPACES, MAX_FILE, MAX_REQUEST, MAX_RECORDS, Invalid, require, stamp
from src.domain import clean_patch, fresh
from src.imports import commit_import, failure, file_bytes, merge, prepare, preview, read_export
from src.storage import fingerprint, private_dir, stable_read, write_json
from src.store import Store


def monitor(store, stop):
    while not stop.is_set():
        store.tick(background=True)
        stop.wait(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".local")
    args = parser.parse_args()
    store = Store(args.data_dir)
    stop = threading.Event()
    with create_server(store, args.port) as server:
        worker = threading.Thread(target=monitor, args=(store, stop), daemon=True)
        worker.start()
        print(f"ChatRadar    http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            worker.join()


if __name__ == "__main__":
    main()
