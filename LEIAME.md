# Monitor de preços do Mercado Livre

Acompanha o preço de produtos do Mercado Livre, guarda o histórico e avisa com uma notificação do Windows quando o preço cai ou chega ao valor que você quer. Usa só Python (já instalado), sem nenhuma biblioteca extra.

## 1. Credenciais da API (uma vez só)

O Mercado Livre exige um token para consultar preços, e o token só sai para uma aplicação **aprovada** no DevCenter. Os detalhes de como preencher o pedido estão em `PROGRESSO.md`. Em resumo:

1. Entre em https://developers.mercadolivre.com.br/devcenter com sua conta do Mercado Livre e clique em **Criar nova aplicação**.
2. Preencha o formulário. São obrigatórios um **link https público de demonstração** (ex.: o repositório no GitHub) e uma URI de redirect https. Marque o fluxo **Client Credentials** e deixe as permissões só como leitura.
3. Aceite os termos, resolva o reCAPTCHA e clique em **Solicitar validação**. O Mercado Livre analisa e responde por e-mail.
4. Depois de aprovada, copie o **Client ID** e a **Secret Key** da aplicação.
5. Copie `config.exemplo.json` para `config.json` (se ainda não existir) e cole os dois lá. O `config.json` não vai para o GitHub.

```json
{
  "client_id": "1234567890123456",
  "client_secret": "abcDEF...",
  "queda_minima_pct": 5,
  "notificar_windows": true,
  "pasta_dados": ""
}
```

> Esta pasta fica no Google Drive, então o `config.json` é sincronizado. Se preferir não deixar a chave lá, deixe os campos vazios e defina as variáveis de ambiente `ML_CLIENT_ID` e `ML_CLIENT_SECRET` no Windows.

## 2. Produtos

Abra `produtos.csv` (no Excel ou no Bloco de Notas) e coloque um produto por linha:

```
link;apelido;preco_alvo
https://produto.mercadolivre.com.br/MLB-1234567890-fone-bluetooth-_JM;Fone;150,00
https://www.mercadolivre.com.br/apple-iphone-15/p/MLB1027172677;iPhone;
```

- **link**: o endereço do anúncio ou da página do produto (as que têm `/p/MLB...`). Também aceita só o código, como `MLB1234567890`.
- **apelido** (opcional): nome curto para aparecer nos avisos.
- **preco_alvo** (opcional): avisa quando o preço chegar a esse valor ou ficar abaixo dele.

Links de página de produto (`/p/`) acompanham o preço da oferta principal, a que aparece em destaque. Links de anúncio acompanham aquele vendedor específico.

## 3. Uso

Abra o PowerShell nesta pasta e rode:

| Comando | O que faz |
|---|---|
| `py monitor.py` | verifica os preços agora |
| `py monitor.py listar` | resumo: preço atual, menor, maior |
| `py monitor.py historico fone` | todas as leituras de um produto |
| `py monitor.py testar-alerta` | mostra uma notificação de teste |

## Quando ele avisa

- O preço chegou ao **preco_alvo** (avisa uma vez, quando cruza o valor).
- O preço caiu **queda_minima_pct**% ou mais desde a última leitura (padrão: 5%).

Clicar na notificação abre o produto no navegador.

## 4. Rodar sozinho

```powershell
.\agendar.ps1            # a cada 3 horas
.\agendar.ps1 -Horas 6   # outro intervalo
.\agendar.ps1 -Remover   # parar
```

## Onde ficam os dados

Em `C:\Users\<você>\MonitorPrecosML\`, fora do Google Drive, porque a sincronização pode corromper o banco:

- `precos.db`: histórico (SQLite)
- `monitor.log`: registro de cada execução e de cada alerta
- `token.json`: token temporário da API (renovado sozinho a cada 6 horas)

Para usar outra pasta, preencha `pasta_dados` em `config.json`.
