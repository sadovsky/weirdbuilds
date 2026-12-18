import numpy as np

from model.analyze import load_csv, smooth, summarize


def series(R, F, dt=0.1):
    t = np.arange(len(R)) * dt
    return {"t": t, "R": np.asarray(R, float), "F": np.asarray(F, float)}


def test_counts_clean_cycles():
    t = np.arange(0, 90, 0.1)
    s = summarize(series(40 + 25 * np.sin(2 * np.pi * t / 15), 20 + 0 * t))
    assert s["cycles"] == 6
    assert abs(s["period"] - 15) < 0.5
    assert s["rabbit_extinct_at"] is None and s["fox_extinct_at"] is None


def test_flat_noise_is_not_a_cycle():
    rng = np.random.default_rng(0)
    s = summarize(series(40 + rng.integers(-3, 4, 900), 20 + rng.integers(-2, 3, 900)))
    assert s["cycles"] == 0


def test_only_cycles_before_first_extinction_count():
    t = np.arange(0, 90, 0.1)
    F = np.where(t < 20, 10.0, 0.0)                 # foxes die out at t = 20
    s = summarize(series(40 + 25 * np.sin(2 * np.pi * t / 15), F))
    assert s["fox_extinct_at"] == 20.0
    assert s["cycles"] <= 2


def test_smooth_keeps_length_and_mean():
    x = np.arange(100.0)
    y = smooth(x, np.arange(100) * 0.1, 1.0)
    assert len(y) == 100 and abs(y[50] - 49.5) < 1.0


def test_load_csv_skips_comments(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("# quota=0.4\n# hello\nt,R,F\n0,3,1\n0.1,4,1\n# summary {}\n")
    d = load_csv(str(p))
    assert list(d["R"]) == [3, 4] and list(d["t"]) == [0, 0.1]
