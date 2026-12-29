"""Offline heartbeat example. It exits normally after ten sample batches."""

import time


def main():
    for batch in range(1, 11):
        time.sleep(2)
        result = sum(n * batch for n in range(100))
        print(f"{batch:02d}/10  ·  Örnek veri işlendi  ·  Toplam {result}", flush=True)
        # Send this line only after the real operation succeeds.
        print("PYREADER_OK", flush=True)


if __name__ == "__main__":
    main()
