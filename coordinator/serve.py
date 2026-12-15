"""Keep the local model server running until Ctrl+C. Run: python -m coordinator.serve"""
import time

from common import config
from coordinator import runtime


def main():
    cfg = config.load()
    with runtime.server(cfg) as info:
        print(f"Model ready on 127.0.0.1:{cfg['COORDINATOR_PORT']} using {info['devices']}. Ctrl+C stops it.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
