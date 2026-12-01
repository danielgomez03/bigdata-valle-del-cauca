"""
Descarga puntual (no ETL) — estrato predominante POR BARRIO de Cali, para el
Informe Nivel 3. La capa dapm:pdt_est_estrato_urbano_expansion de IDESC trae
el estrato oficial de la Alcaldia predio a predio (698.600 predios). No se
carga a la BD (seria la carga mas grande del proyecto para un solo uso);
se descargan SOLO las columnas estidbar + estidestra via propertyName del
WFS (sin geometria) y se agrega aqui mismo a un JSON chico:
  { "0209": {"conteos": {"1": n, ..., "6": n}, "predominante": "4"}, ... }
donde estidbar (comuna+barrio, 4 digitos) equivale a cod_barrio =
'76001'+estidbar en la tabla barrio.

OJO GeoServer: paginar (startIndex) exige sortBy explicito en capas sin
llave primaria (leccion Memoria v17) -- se usa sortBy=estidpredi.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

BASE = "https://ws-idesc.cali.gov.co/geoserver/wfs"
CAPA = "dapm:pdt_est_estrato_urbano_expansion"
OUT = str(ROOT / "datos_raw/idesc_seguridad/estrato_por_barrio_cali.json")
PAGINA = 50_000


def pedir(offset):
    params = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeName": CAPA, "outputFormat": "application/json",
        "propertyName": "estidbar,estidestra",
        "count": PAGINA, "startIndex": offset, "sortBy": "estidpredi",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"  reintento {intento+1}/4 offset={offset}: {e}")
            time.sleep(10)
    raise RuntimeError(f"fallo offset={offset}")


def main():
    conteos = defaultdict(Counter)
    offset = 0
    total = 0
    while True:
        data = pedir(offset)
        feats = data.get("features", [])
        if not feats:
            break
        for f in feats:
            p = f["properties"]
            bar = (p.get("estidbar") or "").strip()
            est = (p.get("estidestra") or "").strip()
            if bar and est:
                conteos[bar][est] += 1
        total += len(feats)
        print(f"  offset={offset} -> {len(feats)} (acumulado {total})")
        if len(feats) < PAGINA:
            break
        offset += PAGINA

    salida = {}
    for bar, cnt in conteos.items():
        pred = cnt.most_common(1)[0][0]
        salida[bar] = {"conteos": dict(cnt), "predominante": pred,
                       "total_predios": sum(cnt.values())}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False)
    print(f"Barrios con estrato: {len(salida)} | predios procesados: {total} -> {OUT}")


if __name__ == "__main__":
    main()
