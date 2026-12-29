#!/usr/bin/env python3
"""cutrhythm: mede o ritmo de edição de um vídeo. Cortes, fala e texto na tela, em números.

  cutrhythm video.mp4                      mede um vídeo
  cutrhythm --comparar referencias/ meus/  mediana de duas pastas, lado a lado

Precisa do ffmpeg. A fala vem de uma legenda .srt com o mesmo nome do vídeo (qualquer Whisper gera). O texto na
tela precisa do RapidOCR (pip install "cutrhythm[ocr]"). Sem um deles, mede o que der e avisa.
"""
import argparse, itertools, json, os, pathlib, re, shutil, statistics, subprocess, sys, tempfile

__version__ = "0.2.0"
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
_ocr = None


def run(cmd, tempo=900):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=tempo, errors="replace")
    if r.returncode:
        raise RuntimeError(f"{cmd[0]}: {(r.stderr or '').strip().splitlines()[-1:] or r.returncode}")
    return r


def sonda(v):
    d = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,avg_frame_rate:stream_side_data=rotation:format=duration", "-of", "json", str(v)], 60).stdout)
    if not d.get("streams"):
        raise RuntimeError("não tem imagem de vídeo")
    s = d["streams"][0]
    num, den = (int(x) for x in (s.get("avg_frame_rate") or "0/1").split("/"))
    w, h = s["width"], s["height"]
    if any(abs(int(x.get("rotation", 0))) % 180 == 90 for x in s.get("side_data_list", [])):   # celular em pé
        w, h = h, w
    return {"duracao": round(float(d["format"]["duration"]), 2), "largura": w, "altura": h, "fps": round(num / den, 2) if den else 0}


def cortes(v, limiar=8.0, vezes=2.0):
    """Instantes em que a imagem troca de uma vez, com o vídeo reduzido pra 320 px.
    É corte quando o quadro muda pelo menos `limiar`% e pelo menos `vezes` vezes o que mudam os quadros até 0,11 s de cada
    lado. Gesto e câmera na mão mudam vários quadros seguidos, corte muda um só. A nota de cena do ffmpeg olha só o quadro
    anterior: depois de um quadro repetido (24 por segundo exportado em 30), qualquer movimento rápido parecia corte."""
    r = run(["ffmpeg", "-v", "error", "-nostats", "-i", str(v), "-an", "-vf", "scale=320:-2,format=rgb24,scdet=t=100,metadata=print:file=-", "-f", "null", "-"])
    q, t = [], 0.0                                    # [(instante, quanto mudou do quadro anterior, em %)]
    for linha in r.stdout.splitlines():
        if m := re.search(r"pts_time:\s*([0-9.]+)", linha):
            t = float(m[1])
        elif m := re.match(r"lavfi\.scd\.mafd=([0-9.]+)", linha):
            q.append((t, float(m[1])))
    if not q:
        raise RuntimeError("o ffmpeg não mediu os quadros (precisa da versão 4.3 ou mais nova)")
    c = []
    for i, (t, mudou) in enumerate(q):
        if mudou < limiar or q[-1][0] - t < 0.17:     # a tela preta da saída não é corte
            continue
        perto = [x for lado in (reversed(q[:i]), q[i + 1:]) for _, x in itertools.takewhile(lambda y: abs(y[0] - t) <= 0.11, lado)]
        if mudou >= vezes * max(perto, default=0) and (not c or t - c[-1] >= 0.1):
            c.append(t)
    return [round(t, 2) for t in c]


