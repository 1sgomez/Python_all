import json
import sys
import os
from urllib.parse import urlencode, urlparse, parse_qs, urlunparse
from urllib.request import urlopen, Request

API_URL = os.getenv(
    "ARCGIS_URL",
    "https://ags.esri.co/arcgis/rest/services/DatosAbiertos/VEREDAS_2016/MapServer/0/query?where=1%3D1&outFields=*&outSR=4326&f=json",
)
PAGE_SIZE = int(os.getenv("ARCGIS_PAGE_SIZE", "2000"))
TOKEN = os.getenv("ARCGIS_TOKEN", "").strip()
OUTPUT_PATH = os.getenv("OUTPUT_PATH", "veredas_full.json")


def fetch_page(base_url: str, offset: int, limit: int) -> dict:
    parsed = urlparse(base_url)
    query = parse_qs(parsed.query)
    # forzar parámetros
    query["f"] = ["json"]
    query["outSR"] = ["4326"]
    query["returnGeometry"] = ["true"]
    query["resultOffset"] = [str(offset)]
    query["resultRecordCount"] = [str(limit)]
    if TOKEN:
        query["token"] = [TOKEN]
    url = urlunparse(parsed._replace(query=urlencode({k: v[-1] for k, v in query.items()})))

    req = Request(url, headers={"User-Agent": "python-urllib/arcgis-pager"})
    with urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return data


def download_all_features(api_url: str, page_size: int, output_path: str) -> None:
    total = 0
    offset = 0

    # Escribimos un JSON streaming con solo el arreglo features para compatibilidad con api.py
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("{")
        fh.write("\n  \"features\": [\n")
        first_written = True

        while True:
            page = fetch_page(api_url, offset, page_size)
            feats = page.get("features") or []
            if not feats:
                break

            for feat in feats:
                if not first_written:
                    fh.write(",\n")
                fh.write("    ")
                json.dump(feat, fh, ensure_ascii=False)
                first_written = False
                total += 1

            # si recibimos menos que el tamaño de página, no hay más páginas
            if len(feats) < page_size:
                break
            offset += page_size

        fh.write("\n  ]\n}")

    print(f"Descargadas {total} features en {output_path}")


def main() -> None:
    try:
        download_all_features(API_URL, PAGE_SIZE, OUTPUT_PATH)
    except Exception as e:
        print(f"Fallo la descarga: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
