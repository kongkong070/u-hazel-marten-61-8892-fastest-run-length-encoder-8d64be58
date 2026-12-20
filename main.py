"""Fastest run-length encoder.

Reads the single ``/input/<id>.in`` file (one line of lowercase letters)
and writes its run-length encoding to ``/output/<id>.out``: every maximal
run of the same letter becomes the letter followed by the run length in
decimal, e.g. ``aaabbc`` -> ``a3b2c1``.

Method
------
The line is processed in run-aligned chunks of about 16 KiB.  Inside a
chunk the bytes are treated as one big integer, so Python's C-coded
big-int arithmetic works as a byte-parallel (SWAR) vector unit:

* XOR-ing the integer with itself shifted by one byte gives a zero byte
  exactly where two neighbouring letters are equal.  Adding 0x7f to each
  byte sets the top bit of every non-zero byte (no carries occur: the
  XOR of two lowercase letters, or of a letter with the sentinel line
  feed appended to the chunk, is below 0x80).  Masking the top bits and
  shifting right by 15 bits yields a mask ``S`` holding 0x01 at the
  first byte of every run and 0x00 elsewhere.
* The run letters are ``data & (S * 255)`` with the zero bytes deleted,
  which the C-coded ``bytes.translate`` does in one pass.
* The digit for each run is built by counting: starting from ``S * 48``
  (the character ``'0'`` at every run start), each of nine rounds adds
  the mask of runs that are still going after that many letters.  A run
  of length L <= 9 therefore ends up with the character ``chr(48 + L)``,
  while a longer run ends with ``':'`` (58) as a placeholder.  The loop
  stops early once no run is still going, so lines of short runs cost
  only a round or two.
* Letters and digits are interleaved with slice assignment, again in C.
  The appended sentinel line feed forms a final dummy run whose two
  output bytes are trimmed off; it also terminates the chunk's last real
  run so its length is counted like any other.
* Placeholder runs (length over 9) are normally rare and are patched
  individually: their positions and lengths come from ``bytes.find``
  scans.  If a chunk holds many of them, nine extra counting rounds
  instead tag lengths 10..18 with distinct placeholder bytes that one
  ``bytes.replace`` pass each rewrites to the two-digit count.

A line consisting of a single repeated letter is answered directly.
Only the standard library is used, and the program is deterministic:
the same input always produces the same output bytes.
"""

import os

_CHUNK = 16384
_MANY_LONG_RUNS = 64
# The 0x80/0x7f byte-pattern masks depend only on the chunk length, and
# most chunks share one length, so they are built once and reused.
_MASKS = {}


def _encode_chunk(data):
    """Encode one chunk that starts and ends on a run boundary."""
    # A sentinel line feed terminates the last run; its dummy output
    # pair is removed again at the end.
    data = data + b"\n"
    n = len(data)
    whole = int.from_bytes(data, "big")
    masks = _MASKS.get(n)
    if masks is None:
        highs = int.from_bytes(b"\x80" * n, "big")  # 0x80 in every byte
        masks = (highs, highs - (highs >> 7))  # and 0x7f in every byte
        _MASKS[n] = masks
    highs, low7 = masks

    # Top bit set where neighbouring bytes differ, shifted so that the
    # 0x01 lands on the first byte of each run; byte 0 always starts one.
    starts = (((whole ^ (whole << 8)) + low7) & highs) >> 15
    starts |= 1 << (8 * n - 8)

    digits = starts * 48  # '0' at every run start
    still_going = starts & ~1  # the sentinel run never counts
    shifted = starts
    for _ in range(9):
        digits += still_going
        shifted <<= 8
        still_going &= ~shifted
        if not still_going:
            break

    long_runs = still_going  # runs longer than 9, if any
    tagged = []
    if long_runs:
        digits += long_runs  # ':' placeholder for a two-or-more-digit count
        if long_runs.bit_count() > _MANY_LONG_RUNS:
            # Tag lengths 10..18 with bytes ';'..'C' for replace passes.
            for length in range(10, 19):
                shifted <<= 8
                exact = still_going & shifted
                if exact:
                    digits += exact * (length - 9)
                    tagged.append(length)
                still_going &= ~shifted
                if not still_going:
                    break
            long_runs = still_going

    letters = (whole & (starts * 255)).to_bytes(n, "big")
    letters = letters.translate(None, b"\x00")
    digit_bytes = digits.to_bytes(n, "big").translate(None, b"\x00")

    out = bytearray(2 * len(letters))
    out[0::2] = letters
    out[1::2] = digit_bytes

    if long_runs:
        # Patch each remaining placeholder with its true length.  The
        # next run start after a long run gives its length, and the
        # placeholder's place among the digits gives its output offset.
        long_bytes = long_runs.to_bytes(n, "big")
        start_bytes = starts.to_bytes(n, "big")
        pieces = []
        last = 0
        search_from = 0
        pos = long_bytes.find(b"\x01")
        while pos != -1:
            length = start_bytes.find(b"\x01", pos + 1) - pos
            index = digit_bytes.find(b":", search_from)
            search_from = index + 1
            at = 2 * index + 1
            pieces.append(bytes(out[last:at]))
            pieces.append(str(length).encode())
            last = at + 1
            pos = long_bytes.find(b"\x01", pos + 1)
        pieces.append(bytes(out[last:-2]))  # drop the sentinel pair
        result = b"".join(pieces)
    else:
        del out[-2:]  # drop the sentinel pair
        result = bytes(out)

    for length in tagged:
        result = result.replace(bytes([58 + length - 9]),
                                str(length).encode())
    return result


def encode(data):
    """Return the run-length encoding of one line of lowercase letters."""
    if not data:
        return b""
    if data == data[0:1] * len(data):
        return data[0:1] + str(len(data)).encode()
    pieces = []
    total = len(data)
    at = 0
    while at < total:
        end = min(at + _CHUNK, total)
        if end < total and data[end] == data[end - 1]:
            # Move the boundary to the end of the run it fell inside, so
            # every chunk starts and ends on a run boundary.
            rest = data[end:]
            end += len(rest) - len(rest.lstrip(data[end:end + 1]))
        pieces.append(_encode_chunk(data[at:end]))
        at = end
    return b"".join(pieces)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = None
    for entry in os.listdir(in_dir):
        if entry.endswith(".in"):
            name = entry
            break
    if name is None:
        return
    with open(os.path.join(in_dir, name), "rb") as handle:
        line = handle.read().rstrip(b"\r\n")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, name[:-3] + ".out"), "wb") as handle:
        handle.write(encode(line))
        handle.write(b"\n")


if __name__ == "__main__":
    main()
