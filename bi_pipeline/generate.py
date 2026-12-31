"""Gerador determinístico da camada raw (extração simulada do ERP da distribuidora fictícia).

Tudo sai de um único ``numpy.random.Generator`` com semente fixa, consumido sempre na mesma ordem:
a mesma ``Config`` gera os mesmos arquivos. O ano de aquecimento (2023) é simulado para que 2024 já
comece com carteira, histórico de compras e metas baseadas no ano anterior, mas não é exportado.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import reference as ref
from .config import Config

SEGMENT_NAMES = list(ref.SEGMENTS)
SIZE_NAMES = list(ref.SIZES)
PAYER_NAMES = list(ref.PAYER_PROFILES)
CATEGORY_INDEX = {c: i for i, c in enumerate(ref.CATEGORIES)}

LINES_PER_ORDER = {"Mercadinho": 4.0, "Padaria": 2.8, "Bar e Lanchonete": 2.4, "Depósito de Bebidas": 2.6,
                   "Restaurante": 2.8}
NEW_CUSTOMERS_BASE = 7.0  # clientes novos por mês no início do aquecimento
NEW_CUSTOMERS_GROWTH = 0.03  # acréscimo por mês decorrido
SERRANA_EXTRA_NEW = 2.2  # clientes novos extras/mês na Região Serrana após a expansão
SAME_STORE_GROWTH = 0.015  # crescimento anual da compra por cliente (frequência e volume)
SALES_GOAL = {2024: 0.10, 2025: 0.12, 2026: 0.10}  # crescimento exigido sobre o mesmo mês do ano anterior
NEW_REP_FULL_TARGET = 30000.0  # meta mensal de um vendedor novo após a rampa de 6 meses
RETURN_REASON_OVERRIDE = {
    "Cerveja Long Neck 330ml": (0.70, 0.08, 0.14, 0.08),
    "Leite UHT Integral": (0.20, 0.55, 0.15, 0.10),
    "Água Sanitária 2L": (0.62, 0.05, 0.20, 0.13),
}


@dataclass
class RawData:
    """Tabelas da camada raw, já no formato dos CSV."""

    municipios: pd.DataFrame
    vendedores: pd.DataFrame
    produtos: pd.DataFrame
    precos: pd.DataFrame
    promocoes: pd.DataFrame
    clientes: pd.DataFrame
    pedidos: pd.DataFrame
    itens_pedido: pd.DataFrame
    devolucoes: pd.DataFrame
    titulos: pd.DataFrame
    metas: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return dict(vars(self))


def _month_index(d: date, origin: date) -> int:
    return (d.year - origin.year) * 12 + d.month - origin.month


def _iso(days: np.ndarray, origin: date) -> list[str]:
    base = np.datetime64(origin, "D")
    return np.datetime_as_string(base + days.astype("timedelta64[D]"), unit="D").tolist()


class _Generator:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.origin = cfg.warmup_start
        self.n_days = (cfg.end - self.origin).days + 1
        self.days = [self.origin + timedelta(days=i) for i in range(self.n_days)]
        self.n_months = _month_index(cfg.end, self.origin) + 1
        self.day_month = np.array([_month_index(d, self.origin) for d in self.days])
        self.day_year = np.array([d.year for d in self.days])
        # Peso do dia: segunda a sexta = 1, sábado = 0,5, domingo e feriado = 0 (sem entrega)
        weight = np.array([0.0 if d in ref.HOLIDAYS or d.weekday() == 6 else (0.5 if d.weekday() == 5 else 1.0)
                           for d in self.days])
        self.day_weight = weight
        self.month_weight = np.bincount(self.day_month, weights=weight, minlength=self.n_months)
        self.month_first_day = np.array([np.argmax(self.day_month == m) for m in range(self.n_months)])
        self.month_ym = [(self.origin.year + (self.origin.month - 1 + m) // 12, (self.origin.month - 1 + m) % 12 + 1)
                         for m in range(self.n_months)]

    # ------------------------------------------------------------------ catálogo
    def products(self) -> None:
        rows = []
        for base_idx, (cat, sub, desc, pack, price, cost, demand, qty, ret_rate) in enumerate(ref.PRODUCT_BASES, 1):
            for brand_idx, (brand, price_f, demand_f) in enumerate(ref.BRANDS[cat][: ref.BRANDS_PER_BASE[cat]], 1):
                jitter_p, jitter_c = self.rng.uniform(0.97, 1.03, size=2)
                popularity = demand * demand_f * self.rng.lognormal(0.0, 0.95)
                rows.append({
                    "categoria": cat, "subcategoria": sub, "descricao": desc, "embalagem": pack, "marca": brand,
                    "sku": f"{cat[:3].upper()}-{base_idx:02d}{brand_idx}",
                    "preco_2023": round(price * price_f * jitter_p, 2),
                    "custo_2023": round(min(cost * price_f * jitter_c, price * price_f * jitter_p * 0.93), 2),
                    "demanda": popularity, "qtd_media": qty, "taxa_devolucao": ret_rate,
                })
        prod = pd.DataFrame(rows)
        prod.insert(0, "id_produto", np.arange(1, len(prod) + 1))
        prod["produto"] = prod["descricao"] + " " + prod["marca"]
        self.prod = prod
        self.n_prod = len(prod)
        self.prod_cat = prod["categoria"].map(CATEGORY_INDEX).to_numpy()

        years = list(range(self.origin.year, self.cfg.end.year + 1))
        self.years = years
        price = np.zeros((self.n_prod, len(years)))
        cost = np.zeros((self.n_prod, len(years)))
        price[:, 0] = prod["preco_2023"].to_numpy()
        cost[:, 0] = prod["custo_2023"].to_numpy()
        for yi, year in enumerate(years[1:], 1):
            p_inc = prod["categoria"].map(ref.PRICE_INCREASE[year]).to_numpy()
            c_inc = prod["categoria"].map(ref.COST_INCREASE[year]).to_numpy()
            price[:, yi] = np.round(price[:, yi - 1] * (1 + p_inc), 2)
            cost[:, yi] = np.round(cost[:, yi - 1] * (1 + c_inc), 2)
        self.price = price
        self.cost = cost

        # Promoções mensais: produto -> desconto promocional
        promo = np.zeros((self.n_prod, self.n_months))
        weights = np.sqrt(prod["demanda"].to_numpy())
        weights = weights / weights.sum()
        for m, (_, month) in enumerate(self.month_ym):
            n_promo = {11: 10, 12: 7}.get(month, 5)
            chosen = self.rng.choice(self.n_prod, size=n_promo, replace=False, p=weights)
            promo[chosen, m] = self.rng.choice([0.08, 0.10, 0.12, 0.15], size=n_promo)
        self.promo = promo

    # ------------------------------------------------------------------ clientes
    def customers(self) -> None:
        cfg, rng = self.cfg, self.rng
        mun_codes = np.array([m[0] for m in ref.MUNICIPALITIES])
        mun_region = np.array([m[2] for m in ref.MUNICIPALITIES])
        mun_weight = np.array([m[3] for m in ref.MUNICIPALITIES])
        serrana = mun_region == "Região Serrana"
        serrana_start = (ref.SERRANA_START - self.origin).days

        cad_days: list[np.ndarray] = []
        mun_idx: list[np.ndarray] = []
        new_flags: list[np.ndarray] = []

        n0 = cfg.initial_customers
        span = (self.origin - date(2015, 1, 1)).days
        cad_days.append(-rng.integers(1, span, size=n0))
        w0 = np.where(serrana, 0.0, mun_weight)
        mun_idx.append(rng.choice(len(mun_codes), size=n0, p=w0 / w0.sum()))
        new_flags.append(np.zeros(n0, dtype=bool))

        working = np.flatnonzero(self.day_weight == 1.0)
        for m in range(self.n_months):
            first = self.month_first_day[m]
            month_days = working[self.day_month[working] == m]
            n_new = rng.poisson(NEW_CUSTOMERS_BASE + NEW_CUSTOMERS_GROWTH * m)
            open_serrana = first >= serrana_start
            w = mun_weight if open_serrana else np.where(serrana, 0.0, mun_weight)
            idx = rng.choice(len(mun_codes), size=n_new, p=w / w.sum())
            if open_serrana:
                n_extra = rng.poisson(SERRANA_EXTRA_NEW)
                idx = np.concatenate([idx, rng.choice(np.flatnonzero(serrana), size=n_extra)])
            cad_days.append(rng.choice(month_days, size=len(idx)))
            mun_idx.append(idx)
            new_flags.append(np.ones(len(idx), dtype=bool))

        cad = np.concatenate(cad_days)
        mun = np.concatenate(mun_idx)
        is_new = np.concatenate(new_flags)
        order = np.lexsort((mun, cad))  # ordem de cadastro define o id do cliente
        cad, mun, is_new = cad[order], mun[order], is_new[order]
        n = len(cad)

        seg_share = np.array([ref.SEGMENT_SHARE[s] for s in SEGMENT_NAMES])
        seg = rng.choice(len(SEGMENT_NAMES), size=n, p=seg_share)
        size_old = np.array([ref.SIZES[s][0] for s in SIZE_NAMES])
        size_new = np.array([0.60, 0.32, 0.08])
        size = np.where(is_new, rng.choice(3, size=n, p=size_new), rng.choice(3, size=n, p=size_old))
        payer_share = np.array([ref.PAYER_PROFILES[p][0] for p in PAYER_NAMES])
        payer = rng.choice(len(PAYER_NAMES), size=n, p=payer_share)
        freq_mult = rng.lognormal(0.0, 0.2, size=n)
        qty_mult = rng.lognormal(0.0, 0.25, size=n)

        # Carteira: vendedor responsável pelo município (Capital dividida entre os quatro vendedores)
        capital_reps = [r.rep_id for r in ref.SALES_REPS if r.team == "Capital"]
        mun_rep = {code: r.rep_id for r in ref.SALES_REPS for code in r.municipalities}
        rep = np.array([mun_rep.get(int(mun_codes[i]), 0) for i in mun])
        n_cap = int((rep == 0).sum())
        rep[rep == 0] = rng.choice(capital_reps, size=n_cap, p=[0.28, 0.26, 0.25, 0.21])

        # Churn mensal: risco por segmento, porte, perfil de pagamento e tempo de casa
        seg_churn = np.array([ref.SEGMENTS[s][2] for s in SEGMENT_NAMES])[seg]
        size_factor = np.array([1.2, 1.0, 0.6])[size]
        payer_factor = np.array([0.9, 1.1, 1.8])[payer]
        churn = np.full(n, np.iinfo(np.int64).max // 4, dtype=np.int64)
        for m in range(1, self.n_months):
            first = self.month_first_day[m]
            n_month_days = int((self.day_month == m).sum())
            active = (cad < first) & (churn > first)
            tenure_factor = np.where(first - cad < 180, 1.5, 1.0)
            hazard = seg_churn * size_factor * payer_factor * tenure_factor
            hit = active & (rng.random(n) < hazard)
            churn[hit] = first + rng.integers(0, n_month_days, size=int(hit.sum()))

        self.cust = {
            "cad": cad, "mun": mun_codes[mun], "region": mun_region[mun], "seg": seg, "size": size,
            "payer": payer, "freq_mult": freq_mult, "qty_mult": qty_mult, "rep": rep, "churn": churn,
        }
        self.n_cust = n

    # ------------------------------------------------------------------ pedidos
    def orders(self) -> None:
        rng, c = self.rng, self.cust
        seg_freq = np.array([ref.SEGMENTS[s][0] for s in SEGMENT_NAMES])[c["seg"]]
        size_freq = np.array([ref.SIZES[s][1] for s in SIZE_NAMES])[c["size"]]
        base_freq = seg_freq * size_freq * c["freq_mult"]
        order_day: list[np.ndarray] = []
        order_cust: list[np.ndarray] = []
        for day in np.flatnonzero(self.day_weight > 0):
            m = self.day_month[day]
            month = self.month_ym[m][1]
            trend = 1 + SAME_STORE_GROWTH * day / 365.25
            p = base_freq * ref.ORDER_SEASONALITY[month - 1] * trend * self.day_weight[day] / self.month_weight[m]
            active = (c["cad"] <= day) & (day < c["churn"])
            draw = rng.random(self.n_cust) < p
            hit = np.flatnonzero(active & (draw | (c["cad"] == day)))
            order_day.append(np.full(len(hit), day))
            order_cust.append(hit)
        self.o_day = np.concatenate(order_day)
        self.o_cust = np.concatenate(order_cust)
        self.n_orders = len(self.o_day)

    def lines(self) -> None:
        rng, c = self.rng, self.cust
        affinity = np.array([ref.SEGMENTS[s][1] for s in SEGMENT_NAMES])  # segmento x categoria
        season = np.array([ref.SEASONALITY[cat] for cat in ref.CATEGORIES])  # categoria x mês
        demand = self.prod["demanda"].to_numpy()
        lam_lines = np.array([LINES_PER_ORDER[s] for s in SEGMENT_NAMES])

        cache: dict[tuple[int, int], np.ndarray] = {}
        o_seg = c["seg"][self.o_cust]
        o_month = self.day_month[self.o_day]
        n_lines = 1 + np.minimum(rng.poisson(lam_lines[o_seg] - 1), 13)
        line_order = np.repeat(np.arange(self.n_orders), n_lines)
        line_prod = np.empty(len(line_order), dtype=np.int64)
        pos = 0
        for i in range(self.n_orders):
            key = (int(o_seg[i]), int(o_month[i]))
            probs = cache.get(key)
            if probs is None:
                cal_month = self.month_ym[key[1]][1]
                w = demand * affinity[key[0], self.prod_cat] * season[self.prod_cat, cal_month - 1]
                w = w * np.where(self.promo[:, key[1]] > 0, 1.8, 1.0)
                probs = w / w.sum()
                cache[key] = probs
            k = int(n_lines[i])
            line_prod[pos:pos + k] = rng.choice(self.n_prod, size=k, replace=False, p=probs)
            pos += k

        l_day = self.o_day[line_order]
        l_cust = self.o_cust[line_order]
        l_month = self.day_month[l_day]
        l_cal_month = np.array([ym[1] for ym in self.month_ym])[l_month]
        l_year_idx = self.day_year[l_day] - self.origin.year
        promo_disc = self.promo[line_prod, l_month]
        size_qty = np.array([ref.SIZES[s][2] for s in SIZE_NAMES])[c["size"][l_cust]]
        size_disc = np.array([ref.SIZES[s][3] for s in SIZE_NAMES])[c["size"][l_cust]]
        q_season = season[self.prod_cat[line_prod], l_cal_month - 1] ** 0.6
        trend = 1 + SAME_STORE_GROWTH * l_day / 365.25
        lam = (self.prod["qtd_media"].to_numpy()[line_prod] * size_qty * c["qty_mult"][l_cust] * q_season * trend
               * np.where(promo_disc > 0, 1.35, 1.0))
        qty = 1 + rng.poisson(np.maximum(lam - 1, 0.05))

        list_price = self.price[line_prod, l_year_idx]
        discount = np.round(promo_disc + size_disc, 4)
        unit_price = np.round(list_price * (1 - discount), 2)
        unit_cost = self.cost[line_prod, l_year_idx]

        self.lines_df = pd.DataFrame({
            "order": line_order, "day": l_day, "cust": l_cust, "prod": line_prod, "qty": qty,
            "list_price": list_price, "discount": discount, "unit_price": unit_price, "unit_cost": unit_cost,
            "promo": promo_disc > 0,
        })

    def returns(self) -> None:
        rng, ln = self.rng, self.lines_df
        seg_factor = np.where(self.cust["seg"][ln["cust"].to_numpy()] == SEGMENT_NAMES.index("Bar e Lanchonete"),
                              1.25, 1.0)
        rate = 1.6 * self.prod["taxa_devolucao"].to_numpy()[ln["prod"].to_numpy()] * seg_factor
        hit = np.flatnonzero(rng.random(len(ln)) < rate)
        qty = ln["qty"].to_numpy()[hit]
        partial = rng.random(len(hit)) < 0.55
        part_qty = 1 + np.floor(rng.random(len(hit)) * np.ceil(qty / 2)).astype(np.int64)
        ret_qty = np.where(qty == 1, 1, np.where(partial, part_qty, qty))
        ret_day = ln["day"].to_numpy()[hit] + 1 + np.minimum(rng.poisson(3, size=len(hit)), 19)
        default_w = np.array([w for _, w in ref.RETURN_REASONS])
        reasons = [r for r, _ in ref.RETURN_REASONS]
        names = self.prod["descricao"].to_numpy()[ln["prod"].to_numpy()[hit]]
        u = rng.random(len(hit))
        reason_idx = np.empty(len(hit), dtype=np.int64)
        for i, name in enumerate(names):
            w = np.array(RETURN_REASON_OVERRIDE.get(name, default_w))
            reason_idx[i] = min(int(np.searchsorted(np.cumsum(w) / w.sum(), u[i], side="right")), len(w) - 1)
        keep = ret_day < self.n_days  # devoluções depois da data de corte ainda não aconteceram
        self.ret = pd.DataFrame({
            "line": hit[keep], "day": ret_day[keep], "qty": ret_qty[keep],
            "reason": np.array(reasons)[reason_idx[keep]],
        })

    def receivables(self) -> None:
        rng, c = self.rng, self.cust
        ln = self.lines_df
        value = np.round(ln["qty"].to_numpy() * ln["unit_price"].to_numpy(), 2)
        order_value = np.round(np.bincount(ln["order"].to_numpy(), weights=value, minlength=self.n_orders), 2)
        size = c["size"][self.o_cust]
        term = np.array([ref.SIZES[s][4] for s in SIZE_NAMES])[size]
        cash = (size == 0) & (rng.random(self.n_orders) < 0.30)
        term = np.where(cash, 0, term)
        due = self.o_day + term
        payer = c["payer"][self.o_cust]
        prof = [ref.PAYER_PROFILES[p] for p in PAYER_NAMES]
        p_late = np.array([p[1] for p in prof])[payer]
        d_min = np.array([p[2] for p in prof])[payer]
        d_max = np.array([p[3] for p in prof])[payer]
        year_factor = np.array([ref.DELAY_YEAR_FACTOR[int(y)] for y in self.day_year[self.o_day]])
        p_default = np.array([p[4] for p in prof])[payer]
        late = rng.random(self.n_orders) < p_late * year_factor
        span = d_max - d_min
        delay = np.where(late, d_min + np.floor(rng.beta(1.2, 2.5, size=self.n_orders) * (span + 1)), 0).astype(int)
        never = rng.random(self.n_orders) < p_default * year_factor
        paid_day = due + delay
        paid_day = np.where(never | (paid_day >= self.n_days), -1, paid_day)
        self.rec = pd.DataFrame({"term": term, "due": due, "paid": paid_day, "value": order_value})

    def targets(self) -> pd.DataFrame:
        ln, ret = self.lines_df, self.ret
        n_reps = max(r.rep_id for r in ref.SALES_REPS)
        sales = np.round(ln["qty"].to_numpy() * ln["unit_price"].to_numpy(), 2)
        line_rep = self.cust["rep"][ln["cust"].to_numpy()]
        line_month = self.day_month[ln["day"].to_numpy()]
        net = np.zeros((n_reps + 1, self.n_months))
        np.add.at(net, (line_rep, line_month), sales)
        ret_line = ret["line"].to_numpy()
        ret_value = np.round(ret["qty"].to_numpy() * ln["unit_price"].to_numpy()[ret_line], 2)
        np.add.at(net, (line_rep[ret_line], self.day_month[ret["day"].to_numpy()]), -ret_value)

        rows = []
        start_m = _month_index(self.cfg.start, self.origin)
        serrana_m = _month_index(ref.SERRANA_START, self.origin)
        for r in ref.SALES_REPS:
            first_m = serrana_m if r.team == "Região Serrana" else max(start_m, _month_index(r.hired, self.origin))
            for m in range(max(start_m, first_m), self.n_months):
                year, month = self.month_ym[m]
                last_year = net[r.rep_id, m - 12]
                goal = last_year * (1 + SALES_GOAL[year])
                if r.team == "Região Serrana":
                    ramp = NEW_REP_FULL_TARGET * ref.ORDER_SEASONALITY[month - 1] * min(1.0, (m - first_m + 1) / 6)
                    goal = max(goal, ramp)
                rows.append({"id_vendedor": r.rep_id, "ano": year, "mes": month,
                             "valor_meta": float(round(goal / 500) * 500)})
        return pd.DataFrame(rows)

    # ------------------------------------------------------------------ saída
    def build(self) -> RawData:
        self.products()
        self.customers()
        self.orders()
        self.lines()
        self.returns()
        self.receivables()
        metas = self.targets()
        return self._export(metas)

    def _export(self, metas: pd.DataFrame) -> RawData:
        cfg, c, origin = self.cfg, self.cust, self.origin
        start_day = (cfg.start - origin).days

        municipios = pd.DataFrame(ref.MUNICIPALITIES, columns=["id_municipio", "municipio", "regiao", "_peso"])
        municipios = municipios.drop(columns="_peso").assign(uf="RJ")[["id_municipio", "municipio", "uf", "regiao"]]
        vendedores = pd.DataFrame([{"id_vendedor": r.rep_id, "vendedor": r.name, "equipe": r.team,
                                    "data_admissao": r.hired.isoformat()} for r in ref.SALES_REPS])

        produtos = self.prod[["id_produto", "sku", "produto", "marca", "categoria", "subcategoria", "embalagem"]].copy()
        out_years = [y for y in self.years if y >= cfg.start.year]
        precos = pd.DataFrame([
            {"id_produto": int(pid), "ano": y, "preco_tabela": float(self.price[i, y - origin.year]),
             "custo_unitario": float(self.cost[i, y - origin.year])}
            for y in out_years for i, pid in enumerate(self.prod["id_produto"])
        ])
        promo_rows = []
        for m in range(_month_index(cfg.start, origin), self.n_months):
            year, month = self.month_ym[m]
            for i in np.flatnonzero(self.promo[:, m] > 0):
                promo_rows.append({"id_produto": int(self.prod["id_produto"].iat[i]), "ano": year, "mes": month,
                                   "desconto_promocional": float(self.promo[i, m])})
        promocoes = pd.DataFrame(promo_rows)

        # Pedidos do período exportado
        in_period = np.flatnonzero(self.o_day >= start_day)
        order_id = np.full(self.n_orders, -1, dtype=np.int64)
        order_id[in_period] = 100001 + np.arange(len(in_period))
        cust_id = np.arange(1, self.n_cust + 1)
        pedidos = pd.DataFrame({
            "id_pedido": order_id[in_period],
            "data_pedido": _iso(self.o_day[in_period], origin),
            "id_cliente": cust_id[self.o_cust[in_period]],
            "id_vendedor": c["rep"][self.o_cust[in_period]],
        })

        ln = self.lines_df
        line_in = np.flatnonzero(order_id[ln["order"].to_numpy()] >= 0)
        line_id = np.full(len(ln), -1, dtype=np.int64)
        line_id[line_in] = 1 + np.arange(len(line_in))
        sel = ln.iloc[line_in]
        itens = pd.DataFrame({
            "id_item": line_id[line_in],
            "id_pedido": order_id[sel["order"].to_numpy()],
            "id_produto": self.prod["id_produto"].to_numpy()[sel["prod"].to_numpy()],
            "quantidade": sel["qty"].to_numpy(),
            "preco_tabela": sel["list_price"].to_numpy(),
            "desconto_pct": sel["discount"].to_numpy(),
            "preco_unitario": sel["unit_price"].to_numpy(),
            "custo_unitario": sel["unit_cost"].to_numpy(),
            "em_promocao": np.where(sel["promo"].to_numpy(), "S", "N"),
        })

        ret = self.ret[line_id[self.ret["line"].to_numpy()] >= 0]
        devolucoes = pd.DataFrame({
            "id_devolucao": np.arange(1, len(ret) + 1),
            "id_item": line_id[ret["line"].to_numpy()],
            "data_devolucao": _iso(ret["day"].to_numpy(), origin),
            "quantidade": ret["qty"].to_numpy(),
            "motivo": ret["reason"].to_numpy(),
        })

        rec = self.rec.iloc[in_period]
        paid = rec["paid"].to_numpy()
        paid_iso = _iso(np.maximum(paid, 0), origin)
        titulos = pd.DataFrame({
            "id_titulo": np.arange(1, len(rec) + 1),
            "id_pedido": order_id[in_period],
            "data_emissao": _iso(self.o_day[in_period], origin),
            "data_vencimento": _iso(rec["due"].to_numpy(), origin),
            "data_pagamento": [d if p >= 0 else "" for d, p in zip(paid_iso, paid, strict=True)],
            "valor": rec["value"].to_numpy(),
        })

        # Cadastro de clientes: quem comprou no período ou cujo churn (última compra + 90 dias) cai nele
        last_order = np.full(self.n_cust, -10**9, dtype=np.int64)
        np.maximum.at(last_order, self.o_cust, self.o_day)
        relevant = last_order >= start_day - 90
        idx = np.flatnonzero(relevant)
        term = np.array([ref.SIZES[s][4] for s in SIZE_NAMES])
        clientes = pd.DataFrame({
            "id_cliente": cust_id[idx],
            "cliente": self._customer_names(len(self.cust["cad"]))[idx],
            "segmento": np.array(SEGMENT_NAMES)[c["seg"][idx]],
            "porte": np.array(SIZE_NAMES)[c["size"][idx]],
            "id_municipio": c["mun"][idx],
            "id_vendedor": c["rep"][idx],
            "data_cadastro": _iso(c["cad"][idx], origin),
            "prazo_pagamento_dias": term[c["size"][idx]],
            "data_ultima_compra": _iso(last_order[idx], origin),
        })
        return RawData(municipios, vendedores, produtos, precos, promocoes, clientes, pedidos, itens, devolucoes,
                       titulos, metas)

    def _customer_names(self, n: int) -> np.ndarray:
        rng = np.random.default_rng(self.cfg.seed + 1)  # nomes não mexem na sequência principal
        names: list[str] = []
        seen: set[str] = set()
        for s in self.cust["seg"]:
            prefixes = ref.CUSTOMER_NAME_PREFIX[SEGMENT_NAMES[int(s)]]
            for attempt in range(50):
                prefix = prefixes[rng.integers(len(prefixes))]
                core = ref.CUSTOMER_NAME_CORE[rng.integers(len(ref.CUSTOMER_NAME_CORE))]
                suffix = ref.CUSTOMER_NAME_SUFFIX[rng.integers(len(ref.CUSTOMER_NAME_SUFFIX))]
                parts = [prefix, core, suffix]
                name = " ".join(p for p in parts if p)
                if attempt >= 40:
                    name = f"{name} {attempt - 38}"
                if name not in seen:
                    break
            seen.add(name)
            names.append(name)
        assert len(names) == n
        return np.array(names, dtype=object)


def generate(cfg: Config | None = None) -> RawData:
    """Gera a camada raw completa em memória."""
    return _Generator(cfg or Config()).build()


def round_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Arredonda floats para 4 casas: evita representações diferentes entre plataformas."""
    out = df.copy()
    for col in out.select_dtypes(include="float").columns:
        out[col] = out[col].round(4)
    return out


def write_csv(df: pd.DataFrame, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    round_columns(df).to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def save_raw(raw: RawData, cfg: Config) -> None:
    for name, df in raw.tables().items():
        write_csv(df, cfg.raw_dir / f"{name}.csv")

