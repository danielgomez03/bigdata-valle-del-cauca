"""
Filtra los shapefiles nacionales MGN (Censo 2018) a Valle del Cauca (DPTO_CCDGO='76'),
reproyecta a EPSG:4326, calcula los codigos internos cod_sector/cod_seccion/cod_manzana
y guarda todo en un GeoPackage intermedio para que los scripts de carga (07, 08, 09)
no tengan que releer los shapefiles nacionales completos.

Convencion de codigos (no son el codigo DANE oficial completo, son una construccion
propia consistente entre las 5 capas, pensada para que las FK crucen sin ambiguedad):
    cod_sector  = cod_municipio(5) + CLAS_CCDGO(1) + ZU_CCDGO.zfill(3) + SETx_CCDGO.zfill(4)  -> 13 caracteres
    cod_seccion = cod_sector(13)   + SECx_CCDGO.zfill(2)                                      -> 15 caracteres
    cod_manzana = COD_DANE_A (codigo DANE oficial ya viene completo)                            -> 22 caracteres

Nota: CLAS_CCDGO 1=cabecera municipal, 2=centro poblado, 3=rural disperso. Los centros
poblados (clas=2) reinician la numeracion de SETU_CCDGO en cada centro poblado, por eso
sin ZU_CCDGO (codigo de la zona urbana/centro poblado especifico) los codigos colisionan
entre centros poblados distintos del mismo municipio. Se confirmo con datos reales: sin
ZU_CCDGO habia 471 cod_sector duplicados; con ZU_CCDGO incluido, 0.
"""
from bigdata_common import ROOT  # noqa: E402
import geopandas as gpd
import pandas as pd

MAPAS = str(ROOT / "mapas")
SALIDA = str(ROOT / "datos_procesados/censal_valle.gpkg")


def cargar_valle(ruta, columnas):
    gdf = gpd.read_file(ruta, where="DPTO_CCDGO = '76'", columns=columnas + ["geometry"])
    if gdf.crs is None or gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    return gdf


def zu(serie):
    return serie.fillna("0").astype(str).str.strip().replace("", "0").str.zfill(3)


