"""Kelly e drawdown da C6 só cripto, vol baixa, carteira com posições simultâneas.
Cada trade usa f% do saldo da hora da entrada como margem; o resultado entra no saldo na saída.
Uso: python tools/kelly.py [horas_max]  (padrão 48)"""
import pathlib, sys
import numpy as np, pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import opt, universe
from vol_regime import C6


def trades(fee=0.0005, hold=None):
    P = opt.load(); off = np.array(P["offs"])
    E = opt.Engine(P, (50_000,)); E.regimes()
    vol = pd.Series(E.index_level).pct_change(fill_method=None).rolling(672).std()
    med = vol.rolling(8640, min_periods=4320).median()
    low = ((vol <= med) & vol.notna() & med.notna()).to_numpy()
    m = universe.mascara_binance(P); P["R"][:, ~m] = np.nan; P["V"][:, ~m] = 0
    E = opt.Engine(P, (50_000,))
    out = []
    for per in opt.SPLITS:
        t = E.run({**C6, "hold": hold or C6["hold"]}, per, fee)
        t["ent"] = t["i"].to_numpy() + off[t["j"].to_numpy()]
        t["sai"] = t["k"].to_numpy() + off[t["j"].to_numpy()]
        t = t[low[t["ent"].to_numpy()]].copy(); t["per"] = per
        out.append(t)
    return pd.concat(out).sort_values("ent").reset_index(drop=True), E.tmin


def sim(t, f):
    """Retorna (crescimento log total, drawdown máximo, curva)."""
    ev = sorted([(e, 1, n) for n, e in enumerate(t["ent"])] + [(s, 0, n) for n, s in enumerate(t["sai"])])
    eq, peak, dd, aberto, marg = 1.0, 1.0, 0.0, 0.0, {}
    pnl = t["pnl"].to_numpy(); curva = []
    for bar, tipo, n in ev:  # saídas antes de entradas no mesmo bar
        if tipo == 1:
            marg[n] = f * eq
        else:
            eq += marg.pop(n) * pnl[n]
            if eq <= 0: return -np.inf, 1.0, curva
            peak = max(peak, eq); dd = max(dd, 1 - eq / peak); curva.append((bar, eq))
    return np.log(eq), dd, curva


def main():
    hold = int(sys.argv[1]) * 4 if len(sys.argv) > 1 else None  # horas -> barras de 15m
    t, tmin = trades(hold=hold)
    print(f"saída por tempo: {(hold or C6['hold']) // 4}h")
    anos = (t["sai"].max() - t["ent"].min()) * opt.BAR / (365.25 * 86400e3)
    r = t["pnl"].to_numpy()
    print(f"{len(t)} trades | acerto {np.mean(r > 0):.1%} | média {r.mean():+.1%} | ganho médio {r[r > 0].mean():+.0%} | perda média {r[r < 0].mean():+.0%}")
    fs = np.round(np.arange(0.005, 0.301, 0.005), 3)
    print("\nKelly (carteira simultânea, maximiza crescimento):")
    for per in list(opt.SPLITS) + ["tudo"]:
        s = t if per == "tudo" else t[t["per"] == per].reset_index(drop=True)
        g = [sim(s, f)[0] for f in fs]
        print(f"  {per:10s} n={len(s):5d}  Kelly = {fs[int(np.argmax(g))]:.1%}")
    rows = []
    for f in (0.01, 0.02, 0.03, 0.05, 0.075, 0.10):
        lg, dd, _ = sim(t, f)
        _, ddt, _ = sim(t[t["per"] == "teste"].reset_index(drop=True), f)
        rows.append({"margem/trade": f"{f:.1%}", "retorno a.a.": f"{np.exp(lg / anos) - 1:+.0%}",
                     "DD máx (tudo)": f"{dd:.0%}", "DD máx (teste)": f"{ddt:.0%}"})
    print(f"\nSimulação {anos:.1f} anos, taxa 0,05%/lado:"); print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
