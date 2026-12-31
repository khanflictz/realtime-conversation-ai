# Benchmarks

One run on 2026-12-31. Apple M3 Pro, 18 GB of memory. Another local AI app was busy on the same Mac, so a quiet Mac may be faster; that was not measured.

| Step | Median | 95th percentile | Samples |
|---|---|---|---|
| Turn 160 ms of sound into text, with the voice check | 75 ms | 192 ms | 188 |
| Finish the text when somebody stops | 68 ms | 95 ms | 7 |
| First word of a line, once asked for | 401 ms | 729 ms | 7 |
| First word of the line for the final text, after their last sound | 579 ms | 825 ms | 4 |

Loading: 4.7 s. Summary and notes after the call: 10.6 s.
Turns found: 7 of 7. Speaker right: 7, unsure: 0. Words wrong: 5 of 77.

## How it was measured

`scripts/benchmark.py` starts the real service with the real models. It plays a 36-second demo call at real speed, 160 ms at a time, and follows the same steps as the page: draft on the first quiet piece, settle after 0.8 seconds of quiet.

"After their last sound" starts at the last piece that was louder than the mic cutoff. It includes the 160 ms piece the app must wait for to notice the quiet. Drawing on the screen and the delay of a real microphone are not included.

Repeat it:

```bash
python3 scripts/make_demo.py && python3 scripts/benchmark.py
```

## What this does not show

- It is one short call with four customer turns and two clean computer voices, a woman's and a man's. That says nothing about accuracy with real people, noise, accents, similar voices or phone sound.
- Most of the wrong words come from one sentence. The spoken order number "four one seven nine" was heard as "four hundred and seventeen". In another run it became "four hundred and seventy nine". Don't trust it with numbers.
- With so few samples, the 95th percentile is close to the slowest one.
- The quality of the suggested lines was not scored.
