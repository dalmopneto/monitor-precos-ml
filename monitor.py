#!/usr/bin/env python3
"""
Monitor de preços do Mercado Livre.

Uso:
  py monitor.py                  verifica os preços de todos os produtos de produtos.csv
  py monitor.py listar           resumo de cada produto (último, menor e maior preço)
  py monitor.py historico TEXTO  todas as leituras de um produto (ID ou parte do nome)
  py monitor.py testar-alerta    mostra uma notificação de teste no Windows
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

PASTA = Path(__file__).resolve().parent
API = "https://api.mercadolibre.com"
USER_AGENT = "monitor-precos-ml/1.0"
MAX_NOTIFICACOES = 5


class ErroAPI(Exception):
    def __init__(self, status: int, corpo: str):
        super().__init__(f"HTTP {status}: {corpo[:300]}")
        self.status = status


# ---------------------------------------------------------------- configuração

def carregar_config() -> dict:
    caminho = PASTA / "config.json"
    cfg = json.loads(caminho.read_text(encoding="utf-8-sig")) if caminho.exists() else {}
    cfg["client_id"] = os.environ.get("ML_CLIENT_ID") or str(cfg.get("client_id") or "").strip()
    cfg["client_secret"] = os.environ.get("ML_CLIENT_SECRET") or str(cfg.get("client_secret") or "").strip()
    cfg["queda_minima_pct"] = float(cfg.get("queda_minima_pct", 5))
    cfg["notificar_windows"] = bool(cfg.get("notificar_windows", True))
    pasta = str(cfg.get("pasta_dados") or "").strip() or str(Path.home() / "MonitorPrecosML")
    cfg["pasta_dados"] = Path(os.path.expandvars(os.path.expanduser(pasta)))
    cfg["pasta_dados"].mkdir(parents=True, exist_ok=True)
    return cfg


def registrar_log(cfg: dict, texto: str) -> None:
    linha = f"{datetime.now().isoformat(sep=' ', timespec='seconds')}  {texto}\n"
    with (cfg["pasta_dados"] / "monitor.log").open("a", encoding="utf-8") as f:
        f.write(linha)


# ---------------------------------------------------------------- produtos.csv

RE_PRODUTO = re.compile(r"/p/(MLB\d+)", re.IGNORECASE)
RE_ITEM = re.compile(r"\bMLB-?(\d{6,})", re.IGNORECASE)


def identificar(texto: str) -> tuple[str, str] | None:
    """Devolve ("produto", "MLB123") para páginas de catálogo (/p/...) ou
    ("item", "MLB123") para anúncios. Aceita link completo ou só o código."""
    t = (texto or "").strip()
    if not t:
        return None
    m = RE_PRODUTO.search(t)
    if m:
        return ("produto", m.group(1).upper())
    consulta = urllib.parse.parse_qs(urllib.parse.urlparse(t).query)
    for chave in ("item_id", "wid"):
        for valor in consulta.get(chave, []):
            m = RE_ITEM.search(valor)
            if m:
                return ("item", "MLB" + m.group(1))
    m = RE_ITEM.search(urllib.parse.urlparse(t).path if "://" in t else t)
    if m:
        return ("item", "MLB" + m.group(1))
    return None


def ler_preco(texto: str | None) -> float | None:
    t = (texto or "").replace("R$", "").replace(" ", "").strip()
    if not t:
        return None
    if "," in t:  # formato brasileiro: 1.299,90
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def ler_produtos() -> list[dict]:
    caminho = PASTA / "produtos.csv"
    if not caminho.exists():
        raise SystemExit(f"Arquivo não encontrado: {caminho}")
    with caminho.open(encoding="utf-8-sig", newline="") as f:
        linhas = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    if not linhas:
        return []
    separador = ";" if ";" in linhas[0] else ","
    produtos, vistos = [], set()
    for linha in csv.DictReader(linhas, delimiter=separador):
        linha = {(k or "").strip().lower(): (v or "").strip() for k, v in linha.items()}
        ident = identificar(linha.get("link", ""))
        if not ident:
            print(f"  ! Não reconheci este link, pulei: {linha.get('link')}")
            continue
        if ident[1] in vistos:
            continue
        vistos.add(ident[1])
        produtos.append({
            "tipo": ident[0],
            "id": ident[1],
            "apelido": linha.get("apelido", ""),
            "preco_alvo": ler_preco(linha.get("preco_alvo")),
        })
    return produtos


# ---------------------------------------------------------------- API

def requisitar(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ErroAPI(e.code, e.read().decode("utf-8", "replace")) from None


class ClienteML:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.cache = cfg["pasta_dados"] / "token.json"
        self._token: str | None = None

    def token(self, renovar: bool = False) -> str:
        if self._token and not renovar:
            return self._token
        if not renovar and self.cache.exists():
            try:
                d = json.loads(self.cache.read_text(encoding="utf-8"))
                if d.get("client_id") == self.cfg["client_id"] and d.get("expira_em", 0) > time.time() + 300:
                    self._token = d["access_token"]
                    return self._token
            except (ValueError, KeyError):
                pass
        if not (self.cfg["client_id"] and self.cfg["client_secret"]):
            raise SystemExit("Faltam client_id e client_secret em config.json (veja LEIAME.md).")
        corpo = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": self.cfg["client_id"],
            "client_secret": self.cfg["client_secret"],
        }).encode()
        req = urllib.request.Request(API + "/oauth/token", data=corpo, headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        })
        try:
            d = requisitar(req)
        except ErroAPI as e:
            raise SystemExit(f"Não consegui obter o token do Mercado Livre ({e}). "
                             "Confira client_id e client_secret em config.json.")
        self._token = d["access_token"]
        self.cache.write_text(json.dumps({
            "client_id": self.cfg["client_id"],
            "access_token": self._token,
            "expira_em": time.time() + int(d.get("expires_in", 21600)),
        }), encoding="utf-8")
        return self._token

    def get(self, caminho: str) -> dict:
        """GET autenticado. Renova o token se expirou (401) e espera um pouco
        em caso de limite de requisições (429) ou erro temporário (5xx)."""
        renovar = False
        for tentativa in range(3):
            req = urllib.request.Request(API + caminho, headers={
                "Authorization": f"Bearer {self.token(renovar)}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            })
            try:
                return requisitar(req)
            except ErroAPI as e:
                if tentativa == 2 or e.status not in (401, 429, 500, 502, 503, 504):
                    raise
                renovar = e.status == 401
                if not renovar:
                    time.sleep(3 * (tentativa + 1))
        raise AssertionError("inalcançável")

    def consultar_item(self, item_id: str) -> dict:
        d = self.get(f"/items/{item_id}")
        preco, original = d.get("price"), d.get("original_price")
        try:  # preço com promoções aplicadas, quando disponível
            s = self.get(f"/items/{item_id}/sale_price?context=channel_marketplace")
            if s.get("amount") is not None:
                preco = s["amount"]
                original = s.get("regular_amount") or original
        except ErroAPI:
            pass
        return {"titulo": d.get("title"), "preco": preco, "preco_original": original,
                "status": d.get("status"), "link": d.get("permalink")}

    def consultar_produto(self, produto_id: str) -> dict:
        d = self.get(f"/products/{produto_id}")
        bb = d.get("buy_box_winner") or {}
        preco, original = bb.get("price"), bb.get("original_price")
        if preco is None:  # sem vencedor de buy box: pega a menor oferta ativa
            try:
                r = self.get(f"/products/{produto_id}/items")
                precos = [i["price"] for i in r.get("results", []) if i.get("price") is not None]
                preco = min(precos) if precos else None
            except ErroAPI:
                pass
        return {"titulo": d.get("name"), "preco": preco, "preco_original": original,
                "status": "active" if preco is not None else "sem_ofertas",
                "link": d.get("permalink") or f"https://www.mercadolivre.com.br/p/{produto_id}"}


# ---------------------------------------------------------------- banco

def abrir_banco(cfg: dict) -> sqlite3.Connection:
    con = sqlite3.connect(cfg["pasta_dados"] / "precos.db")
    con.execute("""CREATE TABLE IF NOT EXISTS leituras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ml_id TEXT NOT NULL,
        tipo TEXT NOT NULL,
        titulo TEXT,
        apelido TEXT,
        preco REAL,
        preco_original REAL,
        status TEXT,
        link TEXT,
        data TEXT NOT NULL)""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_leituras_ml_id ON leituras(ml_id, id)")
    return con


