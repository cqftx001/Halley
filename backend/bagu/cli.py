import argparse
import threading
import webbrowser

import uvicorn

from .db import ROOT


def main():
    parser = argparse.ArgumentParser(description="Halley 八股复习")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not (ROOT / "frontend/dist/index.html").exists():
        parser.error("请先执行 npm --prefix frontend run build")
    if not args.no_browser:
        threading.Timer(
            1.0, webbrowser.open, args=(f"http://127.0.0.1:{args.port}/",)
        ).start()
    uvicorn.run(
        "bagu.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
