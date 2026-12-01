"""
Descarga del subconjunto Valle del Cauca del dataset abierto RUES/
Confecamaras "Personas Naturales, Personas Juridicas y Entidades Sin Animo
de Lucro" (Socrata c82u-588k, datos.gov.co), 9.354.931 filas a nivel
nacional. No hay campo de departamento/municipio -- la geografia disponible
es camara_comercio; se filtra por las 7 camaras con jurisdiccion en el
Valle del Cauca (nombres verificados exactos contra el dataset antes de
descargar: CALI, BUGA, TULUA, CARTAGO, PALMIRA, SEVILLA, BUENAVENTURA).

Paginado con $offset (861.119 filas totales, muy por encima del limite por
pagina de Socrata).
"""
from bigdata_common import ROOT  # noqa: E402
import json
import os
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/c82u-588k.json"
OUT_DIR = str(ROOT / "datos_raw/rues_empresas")
PAGE = 50000

CAMARAS = ["CALI", "BUGA", "TULUA", "CARTAGO", "PALMIRA", "SEVILLA", "BUENAVENTURA"]


def pedir(camara, offset):
    params = {
        "camara_comercio": camara,
        "$limit": PAGE,
        "$offset": offset,
        "$order": "matricula",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5: {e}")
            time.sleep(20)
    raise RuntimeError(f"fallo de descarga para camara={camara!r} offset={offset}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for camara in CAMARAS:
        out_path = f"{OUT_DIR}\\rues_{camara.replace(' ', '_')}.json"
        if os.path.exists(out_path):
            print(f"--- {camara}: ya descargado, se omite ---")
            continue
        print(f"--- {camara} ---")
        todas = []
        offset = 0
        while True:
            pagina = pedir(camara, offset)
            if not pagina:
                break
            todas.extend(pagina)
            print(f"  offset={offset}: +{len(pagina)} (acumulado {len(todas)})")
            if len(pagina) < PAGE:
                break
            offset += PAGE
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(todas, f, ensure_ascii=False)
        print(f"  TOTAL {camara}: {len(todas)} -> {out_path}")


if __name__ == "__main__":
    main()
