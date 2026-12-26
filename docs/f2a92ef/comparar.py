"""Resample whole ABBA rounds. Keep both observations of each shape together."""
import json
from pathlib import Path
from random import Random
from statistics import median

def comparison(samples):
    chunks = [samples[i:i+16] for i in range(0,len(samples),16)]
    assert len(chunks)==17 and all(len(r)==16 for r in chunks)
    # Cold start after a clean exit. Within each round compare ABBA slots.
    blocks = []
    for group in chunks:
        saved = group[2::4]
        assert [r['square_count'] > 0 for r in saved] == [False, True, True, False]
        assert all(r['saved'] and not r['hot'] for r in saved)
        blocks.append([r['elapsed_ns']/1e6 for r in saved])
    def effect(seq):
        a,b = (sorted(row[i] for row in seq for i in cols) for cols in [(0,3),(1,2)])
        return (median(b) - median(a), b[-2] - a[-2])
    def interval(values):
        values = sorted(values)
        return [round(values[i],3) for i in (249,9749)]
    rng = Random(240)
    estimates = [effect(rng.choices(blocks,k=17)) for _ in range(10000)]
    return dict(rounds=17, resamples=10000, seed=240, comparison='square minus rounded, saved cold',
                faster_rounds=sum(pair[1]+pair[2]<pair[0]+pair[3] for pair in blocks),
                median_delta_ms=round(effect(blocks)[0],3),
                p95_delta_ms=round(effect(blocks)[1],3),
                median_interval_ms=interval(x[0] for x in estimates),
                p95_interval_ms=interval(x[1] for x in estimates))

if __name__ == "__main__":
    here=Path(__file__).resolve().parent
    values=comparison(json.loads((here/'startup.json').read_text())['samples'])
    print(json.dumps(values,indent=2))
