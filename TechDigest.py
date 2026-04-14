#!/usr/bin/env python3
"""
Daily News Digest — Fernanda
Busca RSS feeds de tech, design, IA e mercado de trabalho
e salva um HTML local para abrir no browser.

Dependências:
    pip install feedparser

Uso:
    python3 news_digest.py

Coloque o arquivo Brasilero2018Free.otf na mesma pasta do script.

Agendar com cron (todo dia às 8h):
    0 8 * * * /usr/bin/python3 /caminho/para/news_digest.py
"""

import feedparser
import html
import re
import base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import urlopen, Request

# ─────────────────────────────────────────────
# CONFIGURAÇÃO
# ─────────────────────────────────────────────

OUTPUT_DIR   = Path.home() / "news_digest"
HORAS_ATRAS  = 24
MAX_POR_FEED = 5

# Fonte Brasilero — coloque o .otf na mesma pasta do script
FONT_PATH = Path(__file__).parent / "Brasilero2018Free.otf"

# ─────────────────────────────────────────────
# FEEDS RSS
# ─────────────────────────────────────────────

FEEDS = [
    # ── Tech & IA ────────────────────────────
    {"nome": "The Verge",              "url": "https://www.theverge.com/rss/index.xml",          "categoria": "Tech & IA"},
    {"nome": "TechCrunch",             "url": "https://techcrunch.com/feed/",                     "categoria": "Tech & IA"},
    {"nome": "Wired",                  "url": "https://www.wired.com/feed/rss",                   "categoria": "Tech & IA"},
    {"nome": "MIT Technology Review",  "url": "https://www.technologyreview.com/feed/",           "categoria": "Tech & IA"},
    {"nome": "Ars Technica",           "url": "https://feeds.arstechnica.com/arstechnica/index",  "categoria": "Tech & IA"},
    # ── Design & Produto ─────────────────────
    {"nome": "Fast Company Design",    "url": "https://www.fastcompany.com/co-design/rss",        "categoria": "Design & Produto"},
    {"nome": "UX Collective",          "url": "https://uxdesign.cc/feed",                         "categoria": "Design & Produto"},
    {"nome": "Nielsen Norman Group",   "url": "https://www.nngroup.com/feed/rss/",                "categoria": "Design & Produto"},
    # ── Mercado de Trabalho ──────────────────
    {"nome": "The Pragmatic Engineer", "url": "https://newsletter.pragmaticengineer.com/feed",    "categoria": "Mercado de Trabalho"},
    {"nome": "Hacker News",            "url": "https://hnrss.org/frontpage",                      "categoria": "Mercado de Trabalho"},
    # ── Crítica & Sociedade ──────────────────
    {"nome": "Blood in the Machine",   "url": "https://www.bloodinthemachine.com/feed",           "categoria": "Crítica & Sociedade"},
    {"nome": "One Useful Thing",       "url": "https://www.oneusefulthing.org/feed",              "categoria": "Crítica & Sociedade"},
    # ── Brasil ───────────────────────────────
    {"nome": "Canaltech",              "url": "https://canaltech.com.br/rss/",                    "categoria": "Brasil"},
    {"nome": "Olhar Digital",          "url": "https://olhardigital.com.br/feed/",                "categoria": "Brasil"},
    {"nome": "Distrito Blog",          "url": "https://www.distrito.me/conteudo/blog/feed/",      "categoria": "Brasil"},
]

KEYWORDS = [
    # IA & tech
    "AI", "artificial intelligence", "inteligência artificial",
    "machine learning", "LLM", "GPT", "large language model",
    "OpenAI", "Anthropic", "Google", "Meta", "Microsoft", "Apple",
    "automation", "automação",
    # Design
    "design", "UX", "UX design", "UX research", "user experience",
    "user experience research", "user research", "ai design",
    "digital product design", "product design", "design system",
    # Desenvolvimento
    "software development", "python", "software engineering",
    "developer", "coding", "programming",
    # Mercado
    "layoff", "layoffs", "demiss", "job cuts", "fired", "workforce",
    "tech", "technology", "tecnologia", "startup",
    "career", "carreira", "mercado de trabalho", "future of work",
    # Dados
    "data", "dados", "data science", "analytics",
]

# ─────────────────────────────────────────────
# FUNÇÕES
# ─────────────────────────────────────────────

