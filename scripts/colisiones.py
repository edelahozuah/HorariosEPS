#!/usr/bin/env python3
"""Colisiones en los horarios publicados (data/sesiones.csv).

Genera:
  data/colisiones_aulas.csv   – aula reservada a la vez para dos clases distintas (aula única, sin alternativa A/B).
  data/dobles_reservas_revisar.csv – solo las dobles reservas de aula sin explicación (sin profesorado común),
                                 omitiendo los pares en que una sesión remite a un grupo de otra titulación (→) ya listado.
  data/colisiones_grupos.csv  – en una misma hoja de horario, dos asignaturas a la vez que un mismo estudiante
                                 tendría que cursar (grande-grande, grande-pequeño del mismo grande, pequeño-pequeño igual).
Las optativas se marcan (columna `optativa`) porque la coincidencia entre optativas suele ser deliberada.
"""
import csv, itertools, collections, os, re, sys

BASE = os.path.join(os.path.dirname(__file__), "..")
S = list(csv.DictReader(open(os.path.join(BASE, "data/sesiones.csv"), encoding="utf-8")))
G = list(csv.DictReader(open(os.path.join(BASE, "data/guias.csv"), encoding="utf-8")))
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
TIPO = {(g["titulacion"], g["codigo"]): g["tipo"] for g in G}
PROFS = collections.defaultdict(set)
for g in G: PROFS[g["codigo"]] |= {p.strip() for p in g["profesores"].split(";") if p.strip()}

def h2n(h):
    a, b = h.split(":"); return int(a) * 60 + int(b)

def solapan(a, b):
    if a["dia"] != b["dia"]: return False
    # GMC: semanas distintas no coinciden; '' coincide con todo
    if a["semana"] and b["semana"] and a["semana"] != b["semana"]: return False
    return h2n(a["hora_inicio"]) < h2n(b["hora_fin"]) and h2n(b["hora_inicio"]) < h2n(a["hora_fin"])

def optativa(s):
    """Optativa para la titulación de la hoja: así figura en su guía, o la asignatura es de otro plan (mención/itinerario)."""
    if "OPT" in s["grupo"].upper() or s["titulaciones"] == "TRV": return True
    tipos = [TIPO[(t, s["codigo"])] for t in s["titulaciones"].split("/") if (t, s["codigo"]) in TIPO]
    return not tipos or all(t in ("Optativa", "Transversal") for t in tipos)

def profesores_comunes(a, b):
    return "; ".join(sorted(PROFS[a["codigo"]] & PROFS[b["codigo"]])) if a["codigo"] and b["codigo"] else ""

def grupo_real(s):
    """INFOADE/GIECAI remiten a un grupo de otra titulación (→ 2A1 (GII)): es la misma clase."""
    m = re.match(r"→\s*(\S+)", s["nota"])
    return m.group(1) if m else s["grupo"]

def rango(a, b):
    return f'{max(a["hora_inicio"], b["hora_inicio"])}-{min(a["hora_fin"], b["hora_fin"])}'

def origen(s):
    return f'{s["titulaciones"]} {s["curso"]}º{s["grupo_horario"]} S{s["semestre"]}' + (f' [{s["semana"]}]' if s["semana"] else "")

# ---------- 1. aulas ----------
por_aula = collections.defaultdict(dict)   # (aula, semestre) -> clave -> sesión (dedupe entre PDF)
for s in S:
    if not s["aulas"] or "/" in s["aulas"]:   # sin aula EPS o con alternativa A/B: no es reserva firme
        continue
    k = (s["asignatura_norm"], grupo_real(s), s["dia"], s["hora_inicio"], s["hora_fin"], s["semana"])
    d = por_aula[(s["aulas"], s["semestre"])]
    if k in d: d[k]["_origenes"].add(origen(s))
    else: s["_origenes"] = {origen(s)}; d[k] = s

