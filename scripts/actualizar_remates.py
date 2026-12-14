#!/usr/bin/env python3
"""Construye un índice de remates desde publicaciones oficiales.

Conserva enlaces a los avisos y anexos originales. Si falla alguna fuente, no
reemplaza el JSON anterior por una lista vacía o incompleta.
"""
import html
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
import time
from html.parser import HTMLParser
from pathlib import Path

OUTPUT = Path("data/remates.json")
DIAN_LIST = "https://www.dian.gov.co/Transaccional/Remate-virtual-de-bienes/Paginas/Remates-disponibles.aspx"
DIAN_PORTAL = "https://rematesvirtuales.dian.gov.co/sistema-virtualizacion-remates/"
RAMA = "https://www.ramajudicial.gov.co/web/unidad-de-asistencia-legal/remates"
PROCESALES_BASE = "https://publicacionesprocesales.ramajudicial.gov.co/web/publicaciones-procesales/inicio"
PORTLET = "_co_com_avanti_efectosProcesales_PublicacionesEfectosProcesalesPortletV2_INSTANCE_BIyXQFHVaYaq_"
UA = "Mozilla/5.0 (compatible; BrokerInmobiliarioRemates/1.0; +https://brokerinmobiliario.com.co/)"


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "es-CO,es;q=0.9"})
    with urllib.request.urlopen(request, timeout=90) as response:
        raw = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, "replace")


def get_with_retries(url, attempts=3):
    """Reintenta fallos transitorios de los portales oficiales."""
    for attempt in range(attempts):
        try:
            return get(url)
        except Exception:
            if attempt + 1 == attempts:
                raise
            time.sleep(3 * (attempt + 1))


def text_of(value):
    value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def absolute(base, href):
    href = html.unescape(href or "").strip()
    return urllib.parse.urljoin(base, href) if href else ""


def dian_publication_url(number):
    """Enlaza el número exacto dentro del listado oficial DIAN."""
    return DIAN_LIST + "#:~:text=" + urllib.parse.quote(str(number), safe="")


def scrape_dian():
    page = get_with_retries(DIAN_LIST)
    numbers = list(dict.fromkeys(re.findall(r"Número\s+de\s+Remate:\s*</?[^>]*>?\s*(\d{10,})", page, re.I)))
    # SharePoint can split the label and number across tags; use a wider fallback.
    if not numbers:
        numbers = list(dict.fromkeys(re.findall(r"Número\s+de\s+Remate:\s*(?:<[^>]+>\s*)*(\d{10,})", page, re.I)))
    if not numbers:
        raise RuntimeError("La página pública de remates DIAN no devolvió números de remate")
    department_headers = list(re.finditer(r"Departamento\s*:\s*([^<]+)", page, re.I))
    image_by_number = {}
    department_by_number = {}
    for number in numbers:
        number_position = page.find(number)
        match = re.search(r"(?:src|href)=[\"']([^\"']*remate-" + re.escape(number) + r"\.(?:jpg|png|pdf)[^\"']*)", page, re.I)
        image_by_number[number] = absolute(DIAN_LIST, match.group(1)) if match else ""
        preceding = [header for header in department_headers if header.start() < number_position]
        department_by_number[number] = text_of(preceding[-1].group(1)) if preceding else ""
    return [{
        "id": "dian-" + n, "entidad": "DIAN", "tipo": "Remate DIAN",
        "numero": n, "radicado": "", "titulo": "Remate DIAN " + n,
        "resumen": "Número publicado en el listado oficial DIAN. La imagen enlazada es solo una fotografía del bien y no contiene todos sus datos. Este número puede no aparecer en el buscador de la plataforma de participación.",
        "departamento": department_by_number[n], "municipio": "", "fechaPublicacion": "", "fechaRemate": "",
        "despacho": "Dirección de Impuestos y Aduanas Nacionales (DIAN)",
        "fuente": dian_publication_url(n), "detalle": dian_publication_url(n),
        "documentos": ([{"nombre": "Fotografía del bien (no es el aviso completo)", "url": image_by_number[n]}] if image_by_number[n] else []),
        "vigencia": "Consultar en DIAN"
    } for n in numbers]


