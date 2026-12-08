"""
Bola de Cristal — coletor de dados.

Pergunta do painel: o mercado acertou?
Junta o que o mercado previa (pesquisa Focus do Banco Central) com o que
aconteceu de fato, e grava:
  dados/dados.js    -> window.DADOS = {...}  (o index.html carrega este arquivo)
  dados/dados.json  -> a mesma coisa, usada como "reserva" se uma fonte falhar
  dados/previsao_x_realizado.csv -> tabela para quem quiser baixar

Fontes:
  1. Focus (Expectativas de Mercado) ... Banco Central, API Olinda
  2. Dólar PTAX ........................ Banco Central, API Olinda
  3. IPCA, Selic e PIB realizados ...... Banco Central, API SGS
         433  = IPCA, variação mensal (%)
         432  = meta da Selic (% a.a., diária)
         7326 = PIB, variação real anual (%)

Se uma fonte falhar, o coletor mantém os dados anteriores dela e segue.
"""
import csv
import json
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import requests

PASTA = Path("dados")
PASTA.mkdir(exist_ok=True)
HOJE = date.today()
ANO = HOJE.year
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
OLINDA = "https://olinda.bcb.gov.br/olinda/servico"
FOCUS = OLINDA + "/Expectativas/versao/v1/odata"

# indicador no Focus -> chave curta usada no painel
IND = {
    "IPCA":      {"focus": "IPCA",      "nome": "IPCA",   "unid": "%",   "dec": 2, "top5": "M"},
    "Selic":     {"focus": "Selic",     "nome": "Selic",  "unid": "%",   "dec": 2, "top5": "C"},
    "PIB":       {"focus": "PIB Total", "nome": "PIB",    "unid": "%",   "dec": 2, "top5": "M"},
    "Cambio":    {"focus": "Câmbio",    "nome": "Dólar",  "unid": "R$",  "dec": 2, "top5": "M"},
}

# Meta de inflação (CMN): centro e tolerância, em pontos percentuais.
# 2003 e 2004: metas ajustadas pelo próprio CMN. Desde 2025 a meta é contínua (3%).
META = {2001: (4.0, 2.0), 2002: (3.5, 2.0), 2003: (4.0, 2.5), 2004: (5.5, 2.5),
        2005: (4.5, 2.5)}
for _y in range(2006, 2017): META[_y] = (4.5, 2.0)
META.update({2017: (4.5, 1.5), 2018: (4.5, 1.5), 2019: (4.25, 1.5), 2020: (4.0, 1.5),
             2021: (3.75, 1.5), 2022: (3.5, 1.5), 2023: (3.25, 1.5)})
for _y in range(2024, ANO + 6): META[_y] = (3.0, 1.5)

# Reserva dos valores realizados (IBGE / Banco Central), usada só se a SGS
# falhar na primeira coleta. Depois disso vale o que veio da SGS.
RESERVA_REAL = {
    "IPCA": {2001: 7.67, 2002: 12.53, 2003: 9.30, 2004: 7.60, 2005: 5.69, 2006: 3.14,
             2007: 4.46, 2008: 5.90, 2009: 4.31, 2010: 5.91, 2011: 6.50, 2012: 5.84,
             2013: 5.91, 2014: 6.41, 2015: 10.67, 2016: 6.29, 2017: 2.95, 2018: 3.75,
             2019: 4.31, 2020: 4.52, 2021: 10.06, 2022: 5.79, 2023: 4.62, 2024: 4.83,
             2025: 4.26},
    "Selic": {2001: 19.00, 2002: 25.00, 2003: 16.50, 2004: 17.75, 2005: 18.00, 2006: 13.25,
              2007: 11.25, 2008: 13.75, 2009: 8.75, 2010: 10.75, 2011: 11.00, 2012: 7.25,
              2013: 10.00, 2014: 11.75, 2015: 14.25, 2016: 13.75, 2017: 7.00, 2018: 6.50,
              2019: 4.50, 2020: 2.00, 2021: 9.25, 2022: 13.75, 2023: 11.75, 2024: 12.25,
              2025: 15.00},
    "PIB": {2001: 1.39, 2002: 3.05, 2003: 1.14, 2004: 5.76, 2005: 3.20, 2006: 3.96,
            2007: 6.07, 2008: 5.09, 2009: -0.13, 2010: 7.53, 2011: 3.97, 2012: 1.92,
            2013: 3.00, 2014: 0.50, 2015: -3.55, 2016: -3.28, 2017: 1.32, 2018: 1.78,
            2019: 1.22, 2020: -3.28, 2021: 4.76, 2022: 3.02, 2023: 3.24, 2024: 3.40,
            2025: 2.30},
}


