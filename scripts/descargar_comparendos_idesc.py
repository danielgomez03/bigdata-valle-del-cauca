"""
Descarga puntual (no ETL) de la capa WFS seguridad_justicia:ps_os_comparendos
del geoserver IDESC de la Alcaldia de Cali -- 673.772 features confirmadas con
GetFeature&count=1 el 2026-07-15. Paginada (WFS 2.0 count/startIndex) porque
una sola respuesta de ese tamano es poco confiable sobre HTTP.

No se usa en el pipeline de carga (scripts/30_...); solo deja el JSON crudo en
datos_raw/alcaldia_cali_seguridad/, mismo patron que ps_os_homicidios.json
(script 20).
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://ws-idesc.cali.gov.co/geoserver/wfs"
TYPE_NAME = "seguridad_justicia:ps_os_comparendos"
OUT = (
    str(ROOT / "datos_raw/alcaldia_cali_seguridad/ps_os_comparendos.json")
)
PAGE = 50_000


def pedir_pagina(start_index):
    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeName": TYPE_NAME,
        "outputFormat": "application/json",
        "count": PAGE,
        "startIndex": start_index,
        "sortBy": "gid",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"  reintento {intento + 1}/5 en startIndex={start_index}: {e}")
            time.sleep(5)
    raise RuntimeError(f"fallo definitivo descargando startIndex={start_index}")


def main():
    start_index = 0
    todas = []
    while True:
        data = pedir_pagina(start_index)
        feats = data.get("features", [])
        if not feats:
            break
        todas.extend(feats)
        print(f"  startIndex={start_index} -> {len(feats)} features (acumulado {len(todas)})")
        if len(feats) < PAGE:
            break
        start_index += PAGE

    print(f"\nTotal descargado: {len(todas)}")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": todas}, f, ensure_ascii=False)
    print(f"Guardado en: {OUT}")


if __name__ == "__main__":
    main()