def main():
    # --- SECTOR RURAL + SECTOR URBANO -> sector_censal ---
    rural = cargar_valle(
        f"{MAPAS}\\censo_2018_sector_rural\\MGN_ANM_SECTOR_RURAL.shp",
        ["DPTO_CCDGO", "MPIO_CDPMP", "CLAS_CCDGO", "ZU_CCDGO", "SETR_CCDGO"],
    )
    rural["cod_sector"] = (
        rural["MPIO_CDPMP"].astype(str) + rural["CLAS_CCDGO"].astype(str)
        + zu(rural["ZU_CCDGO"]) + rural["SETR_CCDGO"].astype(str).str.zfill(4)
    )
    rural = rural.rename(columns={"MPIO_CDPMP": "cod_municipio"})
    rural["tipo_sector"] = "rural"

    urbano = cargar_valle(
        f"{MAPAS}\\censo_2018_sector_urbano\\MGN_ANM_SECTOR_URBANO.shp",
        ["DPTO_CCDGO", "MPIO_CDPMP", "CLAS_CCDGO", "ZU_CCDGO", "SETU_CCDGO"],
    )
    urbano["cod_sector"] = (
        urbano["MPIO_CDPMP"].astype(str) + urbano["CLAS_CCDGO"].astype(str)
        + zu(urbano["ZU_CCDGO"]) + urbano["SETU_CCDGO"].astype(str).str.zfill(4)
    )
    urbano = urbano.rename(columns={"MPIO_CDPMP": "cod_municipio"})
    urbano["tipo_sector"] = "urbano"

    sector = pd.concat(
        [rural[["cod_sector", "cod_municipio", "tipo_sector", "geometry"]],
         urbano[["cod_sector", "cod_municipio", "tipo_sector", "geometry"]]],
        ignore_index=True,
    )
    sector = gpd.GeoDataFrame(sector, geometry="geometry", crs="EPSG:4326")
    dup = sector["cod_sector"].duplicated().sum()
    print(f"sector_censal: {len(sector)} filas, cod_sector duplicados: {dup}")
    assert dup == 0, "cod_sector no es unico, revisar formula de codigo antes de seguir"
    sector.to_file(SALIDA, layer="sector_censal", driver="GPKG")

    # --- SECCION URBANA + SECCION RURAL -> seccion_censal ---
    secc_urb = cargar_valle(
        f"{MAPAS}\\censo_2018_seccion_urbana\\MGN_ANM_SECCION_URBANA.shp",
        ["DPTO_CCDGO", "MPIO_CDPMP", "CLAS_CCDGO", "ZU_CCDGO", "SETU_CCDGO", "SECU_CCDGO"],
    )
    secc_urb["cod_sector"] = (
        secc_urb["MPIO_CDPMP"].astype(str) + secc_urb["CLAS_CCDGO"].astype(str)
        + zu(secc_urb["ZU_CCDGO"]) + secc_urb["SETU_CCDGO"].astype(str).str.zfill(4)
    )
    secc_urb["cod_seccion"] = secc_urb["cod_sector"] + secc_urb["SECU_CCDGO"].astype(str).str.zfill(2)

    secc_rur = cargar_valle(
        f"{MAPAS}\\censo_2018_seccion_rural\\MGN_ANM_SECCION_RURAL.shp",
        ["DPTO_CCDGO", "MPIO_CDPMP", "CLAS_CCDGO", "ZU_CCDGO", "SETR_CCDGO", "SECR_CCDGO"],
    )
    secc_rur["cod_sector"] = (
        secc_rur["MPIO_CDPMP"].astype(str) + secc_rur["CLAS_CCDGO"].astype(str)
        + zu(secc_rur["ZU_CCDGO"]) + secc_rur["SETR_CCDGO"].astype(str).str.zfill(4)
    )
    secc_rur["cod_seccion"] = secc_rur["cod_sector"] + secc_rur["SECR_CCDGO"].astype(str).str.zfill(2)

    seccion = pd.concat(
        [secc_urb[["cod_seccion", "cod_sector", "geometry"]],
         secc_rur[["cod_seccion", "cod_sector", "geometry"]]],
        ignore_index=True,
    )
    seccion = gpd.GeoDataFrame(seccion, geometry="geometry", crs="EPSG:4326")
    dup = seccion["cod_seccion"].duplicated().sum()
    huerfanos = (~seccion["cod_sector"].isin(sector["cod_sector"])).sum()
    print(f"seccion_censal: {len(seccion)} filas, cod_seccion duplicados: {dup}, cod_sector huerfano: {huerfanos}")
    assert dup == 0 and huerfanos == 0, "revisar formula antes de seguir"
    seccion.to_file(SALIDA, layer="seccion_censal", driver="GPKG")

    # --- MANZANA ---
    manzana = cargar_valle(
        f"{MAPAS}\\censo_2018_manzana\\MGN_ANM_MANZANA.shp",
        ["COD_DANE_A", "DPTO_CCDGO", "MPIO_CDPMP", "CLAS_CCDGO", "ZU_CCDGO", "SETU_CCDGO", "SECU_CCDGO"],
    )
    manzana["cod_sector"] = (
        manzana["MPIO_CDPMP"].astype(str) + manzana["CLAS_CCDGO"].astype(str)
        + zu(manzana["ZU_CCDGO"]) + manzana["SETU_CCDGO"].astype(str).str.zfill(4)
    )
    manzana["cod_seccion"] = manzana["cod_sector"] + manzana["SECU_CCDGO"].astype(str).str.zfill(2)
    manzana = manzana.rename(columns={"COD_DANE_A": "cod_manzana"})

    dup = manzana["cod_manzana"].duplicated().sum()
    huerfanos = (~manzana["cod_seccion"].isin(seccion["cod_seccion"])).sum()
    print(f"manzana: {len(manzana)} filas, cod_manzana duplicados: {dup}, cod_seccion huerfano: {huerfanos}")
    assert dup == 0 and huerfanos == 0, "revisar formula antes de seguir"
    manzana[["cod_manzana", "cod_seccion", "geometry"]].to_file(SALIDA, layer="manzana", driver="GPKG")

    print("\nOK -> ", SALIDA)


if __name__ == "__main__":
    main()