def get(url, tentativas=4, **kw):
    kw.setdefault("timeout", 240)
    kw.setdefault("headers", UA)
    erro = None
    for i in range(tentativas):
        try:
            r = requests.get(url, **kw)
            if r.status_code == 200:
                return r
            erro = f"HTTP {r.status_code}"
        except Exception as e:  # noqa: BLE001
            erro = repr(e)
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url} -> {erro}")


def odata(entidade, filtro, select, extra=""):
    url = (f"{FOCUS}/{entidade}?$filter={quote(filtro)}&$select={select}"
           f"&$format=json{extra}")
    return get(url).json()["value"]


def r2(v, d=4):
    return None if v is None else round(float(v), d)


# ------------------------------------------------------------------ Focus
def focus_anual():
    """Histórico completo (desde 2000) dos 4 indicadores principais."""
    mensal, semanal, incerteza = {}, {}, {}
    ultima = "0000"
    corte_sem = f"{ANO - 2}-01-01"
    for k, cfg in IND.items():
        linhas = odata("ExpectativasMercadoAnuais",
                       f"Indicador eq '{cfg['focus']}' and baseCalculo eq 0",
                       "Data,DataReferencia,Mediana,Minimo,Maximo,DesvioPadrao,numeroRespondentes")
        print(f"  Focus {k}: {len(linhas)} linhas")
        por_ref = defaultdict(list)
        for r in linhas:
            por_ref[r["DataReferencia"]].append(r)
            ultima = max(ultima, r["Data"])
        mensal[k], semanal[k] = {}, {}
        for ref, L in por_ref.items():
            if not ref.isdigit() or int(ref) < 2001:
                continue
            L.sort(key=lambda r: r["Data"])
            # primeira pesquisa de cada mês
            vistos, M = set(), []
            for r in L:
                ym = r["Data"][:7]
                if ym in vistos:
                    continue
                vistos.add(ym)
                M.append([ym, r2(r["Mediana"]), r2(r["Minimo"]), r2(r["Maximo"]),
                          r2(r["DesvioPadrao"]), r["numeroRespondentes"]])
            mensal[k][ref] = M
            # última pesquisa de cada semana (só os anos recentes)
            if int(ref) >= ANO - 1:
                sem = {}
                for r in L:
                    if r["Data"] < corte_sem:
                        continue
                    d = date.fromisoformat(r["Data"])
                    sem[d.isocalendar()[:2]] = r
                semanal[k][ref] = [[r["Data"], r2(r["Mediana"]), r2(r["Minimo"]), r2(r["Maximo"])]
                                   for _, r in sorted(sem.items())]
        # incerteza: desvio-padrão da previsão para o ano seguinte, mês a mês
        inc = []
        for ref, M in mensal[k].items():
            for ym, med, mn, mx, dp, n in M:
                if int(ym[:4]) == int(ref) - 1:
                    inc.append([ym, dp, mn, mx, med])
        incerteza[k] = sorted(inc)
    return mensal, semanal, incerteza, ultima


def focus_top5():
    out = {}
    for k, cfg in IND.items():
        linhas = odata("ExpectativasMercadoTop5Anuais",
                       f"Indicador eq '{cfg['focus']}' and tipoCalculo eq '{cfg['top5']}'",
                       "Data,DataReferencia,Mediana")
        print(f"  Top 5 {k}: {len(linhas)} linhas")
        por_ref = defaultdict(dict)
        for r in sorted(linhas, key=lambda r: r["Data"]):
            ym = r["Data"][:7]
            if r["DataReferencia"].isdigit():
                por_ref[r["DataReferencia"]].setdefault(ym, r2(r["Mediana"]))
        out[k] = {ref: sorted(v.items()) for ref, v in por_ref.items()}
    return out


def focus_agora(ultima):
    """Todos os indicadores anuais na última pesquisa e 4 semanas antes."""
    d4 = (date.fromisoformat(ultima) - timedelta(days=28)).isoformat()
    cols = "Indicador,IndicadorDetalhe,Data,DataReferencia,Mediana,Minimo,Maximo,numeroRespondentes"
    agora = odata("ExpectativasMercadoAnuais", f"Data eq '{ultima}' and baseCalculo eq 0", cols)
    antes = odata("ExpectativasMercadoAnuais",
                  f"Data ge '{d4}' and Data le '{ultima}' and baseCalculo eq 0", cols)
    ant = {}
    for r in sorted(antes, key=lambda r: r["Data"]):  # primeira pesquisa a partir de d4
        ant.setdefault((r["Indicador"], r["IndicadorDetalhe"], r["DataReferencia"]), r)
    tab = defaultdict(dict)
    for r in agora:
        nome = r["Indicador"] + (f" — {r['IndicadorDetalhe']}" if r["IndicadorDetalhe"] else "")
        a = ant.get((r["Indicador"], r["IndicadorDetalhe"], r["DataReferencia"]))
        tab[nome][r["DataReferencia"]] = [r2(r["Mediana"]), r2(a["Mediana"]) if a else None,
                                          r2(r["Minimo"]), r2(r["Maximo"]), r["numeroRespondentes"]]
    data_antes = min((r["Data"] for r in antes), default=None)
    return {"data": ultima, "data_antes": data_antes, "tabela": dict(sorted(tab.items()))}


