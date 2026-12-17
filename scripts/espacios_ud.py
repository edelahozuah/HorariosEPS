#!/usr/bin/env python3
"""Problemas de espacios de las asignaturas de una unidad docente en el 2.º cuatrimestre.

Lee data/ud_telematica_2c.csv (local: incluye matrículas) y data/sesiones.csv; escribe salida/espacios_ud_telematica_2c.csv.
Las filas con la misma `clase` se imparten juntas: compartir aula no es problema, tenerla distinta sí.
"""
import csv, collections, re
from pathlib import Path
BASE = Path(__file__).resolve().parent.parent
leer = lambda f: list(csv.DictReader(open(BASE / "data" / f, encoding="utf-8")))
UD = leer("ud_telematica_2c.csv")
S = [s for s in leer("sesiones.csv") if s["semestre"] == "2" and not s["semana"]]
mins = lambda h: int(h[:2]) * 60 + int(h[3:])
solapan = lambda a, b: a["dia"] == b["dia"] and mins(a["hora_inicio"]) < mins(b["hora_fin"]) and mins(b["hora_inicio"]) < mins(a["hora_fin"])
aulas = lambda s: set(filter(None, s["aulas"].split("/")))

for s in S:
    m = re.match(r"→\s*(\w+)\s*\(?(\w*)", s["nota"])      # INFOADE remite al grupo de otra titulación
    s["g"], s["t"] = (m.group(1), m.group(2) or s["titulaciones"]) if m else (s["grupo"], s["titulaciones"])
    s["ud"] = [u for u in UD if s["codigo"] in u["codigo_horario"].split("|") and s["codigo"] and u["titulacion_horario"] in ("", s["t"]) and
               any(re.fullmatch(re.escape(p) + r"\d*", s["g"]) for p in u["grupo_horario"].split("|") if p)]
    if s["ud"]:
        s["clase"] = (s["ud"][0]["clase"], s["g"])
    else:
        s["clase"] = (s["codigo"] or s["asignatura_norm"], s["g"])
mias = [s for s in S if s["ud"]]
franja = lambda s: (s["dia"], s["dia_nombre"], s["hora_inicio"], s["hora_fin"])
def desc(ss):
    d = collections.defaultdict(set)
    for s in ss: d[(s["asignatura"].capitalize(), s["grupo"])].add(s["titulaciones"])
    return "; ".join(f"{a} {g} ({', '.join(sorted(t))})" for (a, g), t in sorted(d.items()))
filas = []
def nueva(tipo, f, aula, detalle):
    fila = {"tipo": tipo, "dia": f[1], "franja": f"{f[2]}-{f[3]}", "aula": aula, "detalle": detalle}
    if fila not in filas: filas.append(fila)

porclase = collections.defaultdict(list)
for s in mias: porclase[s["clase"]].append(s)
for c, ss in porclase.items():
    sin = [s for s in ss if not aulas(s)]
    for f in sorted({franja(s) for s in sin}): nueva("sin espacio", f, sin[0]["aulas_raw"] or "(vacío)", desc([s for s in sin if franja(s) == f]))
    for f in sorted({franja(s) for s in ss}):
        a = {x["aulas"]: x for x in ss if franja(x) == f}
        if len(a) > 1: nueva("misma clase, aulas distintas", f, " / ".join(sorted(a)), " || ".join(f"{k}: {desc([x for x in ss if franja(x) == f and x['aulas'] == k])}" for k in sorted(a)))
    if len({franja(s) for s in ss}) > 1:
        for f in sorted({franja(s) for s in ss}): nueva("mismo grupo, horas distintas según titulación", f, ss[0]["aulas"], desc([s for s in ss if franja(s) == f]))
for s in mias:
    for a in aulas(s):
        g = [x for x in S if a in aulas(x) and solapan(s, x)]
        # el mismo grupo en otra hoja o un subgrupo renombrado de la misma asignatura se trata arriba
        if len({x["clase"][0] for x in g}) > 1 or len({(x["asignatura_norm"], x["titulaciones"]) for x in g}) == 1 < len(g): nueva("aula coincidente", (*franja(s)[:4],), a, desc(g))
for u in UD:
    if not any(u in s["ud"] for s in mias): nueva("no figura en los horarios extraídos", ("", "", "", ""), "", f'{u["codigo"]} {u["asignatura"]} ({u["alumnos"]} alumnos)')
def contenida(f, h):   # la misma coincidencia vista desde una sesión más corta
    return f is not h and f["tipo"] == h["tipo"] == "aula coincidente" and (f["dia"], f["aula"]) == (h["dia"], h["aula"]) and \
        set(f["detalle"].split("; ")) < set(h["detalle"].split("; "))
filas = [f for f in filas if not any(contenida(f, h) for h in filas)]
filas.sort(key=lambda f: f["tipo"])
(BASE / "salida").mkdir(exist_ok=True)
with open(BASE / "salida/espacios_ud_telematica_2c.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
if __name__ == "__main__":
    for f in filas: print(" | ".join(f.values()))
