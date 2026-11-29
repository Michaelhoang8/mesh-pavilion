"""Serve the native workbench plus unchanged original topology engine at /legacy/."""

import argparse
from pavilion.server import Server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8914)
    args = parser.parse_args()
    server = Server(("127.0.0.1", args.port))
    print(f"Mesh Pavilion: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