def load_font_b64():
    if FONT_PATH.exists():
        return base64.b64encode(FONT_PATH.read_bytes()).decode()
    return None


def is_recent(entry):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=HORAS_ATRAS)
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            try:
                dt = datetime(*t[:6], tzinfo=timezone.utc)
                return dt >= cutoff
            except Exception:
                pass
    return True


def is_relevant(entry):
    text = " ".join([
        getattr(entry, "title", ""),
        getattr(entry, "summary", ""),
        getattr(entry, "description", ""),
    ]).lower()
    return any(kw.lower() in text for kw in KEYWORDS)


def clean_html(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract_image(entry):
    """Tenta extrair a imagem do artigo a partir do feed."""
    # 1. media:content
    for media in getattr(entry, "media_content", []):
        url = media.get("url", "")
        if url and any(url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
            return url

    # 2. media:thumbnail
    for media in getattr(entry, "media_thumbnail", []):
        url = media.get("url", "")
        if url:
            return url

    # 3. enclosures
    for enc in getattr(entry, "enclosures", []):
        if "image" in enc.get("type", ""):
            return enc.get("href", "")

    # 4. primeira <img> no HTML do resumo/conteúdo
    raw = ""
    content = getattr(entry, "content", [])
    if content:
        raw = content[0].get("value", "")
    if not raw:
        raw = getattr(entry, "summary", "") or getattr(entry, "description", "")

    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw)
    if match:
        url = match.group(1)
        if url.startswith("http"):
            return url

    return None


def fetch_feed(feed_info):
    artigos = []
    try:
        req = Request(feed_info["url"], headers={"User-Agent": "Mozilla/5.0 (NewsDigest/1.0)"})
        with urlopen(req, timeout=10) as r:
            content = r.read()
        parsed = feedparser.parse(content)
        for entry in parsed.entries[:MAX_POR_FEED * 3]:
            if not is_recent(entry):
                continue
            if not is_relevant(entry):
                continue
            artigos.append({
                "fonte":     feed_info["nome"],
                "categoria": feed_info["categoria"],
                "titulo":    clean_html(getattr(entry, "title", "(sem título)")),
                "link":      getattr(entry, "link", ""),
                "resumo":    clean_html(getattr(entry, "summary", getattr(entry, "description", "")))[:280],
                "imagem":    extract_image(entry),
            })
            if len(artigos) >= MAX_POR_FEED:
                break
    except Exception as e:
        print(f"  ⚠️  {feed_info['nome']}: {e}")
    return artigos


def gerar_html(artigos, data_str, font_b64=None):
    por_categoria = {}
    for a in artigos:
        por_categoria.setdefault(a["categoria"], []).append(a)

    font_face = ""
    titulo_font = "-apple-system, sans-serif"
    if font_b64:
        font_face = f"@font-face {{ font-family: 'Brasilero'; src: url('data:font/otf;base64,{font_b64}') format('opentype'); }}"
        titulo_font = "'Brasilero', sans-serif"

    secoes = ""
    for cat, items in por_categoria.items():
        secoes += f'<section class="cat"><div class="cat-header"><h2>{cat}</h2><span class="count">{len(items)}</span></div><ul>'
        for a in items:
            img_html = ""
            if a["imagem"]:
                img_html = f'<img class="thumb" src="{a["imagem"]}" alt="" loading="lazy" onerror="this.style.display=\'none\'">'

            resumo_html = f'<p class="resumo">{a["resumo"]}…</p>' if a["resumo"] else ""

            secoes += f"""
      <li>
        {img_html}
        <div class="item-body">
          <span class="fonte">{a['fonte']}</span>
          <a href="{a['link']}" target="_blank" rel="noopener">{a['titulo']}</a>
          {resumo_html}
        </div>
      </li>"""
        secoes += "</ul></section>"

    total = len(artigos)
    n_cat = len(por_categoria)
    hora  = datetime.now().strftime("%H:%M")

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Digest · {data_str}</title>
<style>
  {font_face}
  :root {{
    --bg:      #0d0d0d;
    --surface: #161616;
    --border:  #252525;
    --accent:  #FF2D78;
    --text:    #e2e2e2;
    --muted:   #555;
    --link:    #7eb8f7;
  }}
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 14px;
    line-height: 1.6;
    padding-bottom: 80px;
  }}
  header {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 20px 28px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    position: sticky;
    top: 0;
    z-index: 10;
  }}
  header h1 {{
    font-family: {titulo_font};
    font-size: 24px;
    font-weight: normal;
    letter-spacing: .5px;
  }}
  header h1 em {{ color: var(--accent); font-style: normal; }}
  header p {{ font-size: 11px; color: var(--muted); margin-top: 4px; }}
  .stats {{ display: flex; gap: 20px; }}
  .stat {{ text-align: right; font-size: 11px; color: var(--muted); }}
  .stat strong {{ display: block; font-size: 19px; font-weight: 600; color: var(--text); line-height: 1.1; }}
  main {{ max-width: 900px; margin: 0 auto; padding: 0 24px; }}
  .cat {{ margin-top: 36px; }}
  .cat-header {{
    display: flex;
    align-items: center;
    gap: 8px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 2px;
  }}
  .cat-header h2 {{
    font-family: {titulo_font};
    font-size: 13px;
    font-weight: normal;
    text-transform: uppercase;
    letter-spacing: 1.8px;
    color: var(--muted);
  }}
  .count {{
    background: var(--border);
    color: var(--muted);
    border-radius: 9px;
    padding: 1px 7px;
    font-size: 10px;
  }}
  ul {{ list-style: none; }}
  li {{
    display: flex;
    gap: 14px;
    padding: 14px 0;
    border-bottom: 1px solid #1e1e1e;
    align-items: flex-start;
  }}
  li:last-child {{ border-bottom: none; }}
  .thumb {{
    width: 80px;
    height: 56px;
    object-fit: cover;
    border-radius: 5px;
    flex-shrink: 0;
    background: var(--border);
  }}
  .item-body {{ flex: 1; min-width: 0; }}
  .fonte {{
    display: inline-block;
    font-size: 9px;
    text-transform: uppercase;
    letter-spacing: .8px;
    color: var(--muted);
    background: var(--border);
    border-radius: 3px;
    padding: 2px 5px;
    margin-bottom: 5px;
  }}
  a {{
    color: var(--link);
    text-decoration: none;
    font-weight: 500;
    display: block;
    font-size: 13px;
    line-height: 1.4;
  }}
  a:hover {{ color: #a8d0fa; text-decoration: underline; }}
  .resumo {{ color: var(--muted); font-size: 12px; margin-top: 5px; line-height: 1.5; }}
  footer {{ text-align: center; padding: 36px 0 0; color: #333; font-size: 11px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>News Digest <em>·</em> {data_str}</h1>
    <p>tech · design · ia · mercado de trabalho</p>
  </div>
  <div class="stats">
    <div class="stat"><strong>{total}</strong>artigos</div>
    <div class="stat"><strong>{n_cat}</strong>categorias</div>
    <div class="stat"><strong>{len(FEEDS)}</strong>fontes</div>
  </div>
</header>
<main>
{secoes}
<footer>gerado às {hora} · últimas {HORAS_ATRAS}h · {len(FEEDS)} fontes</footer>
</main>
</body>
</html>"""


def main():
    print(f"\n── News Digest · {datetime.now().strftime('%d/%m/%Y %H:%M')} ──\n")

    font_b64 = load_font_b64()
    if font_b64:
        print("✓ Fonte Brasilero carregada\n")
    else:
        print(f"⚠️  Fonte não encontrada em {FONT_PATH} — usando fonte padrão\n")

    todos = []
    for feed in FEEDS:
        print(f"  {feed['nome']} …", end=" ", flush=True)
        artigos = fetch_feed(feed)
        print(len(artigos))
        todos.extend(artigos)

    n_com_imagem = sum(1 for a in todos if a.get("imagem"))
    print(f"\n✓ {len(todos)} artigos · {n_com_imagem} com imagem · últimas {HORAS_ATRAS}h\n")

    if not todos:
        print("Nenhum artigo encontrado.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    data_str = datetime.now().strftime("%-d de %B de %Y")
    slug     = datetime.now().strftime("%Y-%m-%d")
    content  = gerar_html(todos, data_str, font_b64)

    (OUTPUT_DIR / f"{slug}.html").write_text(content, encoding="utf-8")
    hoje = OUTPUT_DIR / "hoje.html"
    hoje.write_text(content, encoding="utf-8")

    print(f"✓ Salvo em {hoje}")
    print(f"  Abra com: open {hoje}\n")


if __name__ == "__main__":
    main()