# ---------------------------------------------------------------- alertas

def brl(valor: float | None) -> str:
    if valor is None:
        return "—"
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def avaliar(preco, anterior, minimo, alvo, queda_pct) -> list[str]:
    """Motivos para alertar sobre uma leitura (lista vazia = sem alerta)."""
    motivos: list[str] = []
    if preco is None:
        return motivos
    if alvo is not None and preco <= alvo and (anterior is None or anterior > alvo):
        motivos.append(f"atingiu o preço alvo ({brl(alvo)})")
    if anterior and preco < anterior:
        queda = (anterior - preco) / anterior * 100
        if queda >= queda_pct:
            motivos.append(f"caiu {queda:.1f}% (era {brl(anterior)})")
    if motivos and minimo is not None and preco < minimo:
        motivos.append("menor preço já registrado")
    return motivos


APP_NOTIFICACAO = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
SCRIPT_NOTIFICACAO = r"""
$ErrorActionPreference = 'Stop'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($env:MONITOR_TOAST_XML)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:MONITOR_TOAST_APP).Show($toast)
"""


def notificar(titulo: str, texto: str, link: str | None = None) -> bool:
    """Mostra uma notificação do Windows. Clicar nela abre o link."""
    if sys.platform != "win32":
        return False
    abrir = f' activationType="protocol" launch={quoteattr(link)}' if link else ""
    xml = (f"<toast{abrir}><visual><binding template=\"ToastGeneric\">"
           f"<text>{escape(titulo)}</text><text>{escape(texto)}</text>"
           f"</binding></visual></toast>")
    env = dict(os.environ, MONITOR_TOAST_XML=xml, MONITOR_TOAST_APP=APP_NOTIFICACAO)
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SCRIPT_NOTIFICACAO],
            env=env, capture_output=True, text=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---------------------------------------------------------------- comandos