def ler_srt(p):
    segs = []
    for b in re.split(r"\n\s*\n", pathlib.Path(p).read_text(encoding="utf-8-sig", errors="replace").replace("\r", "").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", b)
        if not m:
            continue
        g = m.groups()
        seg = lambda x: int(x[0]) * 3600 + int(x[1]) * 60 + int(x[2]) + float("0." + x[3])
        segs.append((seg(g[:4]), seg(g[4:]), " ".join(b[m.end():].split())))
    return sorted(segs)


def fala(segs, dur):
    if not segs:
        return {"tem_fala": False}
    tempo, ate = 0.0, 0.0
    for i, f, _ in segs:                              # trecho em cima de trecho conta uma vez só
        tempo += max(0, f - max(i, ate))
        ate = max(ate, f)
    palavras = sum(len(t.split()) for _, _, t in segs)
    return {"tem_fala": True, "fala_comeca_s": round(segs[0][0], 2), "fala_pct": round(min(100, 100 * tempo / dur), 1) if dur else 0,
            "palavras_por_min": round(palavras / (tempo / 60)) if tempo else 0, "fala_nos_3s": " ".join(t for i, _, t in segs if i < 3)[:200]}


def tem_ocr():
    try:
        import onnxruntime, rapidocr  # noqa: E401, F401
        return True
    except ImportError:
        return False


def leitor(threads=4):
    """RapidOCR com número de threads fixo. Sem isto o onnxruntime abre uma por núcleo e gasta processador à toa."""
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR
        n = "EngineConfig.onnxruntime."
        _ocr = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", n + "intra_op_num_threads": threads, n + "inter_op_num_threads": 1})
    return _ocr


def quadros(v, dur, maximo=90):
    """Dois quadros por segundo até os 3 s, depois um por segundo. Devolve [(instante, [{texto, y, altura}])]."""
    from PIL import Image
    ler, r = leitor(), []
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        run(["ffmpeg", "-v", "error", "-y", "-i", str(v), "-t", "3", "-vf", "fps=2,scale=540:-2", str(td / "a_%04d.jpg")])
        if dur > 3:
            run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", str(v), "-vf", "fps=1,scale=540:-2", "-frames:v", str(maximo), str(td / "b_%04d.jpg")])
        for q in sorted(td.glob("*.jpg")):
            n = int(q.stem[2:]) - 1
            with Image.open(q) as im:
                alt = im.height
            caixas = []
            achou = ler(str(q))
            for caixa, texto, nota in zip(*((achou.boxes, achou.txts, achou.scores) if achou.txts else ((), (), ()))):
                if float(nota) >= 0.6 and len(texto.strip()) > 1:
                    ys = [float(p[1]) for p in caixa]
                    caixas.append({"t": texto.strip(), "y": (min(ys) + max(ys)) / 2 / alt, "h": (max(ys) - min(ys)) / alt})
            r.append((n * 0.5 if q.stem[0] == "a" else 3 + n, caixas))
    return r


def texto_na_tela(qs):
    if not qs:
        return {}
    norm = lambda s: re.sub(r"[\W_]", "", s.lower())
    cont = {}
    for _, cx in qs:
        for k in {norm(c["t"]) for c in cx}:
            cont[k] = cont.get(k, 0) + 1
    fixos = {k for k, n in cont.items() if k and len(qs) > 2 and n >= 0.6 * len(qs)}   # @ do autor, marca d'água
    ys, hs, trocas, anterior, gancho = [], [], 0, None, []
    for t, cx in qs:
        uteis = [c for c in cx if norm(c["t"]) not in fixos]
        if uteis:
            maior = max(uteis, key=lambda c: c["h"])                                   # a legenda é a maior letra do quadro
            ys.append(maior["y"])
            hs.append(maior["h"])
        if t < 3:
            gancho += [c["t"] for c in uteis if c["t"] not in gancho and len(re.findall(r"[^\W\d_]", c["t"])) >= 3]
        else:
            atual = " ".join(sorted(norm(c["t"]) for c in uteis))
            trocas += anterior is not None and atual != anterior
            anterior = atual
    y, depois = statistics.median(ys) if ys else None, sum(t >= 3 for t, _ in qs)
    return {"texto_pct": round(100 * len(ys) / len(qs), 1), "texto_posicao": None if y is None else "topo" if y < 1 / 3 else "meio" if y < 2 / 3 else "baixo",
            "texto_altura_pct": round(100 * statistics.median(hs), 1) if hs else None,
            "texto_trocas_por_10s": round(10 * trocas / (depois - 1), 1) if depois > 1 else None,
            "texto_nos_3s": " | ".join(gancho)[:200], "texto_fixo": sorted(fixos)[:5]}


def medir(v, srt=None, ocr=True, limiar=8.0):
    v = pathlib.Path(v)
    m = {"video": v.name, **sonda(v)}
    dur, c = m["duracao"], cortes(v, limiar)
    m.update(cortes=len(c), cortes_por_10s=round(10 * len(c) / dur, 2) if dur else 0, plano_medio_s=round(dur / (len(c) + 1), 2),
             primeiro_corte_s=c[0] if c else None, instantes=c)
    srt = pathlib.Path(srt) if srt else next((p for p in (v.with_suffix(".srt"), pathlib.Path(str(v) + ".srt")) if p.exists()), None)
    if srt:
        m.update(fala(ler_srt(srt), dur))
    if ocr:
        m.update(texto_na_tela(quadros(v, dur)))
    return m


def mostrar(m):
    n = lambda x: f"{x:g}".replace(".", ",")
    l = [f"## {m['video']}", f"{n(m['duracao'])} s, {m['largura']}x{m['altura']}, {n(m['fps'])} quadros por segundo",
         f"Cortes: {m['cortes']}, ou {n(m['cortes_por_10s'])} a cada 10 s. Plano médio de {n(m['plano_medio_s'])} s"
         + (f", primeiro corte em {n(m['primeiro_corte_s'])} s." if m["cortes"] else ".")]
    if m.get("tem_fala"):
        l.append(f"Fala: começa em {n(m['fala_comeca_s'])} s, ocupa {n(m['fala_pct'])}% do vídeo, {m['palavras_por_min']} palavras por minuto.\n"
                 f"  Nos 3 primeiros segundos: \"{m['fala_nos_3s']}\"")
    elif "tem_fala" in m:
        l.append("Fala: a legenda está vazia.")
    if m.get("texto_altura_pct"):
        trocas = m["texto_trocas_por_10s"]
        l.append(f"Texto na tela: em {n(m['texto_pct'])}% do tempo, no {m['texto_posicao']}, letra com {n(m['texto_altura_pct'])}% da altura"
                 + (f", troca {n(trocas)} vezes a cada 10 s" if trocas is not None else "") + (" (ritmo de legenda palavra a palavra)." if (trocas or 0) >= 8 else ".")
                 + (f"\n  Nos 3 primeiros segundos: \"{m['texto_nos_3s']}\"" if m["texto_nos_3s"] else "") + (f"\n  Fixo na tela: {', '.join(m['texto_fixo'])}" if m["texto_fixo"] else ""))
    elif "texto_pct" in m:
        l.append("Texto na tela: nenhum" + (f" além do que é fixo ({', '.join(m['texto_fixo'])})." if m["texto_fixo"] else "."))
    return "\n".join(l) + "\n"


METRICAS = [("duracao", "duração (s)"), ("cortes_por_10s", "cortes a cada 10 s"), ("plano_medio_s", "plano médio (s)"), ("primeiro_corte_s", "primeiro corte (s)"),
            ("fala_comeca_s", "fala começa (s)"), ("fala_pct", "fala (% do vídeo)"), ("palavras_por_min", "palavras por minuto"),
            ("texto_pct", "texto na tela (% do tempo)"), ("texto_altura_pct", "altura da letra (%)"), ("texto_trocas_por_10s", "trocas de texto a cada 10 s")]


def comparar(a, b, na, nb):
    def med(ms, k):
        v = [m[k] for m in ms if isinstance(m.get(k), (int, float))]
        return f"{statistics.median(v):.4g}".replace(".", ",") if v else "-"
    l = [f"Medianas: {len(a)} vídeo(s) em {na}, {len(b)} em {nb}", "", f"| | {na} | {nb} |", "|---|---|---|"]
    l += [f"| {nome} | {med(a, k)} | {med(b, k)} |" for k, nome in METRICAS]
    pos = lambda ms: statistics.mode(p) if (p := [m["texto_posicao"] for m in ms if m.get("texto_posicao")]) else "-"
    return "\n".join(l + [f"| onde fica o texto | {pos(a)} | {pos(b)} |"]) + "\n"


def videos(alvo):
    p = pathlib.Path(alvo)
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.suffix.lower() in VIDEOS)
    if not p.exists():
        raise SystemExit(f"cutrhythm: não achei {alvo}")
    return [p]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cutrhythm", description="Mede o ritmo de edição de um vídeo: cortes, fala e texto na tela.", add_help=False)
    ap.add_argument("alvos", nargs="*", metavar="video ou pasta")
    ap.add_argument("--comparar", action="store_true", help="recebe duas pastas (ou vídeos) e mostra a mediana de cada uma")
    ap.add_argument("--srt", help="legenda do vídeo, se não tiver o mesmo nome dele")
    ap.add_argument("--sem-ocr", action="store_true", help="não procura texto na tela (bem mais rápido)")
    ap.add_argument("--limiar", type=float, default=8.0, help="quanto o quadro tem que mudar pra contar como corte, de 1 a 100%% (padrão: 8)")
    ap.add_argument("--json", action="store_true", help="saída em JSON, com o instante de cada corte")
    ap.add_argument("-h", "--ajuda", "--help", action="help", help="mostra isto")
    ap.add_argument("--versao", action="version", version=__version__, help="mostra a versão")
    a = ap.parse_args(argv)
    if not a.alvos:
        ap.error("passe um vídeo ou uma pasta")
    if a.comparar and len(a.alvos) != 2:
        ap.error("--comparar pede duas pastas")
    if a.srt and (a.comparar or len(a.alvos) != 1 or pathlib.Path(a.alvos[0]).is_dir()):
        ap.error("--srt vale pra um vídeo só")
    if not 1 <= a.limiar <= 100:
        ap.error("--limiar vai de 1 a 100 (até a versão 0.1 ia de 0 a 1)")
    for prog in ("ffmpeg", "ffprobe"):
        if not shutil.which(prog):
            raise SystemExit(f"cutrhythm: falta o {prog} (https://ffmpeg.org)")
    ocr = not a.sem_ocr
    if ocr and not tem_ocr():
        ocr = False
        print('aviso: sem o RapidOCR não meço o texto na tela (pip install "cutrhythm[ocr]")', file=sys.stderr)
    grupos, falhou = [], 0
    for alvo in a.alvos:
        ms = []
        for v in videos(alvo):
            print(f"medindo {v}", file=sys.stderr, flush=True)
            try:
                ms.append(medir(v, a.srt, ocr, a.limiar))
            except (RuntimeError, KeyError, ValueError, OSError, subprocess.TimeoutExpired) as e:
                falhou += 1
                print(f"aviso: pulei {v}: {str(e)[:200]}", file=sys.stderr)
                continue
            if not a.json and not a.comparar:
                print(mostrar(ms[-1]), flush=True)
        grupos.append(ms)
    if a.json:
        print(json.dumps([m for g in grupos for m in g] if not a.comparar else dict(zip(("a", "b"), grupos)), ensure_ascii=False, indent=1))
    elif a.comparar:
        print(comparar(*grupos, *(os.path.basename(os.path.normpath(x)) for x in a.alvos)))
    return 1 if falhou or not any(grupos) else 0


if __name__ == "__main__":
    sys.exit(main())