aulas_out = []
for (aula, sem), d in sorted(por_aula.items()):
    ses = list(d.values())
    for a, b in itertools.combinations(ses, 2):
        if a["asignatura_norm"] == b["asignatura_norm"] or not solapan(a, b): continue
        aulas_out.append({"aula": aula, "semestre": sem, "dia": a["dia_nombre"], "franja": rango(a, b),
            "asignatura_1": a["asignatura"], "grupo_1": a["grupo"], "horario_1": f'{a["hora_inicio"]}-{a["hora_fin"]}', "origen_1": "; ".join(sorted(a["_origenes"])), "nota_1": a["nota"],
            "asignatura_2": b["asignatura"], "grupo_2": b["grupo"], "horario_2": f'{b["hora_inicio"]}-{b["hora_fin"]}', "origen_2": "; ".join(sorted(b["_origenes"])), "nota_2": b["nota"],
            "profesores_comunes": profesores_comunes(a, b),
            "valoracion": "probable docencia compartida" if profesores_comunes(a, b) and a["hora_inicio"] == b["hora_inicio"] and a["hora_fin"] == b["hora_fin"] else "revisar",
            "fichero_1": f'{a["fichero"]} p.{a["pagina"]}', "fichero_2": f'{b["fichero"]} p.{b["pagina"]}'})

# ---------- 2. hojas de horario (grupo de estudiantes) ----------
def compatibles(a, b):
    """¿Puede un mismo estudiante estar matriculado en el grupo a y en el b?"""
    ga, gb = a["grupo"].split("/")[0], b["grupo"].split("/")[0]
    ta, tb = a["tipo_grupo"], b["tipo_grupo"]
    if ta == "grande" and tb == "grande": return True            # misma hoja => mismos estudiantes
    if ta == "pequeño" and tb == "pequeño": return ga == gb
    peq, gr = (ga, gb) if ta == "pequeño" else (gb, ga)
    return peq.startswith(gr)                                      # 1A1 pertenece a 1A

hojas = collections.defaultdict(list)
for s in S:
    hojas[(s["fichero"], s["titulaciones"], s["curso"], s["semestre"], s["grupo_horario"])].append(s)
grupos_out = []
for key, ses in sorted(hojas.items()):
    vistos = set()
    for a, b in itertools.combinations(ses, 2):
        if a["asignatura_norm"] == b["asignatura_norm"] or not solapan(a, b) or not compatibles(a, b): continue
        if "TUTORÍA" in (a["nota"] + b["nota"]): continue
        k = (a["asignatura_norm"], a["grupo"], b["asignatura_norm"], b["grupo"], a["dia"], rango(a, b))
        if k in vistos: continue
        vistos.add(k)
        grupos_out.append({"titulacion": a["titulaciones"], "curso": a["curso"], "semestre": a["semestre"], "grupo_horario": a["grupo_horario"],
            "semana": a["semana"] or b["semana"], "dia": a["dia_nombre"], "franja": rango(a, b),
            "asignatura_1": a["asignatura"], "grupo_1": a["grupo"], "aula_1": a["aulas"] or a["aulas_raw"], "nota_1": a["nota"],
            "asignatura_2": b["asignatura"], "grupo_2": b["grupo"], "aula_2": b["aulas"] or b["aulas_raw"], "nota_2": b["nota"],
            "optativa": "sí" if optativa(a) or optativa(b) else "no",
            "fichero": f'{a["fichero"]} p.{a["pagina"]}'})

revisar = [f for f in aulas_out if f["valoracion"] == "revisar" and "→" not in f["nota_1"] + f["nota_2"]]
revisar.sort(key=lambda f: (f["aula"], f["semestre"], DIAS.index(f["dia"]), f["franja"]))
for nombre, filas in (("colisiones_aulas.csv", aulas_out), ("colisiones_grupos.csv", grupos_out), ("dobles_reservas_revisar.csv", revisar)):
    with open(os.path.join(BASE, "data", nombre), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()) if filas else ["vacio"]); w.writeheader(); w.writerows(filas)
    print(f"{nombre}: {len(filas)} filas", file=sys.stderr)