def verificar(cfg: dict) -> int:
    produtos = ler_produtos()
    if not produtos:
        print("Nenhum produto em produtos.csv. Cole os links lá e rode de novo.")
        return 0
    cliente = ClienteML(cfg)
    con = abrir_banco(cfg)
    agora = datetime.now().isoformat(sep=" ", timespec="seconds")
    alertas, erros = [], 0
    print(f"Verificando {len(produtos)} produto(s) — {agora}\n")

    for p in produtos:
        try:
            if p["tipo"] == "item":
                info = cliente.consultar_item(p["id"])
            else:
                info = cliente.consultar_produto(p["id"])
        except (ErroAPI, urllib.error.URLError, TimeoutError) as e:
            erros += 1
            print(f"  ✗ {p['id']}: {e}")
            registrar_log(cfg, f"ERRO {p['id']}: {e}")
            continue

        anterior = con.execute(
            "SELECT preco FROM leituras WHERE ml_id = ? AND preco IS NOT NULL ORDER BY id DESC LIMIT 1",
            (p["id"],)).fetchone()
        anterior = anterior[0] if anterior else None
        minimo = con.execute("SELECT MIN(preco) FROM leituras WHERE ml_id = ?", (p["id"],)).fetchone()[0]
        con.execute(
            "INSERT INTO leituras (ml_id, tipo, titulo, apelido, preco, preco_original, status, link, data)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (p["id"], p["tipo"], info["titulo"], p["apelido"], info["preco"],
             info["preco_original"], info["status"], info["link"], agora))

        nome = p["apelido"] or info["titulo"] or p["id"]
        variacao = ""
        if anterior and info["preco"] is not None and info["preco"] != anterior:
            variacao = f"  ({'+' if info['preco'] > anterior else ''}{(info['preco'] - anterior) / anterior * 100:.1f}%)"
        situacao = "" if info["status"] == "active" else f"  [{info['status']}]"
        print(f"  • {nome[:60]:<60} {brl(info['preco']):>14}{variacao}{situacao}")

        motivos = avaliar(info["preco"], anterior, minimo, p["preco_alvo"], cfg["queda_minima_pct"])
        if motivos:
            alertas.append((nome, info, motivos))

    con.commit()
    con.close()

    if alertas:
        print("\nAlertas:")
        for nome, info, motivos in alertas:
            texto = f"{brl(info['preco'])} — " + "; ".join(motivos)
            print(f"  ★ {nome}: {texto}")
            registrar_log(cfg, f"ALERTA {nome}: {texto}")
        if cfg["notificar_windows"]:
            for nome, info, motivos in alertas[:MAX_NOTIFICACOES]:
                notificar(nome[:80], f"{brl(info['preco'])} — " + "; ".join(motivos), info["link"])
            if len(alertas) > MAX_NOTIFICACOES:
                notificar("Monitor de preços",
                          f"Mais {len(alertas) - MAX_NOTIFICACOES} alerta(s). Rode: py monitor.py listar")

    registrar_log(cfg, f"Verificação: {len(produtos) - erros} ok, {erros} erro(s), {len(alertas)} alerta(s)")
    return 1 if erros == len(produtos) else 0


