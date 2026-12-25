"""Starts the app; on the first start a setup page in the browser installs what is missing.

    python start.py --port 9000 --no-browser
"""

import argparse
import sys
import threading
import webbrowser
from http import HTTPStatus

import config
import installer
from web import LocalHandler, Server

SETUP_PAGE = config.ROOT / "ui" / "setup.html"
finished = threading.Event()


class SetupHandler(LocalHandler):
    def do_GET(self):
        if not self.from_this_page():
            return self.fail(HTTPStatus.FORBIDDEN, "not available from other sites")
        path, _ = self.route()
        if self.send_translation(path):
            pass
        elif path == "/":
            self.send_bytes(SETUP_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/setup":
            model = config.COLOUR_MODELS["tiny"]
            self.send_json({"progress": installer.progress, "ready": not installer.packages_missing(),
                            "colour": {"size": model["size"],
                                       "installed": config.model_path("tiny").exists()}})
        else:
            self.fail(HTTPStatus.NOT_FOUND, "no such page")

    def do_POST(self):
        if not self.from_this_page():
            return self.fail(HTTPStatus.FORBIDDEN, "not available from other sites")
        path, query = self.route()
        if path == "/api/setup":
            steps = [installer.install_packages]
            if query.get("colour") == "1":
                steps.append(lambda: installer.download_model(config.COLOUR_MODELS["tiny"]))
            try:
                installer.start(*steps)
            except ValueError as exc:
                return self.fail(HTTPStatus.CONFLICT, str(exc))
            self.send_json({})
        elif path == "/api/finish":
            if installer.progress["state"] == "working" or installer.packages_missing():
                return self.fail(HTTPStatus.CONFLICT, "setup is not finished yet")
            self.send_json({})
            finished.set()
        else:
            self.fail(HTTPStatus.NOT_FOUND, "no such action")


def run_setup(port: int, open_browser: bool) -> bool:
    """Serve the setup page until everything needed is installed; False if stopped."""
    url = f"http://127.0.0.1:{port}"
    try:
        server = Server(("127.0.0.1", port), SetupHandler)
    except OSError:
        print(f"Port {port} is in use, the setup is probably already open: {url}")
        if open_browser:
            webbrowser.open(url)
        return False
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"First start: finish the setup in your browser: {url}")
    if open_browser:
        webbrowser.open(url)
    try:
        while not finished.wait(0.5):  # in short steps, so Ctrl+C works on Windows
            pass
    except KeyboardInterrupt:
        return False
    server.shutdown()
    server.server_close()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Old photo enhancer")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = parser.parse_args()

    if installer.packages_missing():
        if not run_setup(args.port, not args.no_browser):
            return
        sys.argv.append("--no-browser")  # the setup page turns into the app by itself

    import app  # needs the packages
    app.main()


if __name__ == "__main__":
    main()