def query_url(params):
    return PROCESALES_BASE + "?" + urllib.parse.urlencode(params)


def scrape_procesales():
    # El portal permite filtrar por fecha de publicación; se consulta la ventana
    # reciente de 30 días y se recorren sus páginas para no indexar el archivo histórico.
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=30)
    params = {
        "p_p_id": "co_com_avanti_efectosProcesales_PublicacionesEfectosProcesalesPortletV2_INSTANCE_BIyXQFHVaYaq",
        "p_p_lifecycle": "0", "p_p_state": "normal", "p_p_mode": "view",
        PORTLET + "idStructure": "6098997", PORTLET + "action": "filterStructures",
        PORTLET + "fechaInicio": start.isoformat(), PORTLET + "fechaFin": today.isoformat(),
        PORTLET + "verTotales": "true", PORTLET + "delta": "50", PORTLET + "cur": "1"
    }
    items, seen = [], set()
    # Recorremos todas las páginas de la ventana de 30 días. Así el índice no
    # omite avisos recientes cuando el portal publica más de 50 en ese período.
    page_number = 1
    while True:
        params[PORTLET + "cur"] = str(page_number)
        page = ""
        for attempt in range(3):
            try:
                page = get(query_url(params))
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 + attempt * 3)
        cards = re.findall(r'<tr\b[^>]*class=["\'][^"\']*\btramites\b[^"\']*["\'][^>]*>.*?</tr>', page, re.I | re.S)
        if not cards:
            break
        card_dates = [re.search(r"Fecha de Publicación:\s*</i>\s*([^<]+)", card, re.I) for card in cards]
        parsed_dates = [text_of(m.group(1)) for m in card_dates if m]
        if parsed_dates and all(re.match(r"\d{4}-\d{2}-\d{2}$", d) and d < start.isoformat() for d in parsed_dates):
            break
        new_count = 0
        for card in cards:
            title_match = re.search(r'class=["\']efecto["\'][^>]*>.*?<a\b[^>]*title=["\']Ver\s+([^"\']+)', card, re.I | re.S)
            title = text_of(title_match.group(1)) if title_match else "Remate judicial"
            article = re.search(re.escape(PORTLET) + r"articleId=(\d+)", card, re.I)
            record_id = article.group(1) if article else title
            if record_id in seen:
                continue
            seen.add(record_id); new_count += 1
            def field(label):
                m = re.search(r"<span\b[^>]*class=[\"'][^\"']*categoria-ep[^\"']*[\"'][^>]*>\s*" + re.escape(label) + r"\s*:\s*(.*?)</span>", card, re.I | re.S)
                return text_of(m.group(1)) if m else ""
            date_match = re.search(r"Fecha de Publicación:\s*</i>\s*([^<]+)", card, re.I)
            date_pub = text_of(date_match.group(1)) if date_match else ""
            if date_pub and re.match(r"\d{4}-\d{2}-\d{2}$", date_pub) and not (start.isoformat() <= date_pub <= today.isoformat()):
                continue
            links = []
            for href, label in re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", card, re.I | re.S):
                label = text_of(label)
                url = absolute("https://publicacionesprocesales.ramajudicial.gov.co/", href)
                if url and ("/documents/" in url or ".pdf" in url.lower()):
                    links.append({"nombre": label or "Aviso o anexo oficial", "url": url})
            detail_match = re.search(r"href=[\"']([^\"']*jspPage=[^\"']*detail\.jsp[^\"']*)[\"']", card, re.I)
            detail = absolute("https://publicacionesprocesales.ramajudicial.gov.co/", detail_match.group(1)) if detail_match else query_url(params)
            # Radicado suele estar dentro del aviso PDF/SharePoint y no siempre se
            # expone como un campo estructurado en el listado.
            case_match = (re.search(r"RADICAD[OA]\s*(?:N[.º°]\s*)?([0-9][0-9.-]{6,})", title, re.I)
                          or re.search(r"\b\d{18,24}\b", title)
                          or re.search(r"\b\d{4}-\d{3,}\b", title)
                          or re.search(r"\b\d{1,6}-\d{4}\b", title))
            case_number = case_match.group(1) if case_match and case_match.lastindex else case_match.group(0) if case_match else ""
            summary_match = re.search(r"resume-ep[^>]*>(.*?)</div>", card, re.I | re.S)
            summary = text_of(summary_match.group(1)) if summary_match else ""
            items.append({
                "id": "rama-" + str(record_id), "entidad": "Rama Judicial", "tipo": "Remate judicial",
                "numero": "", "radicado": case_number, "titulo": title,
                "resumen": summary or "Aviso publicado en el portal de Publicaciones Procesales de la Rama Judicial.",
                "departamento": field("Departamento"), "municipio": field("Municipio"),
                "fechaPublicacion": date_pub, "fechaRemate": "", "despacho": field("Despacho"),
                "fuente": detail, "detalle": detail, "documentos": links,
                "vigencia": "Verificar en fuente oficial"
            })
        if new_count == 0 or len(cards) < 50:
            break
        time.sleep(1)
        page_number += 1
    if not items:
        raise RuntimeError("Publicaciones Procesales no devolvió avisos recientes")
    return items


