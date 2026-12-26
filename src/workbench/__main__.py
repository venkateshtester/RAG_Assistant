"""Start the workbench.

  uv run python -m workbench                      # then open http://127.0.0.1:8080
  uv run python -m workbench --port 9000
  uv run python -m workbench --host 192.168.1.20  # also for the team's network. There is no login!
  uv run --env-file .env python -m workbench      # with the model chosen in .env
"""

from __future__ import annotations

import argparse
import os
import warnings
from pathlib import Path

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="workbench", description="Web page for the three agents.")
    parser.add_argument("--host", default="127.0.0.1", help="address of this computer to listen on")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if args.host == "0.0.0.0":
        raise SystemExit("Name the address your team will open, for example --host 192.168.1.20")
    os.chdir(Path(__file__).resolve().parents[2])  # every path in the agents starts at the project folder
    warnings.filterwarnings("ignore")
    from workbench.app import create_app
    if args.host not in ("127.0.0.1", "localhost"):
        print("WARNING: there is no login. Everyone who can reach this address can start runs and approve requirements.")
    print(f"Workbench: http://{args.host}:{args.port}", flush=True)
    uvicorn.run(create_app(hosts=("127.0.0.1", "localhost", args.host)), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
