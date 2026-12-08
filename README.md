# 🔮 Bola de Cristal — o mercado acertou?

Toda semana o Banco Central pergunta a cerca de 140 bancos e consultorias quanto vão ser a inflação, os juros, o PIB e o dólar: é a pesquisa **Focus**. Este painel junta 25 anos dessas previsões e compara com o que aconteceu de verdade.

🔗 **Veja funcionando:** https://jmarcelogomesparreira-ship-it.github.io/bola-de-cristal/

![Início](prints/inicio.png)

## O que tem no painel

| Aba | O que mostra |
|---|---|
| **Início** | Previsões atuais para o ano, placar "previsão de janeiro × resultado" desde 2002 e um resumo escrito automaticamente |
| **O mercado acertou?** | Erro médio, viés e pior ano para IPCA, Selic, PIB e dólar, com previsões feitas 2 anos, 1 ano e 6 meses antes; funil de cada ano; quanto o erro cai conforme o ano se aproxima |
| **Top 5 × Mercado** | As 5 instituições que mais acertam (ranking do BC) contra a mediana do mercado |
| **Previsões de hoje** | Leque de previsões (do mais otimista ao mais pessimista) para os próximos anos, evolução semana a semana e o boletim completo com 28 indicadores |
| **Incerteza** | Termômetro de quanto os bancos discordam, mês a mês desde 2000, com os maiores picos |
| **Meta de inflação** | O mercado acredita na meta? Inflação esperada × meta e tolerância |
| **Copom** | O caminho esperado para a Selic reunião a reunião e se a última aposta acertou a decisão |
| **Jogo** | Você volta para janeiro de um ano sorteado e tenta prever melhor que o mercado |
| **Simular** | Quanto uma empresa teria errado em reais planejando reajustes e compras em dólar pelo Focus |
| **Tabela** | Tudo ano a ano, com download em CSV |

Também tem tour guiado, botão **?** em cada quadro, central de ajuda com glossário, tema escuro e modo TV.

![O mercado acertou?](prints/acertou.png)
![Top 5 × Mercado](prints/top5.png)
![Incerteza](prints/incerteza.png)
![Meta de inflação](prints/meta.png)
![Jogo](prints/jogo.png)
![Simular](prints/simular.png)

<p align="center"><img src="prints/celular.png" width="300" alt="Versão de celular"></p>

## Fontes dos dados

Tudo do **Banco Central do Brasil**, por APIs públicas e gratuitas:

| Dado | Onde | Detalhe |
|---|---|---|
| Previsões do mercado (Focus) | API Olinda — `Expectativas` v1 | `ExpectativasMercadoAnuais`, `ExpectativasMercadoTop5Anuais`, `ExpectativasMercadoSelic` |
| Dólar realizado | API Olinda — `PTAX` v1 | No critério do Focus: último dia útil do ano até 2020; média de dezembro desde 2021 |
| IPCA realizado | API SGS — série 433 | Variação mensal, acumulada no ano |
| Selic realizada | API SGS — série 432 | Meta da Selic no fim do ano e após cada reunião do Copom |
| PIB realizado | API SGS — série 7326 | Variação real anual |
| Meta de inflação | Resoluções do CMN | Centro e tolerância de cada ano |

## Como as contas são feitas

- **Previsão em cada momento:** mediana da primeira pesquisa do mês. "1 ano antes" = janeiro do próprio ano; "2 anos antes" = janeiro do ano anterior; "6 meses antes" = julho.
- **Erro** = resultado − previsão. **Erro médio** = média do erro sem sinal. **Viés** = média do erro com sinal.
- **Na mosca:** erro de até 0,5 ponto percentual (até 3% no dólar).
- **Incerteza:** desvio-padrão das respostas para o ano seguinte.

**Limites:** o BC não divulga o nome de quem respondeu (por isso a comparação é com o Top 5); o IBGE revisa o PIB depois; o critério do dólar no Focus mudou em 2021.

## Como funciona por trás

```
coletar.py  ──►  dados/dados.js  ──►  index.html
   ▲                                      │
   └── GitHub Actions (toda segunda) ─────┘  publicado no GitHub Pages
```

1. **`coletar.py`** (Python) baixa ~130 mil linhas do Focus, a PTAX e as séries da SGS, calcula as previsões em cada momento e grava `dados/dados.js`, `dados/dados.json` e `dados/previsao_x_realizado.csv`.
2. Se uma fonte estiver fora do ar, o coletor mantém os dados anteriores dela e segue.
3. **`.github/workflows/atualizar.yml`** roda o coletor toda segunda-feira, depois que sai o boletim Focus.
4. **`index.html`** é um arquivo único (HTML + CSS + JavaScript, gráficos com Chart.js na pasta `vendor/`). Funciona até abrindo com duplo clique.

---

Feito por **Marcelo Parreira** · [LinkedIn](https://www.linkedin.com/in/marcelo-jos%C3%A9-gomes-parreira-101b352ab) · parte da série de projetos com dados do Banco Central, junto com a [Lupa dos Juros](https://jmarcelogomesparreira-ship-it.github.io/lupa-dos-juros/) e o [Câmbio Doce](https://jmarcelogomesparreira-ship-it.github.io/dolar-acucar-etanol/).