def focus_copom(ano_ini):
    linhas = odata("ExpectativasMercadoSelic", f"baseCalculo eq 0 and Data ge '{ano_ini - 1}-01-01'",
                   "Data,Reuniao,Mediana,Minimo,Maximo")
    print(f"  Selic por reunião: {len(linhas)} linhas")
    por = defaultdict(dict)
    for r in sorted(linhas, key=lambda r: r["Data"]):
        reu = r["Reuniao"]
        if int(reu.split("/")[1]) < ano_ini:
            continue
        d = date.fromisoformat(r["Data"])
        por[reu][d.isocalendar()[:2]] = [r["Data"], r2(r["Mediana"], 3), r2(r["Minimo"], 3), r2(r["Maximo"], 3)]
    out = {}
    for reu, sem in por.items():
        s = [v for _, v in sorted(sem.items())]
        out[reu] = {"serie": s[-40:], "ultima": s[-1][0]}
    return out


# ------------------------------------------------------------------ PTAX
def ptax_dezembros():
    """Dólar realizado no critério do Focus:
       até 2020 -> PTAX de venda do último dia útil do ano;
       de 2021 em diante -> média da PTAX de venda de dezembro."""
    out, atual = {}, None
    for y in range(2000, ANO + 1):
        url = (f"{OLINDA}/PTAX/versao/v1/odata/CotacaoDolarPeriodo(dataInicial=@i,dataFinalCotacao=@f)"
               f"?@i='12-01-{y}'&@f='12-31-{y}'&$select=cotacaoVenda,dataHoraCotacao&$format=json")
        v = get(url).json()["value"]
        if not v:
            continue
        v.sort(key=lambda r: r["dataHoraCotacao"])
        if y == ANO:
            atual = {"media_dez": r2(sum(r["cotacaoVenda"] for r in v) / len(v)),
                     "ultima": r2(v[-1]["cotacaoVenda"]), "data": v[-1]["dataHoraCotacao"][:10],
                     "dias": len(v)}
            continue
        out[str(y)] = r2(v[-1]["cotacaoVenda"]) if y <= 2020 else r2(sum(r["cotacaoVenda"] for r in v) / len(v))
    return out, atual


# ------------------------------------------------------------------ SGS
def sgs(codigo, ini=None, fim=None):
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json"
    if ini:
        url += f"&dataInicial={ini}&dataFinal={fim}"
    return get(url, tentativas=3, timeout=90).json()


def sgs_realizados():
    real, extra = {}, {}
    # IPCA: soma composta dos meses de cada ano
    ipca = sgs(433, "01/01/2000", HOJE.strftime("%d/%m/%Y"))
    por = defaultdict(list)
    for r in ipca:
        d, m, y = r["data"].split("/")
        por[int(y)].append((int(m), float(r["valor"])))
    real["IPCA"] = {}
    for y, L in por.items():
        acum = 1.0
        for _, v in L:
            acum *= 1 + v / 100
        if len(L) == 12:
            real["IPCA"][str(y)] = round((acum - 1) * 100, 2)
        elif y == ANO:
            extra["ipca_ano"] = {"ate_mes": max(m for m, _ in L), "acum": round((acum - 1) * 100, 2)}
    # IPCA 12 meses (para o ano em andamento)
    ult = ipca[-12:]
    acum = 1.0
    for r in ult:
        acum *= 1 + float(r["valor"]) / 100
    extra["ipca_12m"] = {"ate": ult[-1]["data"], "valor": round((acum - 1) * 100, 2)}

    # Selic meta diária: a SGS só aceita janelas de até 10 anos em séries diárias
    selic = []
    for y0 in range(2000, ANO + 1, 10):
        y1 = min(y0 + 9, ANO)
        selic += sgs(432, f"01/01/{y0}", f"31/12/{y1}")
    pts = sorted((datetime.strptime(r["data"], "%d/%m/%Y").date(), float(r["valor"])) for r in selic)
    real["Selic"] = {}
    for y in range(2000, ANO):
        v = [x for d, x in pts if d.year == y]
        if v:
            real["Selic"][str(y)] = v[-1]
    # mudanças da meta (para conferir as reuniões do Copom)
    mud, ant = [], None
    for d, v in pts:
        if v != ant:
            mud.append([d.isoformat(), v])
            ant = v
    extra["selic_mudancas"] = mud
    extra["selic_hoje"] = {"data": pts[-1][0].isoformat(), "valor": pts[-1][1]}

    pib = sgs(7326)
    real["PIB"] = {r["data"][-4:]: round(float(r["valor"]), 2) for r in pib}
    return real, extra