def listar(cfg: dict) -> int:
    con = abrir_banco(cfg)
    linhas = con.execute("""
        SELECT l.ml_id, COALESCE(NULLIF(l.apelido, ''), l.titulo, l.ml_id), l.preco, l.data, s.mn, s.mx, s.n
        FROM leituras l
        JOIN (SELECT ml_id, MAX(id) AS ult, MIN(preco) AS mn, MAX(preco) AS mx, COUNT(*) AS n
              FROM leituras GROUP BY ml_id) s ON l.id = s.ult
        ORDER BY 2""").fetchall()
    if not linhas:
        print("Ainda não há leituras. Rode: py monitor.py")
        return 0
    print(f"{'Produto':<45} {'Atual':>14} {'Menor':>14} {'Maior':>14} {'Leituras':>8}  Última")
    for ml_id, nome, preco, data, mn, mx, n in linhas:
        print(f"{nome[:45]:<45} {brl(preco):>14} {brl(mn):>14} {brl(mx):>14} {n:>8}  {data}")
    return 0


def historico(cfg: dict, termo: str) -> int:
    con = abrir_banco(cfg)
    linhas = con.execute("""
        SELECT data, preco, preco_original, status, COALESCE(NULLIF(apelido, ''), titulo), ml_id
        FROM leituras
        WHERE ml_id = ? OR titulo LIKE ? OR apelido LIKE ?
        ORDER BY ml_id, id""", (termo.upper(), f"%{termo}%", f"%{termo}%")).fetchall()
    if not linhas:
        print(f"Nada encontrado para '{termo}'.")
        return 1
    atual = None
    for data, preco, original, status, nome, ml_id in linhas:
        if ml_id != atual:
            print(f"\n{nome}  ({ml_id})")
            atual = ml_id
        extra = f"  (de {brl(original)})" if original else ""
        print(f"  {data}  {brl(preco):>14}{extra}  {status or ''}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor de preços do Mercado Livre")
    sub = parser.add_subparsers(dest="comando")
    sub.add_parser("verificar", help="verifica os preços agora (padrão)")
    sub.add_parser("listar", help="resumo dos produtos monitorados")
    h = sub.add_parser("historico", help="histórico de um produto")
    h.add_argument("termo", help="ID (MLB...) ou parte do nome")
    sub.add_parser("testar-alerta", help="mostra uma notificação de teste")
    args = parser.parse_args()

    cfg = carregar_config()
    try:
        if args.comando == "listar":
            return listar(cfg)
        if args.comando == "historico":
            return historico(cfg, args.termo)
        if args.comando == "testar-alerta":
            ok = notificar("Monitor de preços", "Teste de alerta: as notificações estão funcionando.",
                           "https://www.mercadolivre.com.br")
            print("Notificação enviada." if ok else "Não consegui mostrar a notificação.")
            return 0 if ok else 1
        return verificar(cfg)
    except SystemExit as e:
        if isinstance(e.code, str):
            registrar_log(cfg, f"ERRO {e.code}")
        raise


if __name__ == "__main__":
    sys.exit(main())
