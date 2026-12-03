import csv
import hashlib
import math
import statistics
import struct
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "data" / "kepler"
SOURCE = DATA / "kplr010666592-2009166043257_llc.fits"
DIGEST = "37faa7dc82fa5d9ec6d794369d93def0d78a49c91e61cf19bb4cafe571bb8f6c"


def read_header(blob, position):
    values = {}
    while position + 80 <= len(blob):
        card = blob[position:position + 80].decode("ascii")
        position += 80
        key = card[:8].strip()
        if key == "END":
            return values, (position + 2879) // 2880 * 2880
        if card[8:10] == "= ":
            values[key] = card[10:].split("/", 1)[0].strip().strip("'").strip()
    raise ValueError("Incomplete FITS header")


def extract(blob):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("Unexpected input. This converter reads the supplied Kepler Q1 product.")
    primary, extension = read_header(blob, 0)
    table, data_start = read_header(blob, extension)
    if primary["KEPLERID"] != "10666592" or table["XTENSION"] != "BINTABLE":
        raise ValueError("Unexpected target or table type")
    formats = {"D": ">d", "E": ">f", "J": ">i"}
    columns = {}
    width = 0
    for i in range(1, int(table["TFIELDS"]) + 1):
        field = struct.Struct(formats[table[f"TFORM{i}"]])
        columns[table[f"TTYPE{i}"]] = (field, width)
        width += field.size
    if width != int(table["NAXIS1"]):
        raise ValueError("Unexpected row length")

    observations = []
    for row in range(int(table["NAXIS2"])):
        start = data_start + row * width
        time, flux, quality = [
            columns[key][0].unpack_from(blob, start + columns[key][1])[0]
            for key in ("TIME", "PDCSAP_FLUX", "SAP_QUALITY")
        ]
        if quality == 0 and math.isfinite(time) and math.isfinite(flux) and flux > 0:
            observations.append((time, flux))
    median = statistics.median(flux for _, flux in observations)
    return [(time, flux / median) for time, flux in observations]


def main():
    points = extract(SOURCE.read_bytes())
    output = DATA / "hat-p-7-q1.csv"
    with output.open("w", encoding="ascii", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["time", "flux"])
        writer.writerows((f"{t:.8f}", f"{f:.9f}") for t, f in points)
    print(f"{output.name}: {len(points)} observations, {points[-1][0] - points[0][0]:.2f} days")


if __name__ == "__main__":
    main()
