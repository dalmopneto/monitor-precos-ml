# Monitor de preços do Mercado Livre

Ferramenta pessoal, de linha de comando, que acompanha o preço de alguns produtos do Mercado Livre e avisa quando o preço cai.

- Consulta a **API oficial do Mercado Livre** (`/items` e `/products`) poucas vezes ao dia, com autenticação OAuth `client_credentials`.
- Guarda o histórico de preços num banco **SQLite local**.
- Mostra uma **notificação do Windows** quando o preço chega ao valor desejado ou cai uma porcentagem mínima. Clicar na notificação abre o produto.
- Só lê dados públicos de produtos. Não acessa conta, pedidos, mensagens nem publicações de ninguém, e não grava nada no Mercado Livre.
- Roda localmente (Python 3, sem dependências externas), agendado pelo Agendador de Tarefas do Windows.

## Como funciona

```
produtos.csv  ──►  monitor.py  ──►  API Mercado Livre (GET /items, /products)
                       │
                       ├──►  precos.db (histórico local)
                       └──►  notificação do Windows (se o preço caiu)
```

1. Você lista os produtos em `produtos.csv` (link do anúncio ou da página do produto, apelido e preço alvo opcional).
2. A cada execução, o `monitor.py` busca o preço atual de cada produto pela API e grava no histórico.
3. Se o preço cruzou o preço alvo ou caiu mais que o limite configurado (padrão: 5%), aparece um alerta.

## Exemplo de uso

```
> py monitor.py
Verificando 2 produto(s) — 2026-12-11 16:19:53

  • Fone                                                               R$ 78,00  (-22.0%)
  • iPhone 15                                                       R$ 4.900,00  (-2.0%)

Alertas:
  ★ Fone: R$ 78,00 — atingiu o preço alvo (R$ 80,00); caiu 22.0% (era R$ 100,00); menor preço já registrado
```

```
> py monitor.py listar
Produto                                                Atual          Menor          Maior Leituras  Última
Fone                                                R$ 78,00       R$ 78,00      R$ 100,00        2  2026-12-11 16:19:53
iPhone 15                                        R$ 4.900,00    R$ 4.900,00    R$ 5.000,00        2  2026-12-11 16:19:53
```

_(Saída de um teste com respostas simuladas da API; os produtos e preços são ilustrativos.)_

## Uso da API

| Endpoint | Para quê |
|---|---|
| `POST /oauth/token` (`client_credentials`) | Token da aplicação, renovado a cada ~6 h e guardado em cache |
| `GET /items/{id}` e `/items/{id}/sale_price` | Preço de um anúncio específico |
| `GET /products/{id}` | Preço da oferta principal de um produto de catálogo |

Volume esperado: alguns produtos × poucas consultas por dia. O programa respeita `429` (espera e tenta de novo) e não faz buscas em massa.

## Instalação e configuração

Veja [LEIAME.md](LEIAME.md).

## Status

Código pronto e testado com respostas simuladas. Aguardando aprovação da aplicação no DevCenter do Mercado Livre para usar a API real.