def selic_em(mudancas, dia):
    v = None
    for d, x in mudancas:
        if d <= dia:
            v = x
        else:
            break
    return v


# ------------------------------------------------------------------ principal
def main():
    antigo = {}
    arq = PASTA / "dados.json"
    if arq.exists():
        antigo = json.loads(arq.read_text(encoding="utf-8"))
    fontes = dict(antigo.get("fontes_ok", {}))
    hoje = HOJE.isoformat()

    print("Focus…")
    mensal, semanal, incerteza, ultima = focus_anual()
    top5 = focus_top5()
    agora = focus_agora(ultima)
    copom = focus_copom(2019)
    fontes["focus"] = hoje

    print("PTAX…")
    try:
        cambio_real, cambio_atual = ptax_dezembros()
        fontes["ptax"] = hoje
    except Exception as e:  # noqa: BLE001
        print("  PTAX falhou:", e)
        cambio_real = antigo.get("real", {}).get("Cambio", {})
        cambio_atual = antigo.get("cambio_atual")

    print("SGS…")
    try:
        real, extra = sgs_realizados()
        real_fonte = {"IPCA": "SGS 433", "Selic": "SGS 432", "PIB": "SGS 7326"}
        fontes["sgs"] = hoje
    except Exception as e:  # noqa: BLE001
        print("  SGS falhou, usando dados anteriores:", e)
        if antigo.get("real_fonte", {}).get("IPCA", "").startswith("SGS"):
            real = {k: antigo["real"][k] for k in ("IPCA", "Selic", "PIB")}
            real_fonte = {k: antigo["real_fonte"][k] for k in real}
            extra = antigo.get("extra", {})
        else:
            real = {k: {str(y): v for y, v in d.items()} for k, d in RESERVA_REAL.items()}
            real_fonte = {k: "reserva" for k in real}
            extra = {}
    real["Cambio"] = cambio_real
    real_fonte["Cambio"] = "PTAX"

    # decisão de cada reunião do Copom (meta da Selic poucos dias depois da última pesquisa)
    mud = extra.get("selic_mudancas")
    for reu, c in copom.items():
        c["decisao"] = None
        if mud:
            fim = date.fromisoformat(c["ultima"])
            if (HOJE - fim).days >= 7:
                c["decisao"] = selic_em(mud, (fim + timedelta(days=6)).isoformat())

    dados = {
        "gerado_em": hoje,
        "ultima_pesquisa": ultima,
        "ind": {k: {x: v for x, v in c.items() if x != "focus"} | {"focus": c["focus"]} for k, c in IND.items()},
        "meta": {str(y): list(v) for y, v in META.items()},
        "real": real,
        "real_fonte": real_fonte,
        "mensal": mensal,
        "semanal": semanal,
        "incerteza": incerteza,
        "top5": top5,
        "agora": agora,
        "copom": copom,
        "cambio_atual": cambio_atual,
        "extra": {k: v for k, v in extra.items() if k != "selic_mudancas"} | (
            {"selic_mudancas": mud[-60:]} if mud else {}),
        "fontes_ok": fontes,
    }
    txt = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
    arq.write_text(txt, encoding="utf-8")
    (PASTA / "dados.js").write_text("window.DADOS=" + txt + ";\n", encoding="utf-8")

    # CSV: previsão em 3 momentos × realizado
    with open(PASTA / "previsao_x_realizado.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["indicador", "ano", "previsao_jan_ano_anterior", "previsao_jan_do_ano",
                    "previsao_jul_do_ano", "realizado", "erro_jan_do_ano"])
        for k in IND:
            for ref in sorted(mensal[k]):
                M = dict((m[0], m[1]) for m in mensal[k][ref])
                y = int(ref)
                a, b, c = M.get(f"{y-1}-01"), M.get(f"{y}-01"), M.get(f"{y}-07")
                rv = real.get(k, {}).get(ref)
                if b is None:
                    continue
                err = round(rv - b, 4) if rv is not None else None
                w.writerow([IND[k]["nome"], y] + [str(x).replace(".", ",") if x is not None else ""
                                                  for x in (a, b, c, rv, err)])
    print(f"OK — {len(txt)/1024:.0f} KB, última pesquisa {ultima}")


if __name__ == "__main__":
    main()
