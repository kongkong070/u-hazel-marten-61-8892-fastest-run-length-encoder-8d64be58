# Fastest Run-Length Encoder

[![make.fun bounty](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/kongkong070/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/rank.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/kongkong070/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/reward.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)

A Python 3.13 program that reads one line of lowercase ASCII letters
(1 to 900,000 of them) from `/input/<id>.in` and writes its run-length
encoding to `/output/<id>.out`, turning `aaabbc` into `a3b2c1`. Every
maximal run of the same letter becomes the letter followed by the run
length in decimal, with no separators; a one-letter run still gets its
count of 1.

## How it works

Speed is the whole point, so the inner loop is not a loop over letters
at all. The line is split into run-aligned chunks of about 16 KiB, and
inside a chunk the bytes are treated as one big integer, letting
Python's C-coded big-int arithmetic act as a byte-parallel (SWAR)
vector unit:

- XOR-ing the integer with itself shifted by one byte marks where
  neighbouring letters differ; a couple of mask operations turn that
  into a mask holding `0x01` at the first byte of every run.
- The run letters are the chunk masked by that pattern with zero bytes
  deleted (`bytes.translate`, one C pass).
- Each run's digit is built by counting: nine rounds add the mask of
  runs still going after that many letters, so a run of length L ≤ 9
  ends up holding `chr(48 + L)`. The rounds stop early when no run is
  still going, so lines of short runs cost only a round or two.
- Letters and digits are interleaved with slice assignment, in C.
- Runs longer than 9 keep a placeholder that is patched with the true
  length afterwards — individually when they are rare, or, when a chunk
  holds many runs of length 10–18, by tagging each length with its own
  placeholder byte and rewriting it with one `bytes.replace` pass.

A line made of a single repeated letter is answered directly. The
program uses only the standard library, needs no network, and is
deterministic: the same input always writes the same output bytes.

## Running it

The grader runs `python3 -P -s main.py` with the test in `/input` and
expects the answer in `/output`. For a local check, point the program
elsewhere with the `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR`
environment variables:

```sh
mkdir -p /tmp/in /tmp/out
printf 'aaabbc\n' > /tmp/in/ex.in
MAKEFUN_INPUT_DIR=/tmp/in MAKEFUN_OUTPUT_DIR=/tmp/out python3 -P -s main.py
cat /tmp/out/ex.out   # a3b2c1
```

## License

MIT — see [LICENSE](LICENSE).
