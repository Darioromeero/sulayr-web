"""Descarga pistas y remontes de Sierra Nevada desde OpenStreetMap (Overpass).

Datos © colaboradores de OpenStreetMap, licencia ODbL. Genera site/data/pistas.json
con la geometría simplificada que dibuja el 3D. Se ejecuta una vez por semana.
"""
import json, sys, time, urllib.parse, urllib.request

BBOX = "37.035,-3.43,37.12,-3.32"
Q = f"""[out:json][timeout:120];
(way["piste:type"="downhill"]({BBOX});way["aerialway"]({BBOX}););
out geom tags;"""
SERVIDORES = ["https://overpass-api.de/api/interpreter",
              "https://overpass.kumi.systems/api/interpreter"]


def bajar():
    for url in SERVIDORES:
        for intento in range(3):
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": Q}).encode(),
                                             headers={"User-Agent": "SULAYR-web/1.0 (github.com/Darioromeero/sulayr-web)"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    return json.load(r)
            except Exception as e:
                print("fallo", url, e)
                time.sleep(10 * (intento + 1))
    raise SystemExit("Overpass no responde")


def main(salida="site/data/pistas.json"):
    d = bajar()
    pistas, remontes = [], []
    for e in d.get("elements", []):
        t, g = e.get("tags", {}), e.get("geometry") or []
        if len(g) < 2:
            continue
        coords = [[round(p["lon"], 5), round(p["lat"], 5)] for p in g]
        if "aerialway" in t:
            if t["aerialway"] in ("station", "pylon", "goods", "zip_line"):
                continue
            remontes.append({"n": t.get("name", ""), "tipo": t["aerialway"], "c": coords})
        else:
            if t.get("area") == "yes":
                continue
            pistas.append({"n": t.get("piste:name") or t.get("name", ""), "dif": t.get("piste:difficulty", ""),
                           "c": coords})
    out = {"fuente": "© colaboradores de OpenStreetMap (ODbL)", "pistas": pistas, "remontes": remontes}
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"OK {len(pistas)} pistas, {len(remontes)} remontes")


if __name__ == "__main__":
    main(*sys.argv[1:])
