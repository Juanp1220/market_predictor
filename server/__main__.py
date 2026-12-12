"""Start the API server:  python -m server

Prints the address to type into the phone app. Your phone and computer must be
on the same Wi-Fi network.
"""

import argparse
import socket

import uvicorn

from .app import create_app


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; this just picks the LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    url = f"http://{local_ip()}:{a.port}"
    print("\n" + "=" * 60)
    print("  Market Predictor server is starting")
    print(f"  Phone app server address:  {url}")
    print(f"  Test it in your phone's browser: {url}/api/health")
    print("  Keep this window open. Press Ctrl+C to stop.")
    print("=" * 60 + "\n")
    uvicorn.run(create_app(), host="0.0.0.0", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