def scrape_rama_aviso():
    page = get_with_retries(RAMA)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", page, re.I | re.S)
    items = []
    for row in rows:
        cells = [text_of(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)]
        if len(cells) < 4 or not re.search(r"\d{4}[-–]\d{3,}", cells[0]):
            continue
        links = [{"nombre": text_of(label) or "Aviso oficial (PDF)", "url": absolute(RAMA, href)}
                 for href, label in re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", row, re.I | re.S)]
        case = cells[0]
        day = re.search(r"(\d{2})-(\d{2})-(\d{4})", cells[2])
        expired = False
        if day:
            from datetime import date
            expired = date(int(day.group(3)), int(day.group(2)), int(day.group(1))) < datetime.now(timezone.utc).date()
        items.append({"id": "rama-aviso-" + re.sub(r"\W+", "-", case), "entidad": "Rama Judicial",
                      "tipo": "Remate judicial", "numero": "", "radicado": case,
                      "titulo": "Remate judicial · " + case, "resumen": " · ".join(cells[1:4]),
                      "departamento": "", "municipio": "", "fechaPublicacion": "",
                      "fechaRemate": cells[2], "despacho": "", "fuente": RAMA,
                      "detalle": RAMA, "documentos": links, "vigencia": "Fecha de remate vencida · confirmar estado" if expired else "Verificar fecha en fuente oficial"})
    return items


def main():
    errors = []
    try: dian = scrape_dian()
    except Exception as exc: errors.append("DIAN: " + str(exc)); dian = None
    try: rama = scrape_rama_aviso()
    except Exception as exc: errors.append("Rama Judicial: " + str(exc)); rama = None
    try: procesales = scrape_procesales()
    except Exception as exc: errors.append("Publicaciones Procesales: " + str(exc)); procesales = None
    if errors:
        raise RuntimeError("No se publica un índice parcial; " + " | ".join(errors))
    all_items = {item["id"]: item for group in (dian, rama, procesales) for item in group}
    data = {"actualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fuentes": {"dian": DIAN_LIST, "dianPortal": DIAN_PORTAL, "rama": RAMA,
                        "publicacionesProcesales": PROCESALES_BASE},
            "nota": "Índice informativo de publicaciones oficiales. Para la Rama Judicial incluye las publicaciones procesales de los últimos 30 días, más los avisos disponibles en la página institucional. El portal oficial conserva publicaciones adicionales e históricas. Confirma vigencia, fecha, condiciones, radicado y anexos en la fuente de cada entidad.",
            "registros": list(all_items.values())}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Guardados {len(data['registros'])} registros: DIAN {len(dian)}, Rama {len(rama)}, Publicaciones Procesales {len(procesales)}")


if __name__ == "__main__":
    main()
