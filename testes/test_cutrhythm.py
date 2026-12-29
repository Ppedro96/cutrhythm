"""Vídeo de prova feito na hora pelo ffmpeg, com corte, fala e texto em lugar conhecido. Uso: python -m unittest -v testes/test_cutrhythm.py
A parte de texto na tela só roda com o RapidOCR instalado e uma fonte TTF (FONTE=/caminho.ttf, ou a que o fc-match achar)."""
import contextlib, io, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import cutrhythm as c

CORES = ["red", "white", "blue", "yellow", "black", "lime"]


def fonte():
    if os.environ.get("FONTE"):
        return os.environ["FONTE"]
    return subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True).stdout if shutil.which("fc-match") else ""


def faz(saida, trechos, textos=(), extra=()):
    """trechos: [(cor, segundos)]; textos: [(texto, y em fração, tamanho, de, até)]."""
    ent = [x for cor, s in trechos for x in ("-f", "lavfi", "-i", f"color={cor}:s=540x960:r=30:d={s}")]
    f = "".join(f"[{i}:v]" for i in range(len(trechos))) + f"concat=n={len(trechos)}:v=1[v0]"
    for k, (t, y, tam, de, ate) in enumerate(textos):
        f += f";[v{k}]drawtext=fontfile={fonte()}:text='{t}':fontsize={tam}:fontcolor=white:box=1:boxcolor=black:boxborderw=12:x=(w-tw)/2:y=h*{y}-th/2:enable='between(t,{de},{ate - 0.01})'[v{k + 1}]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ent, "-filter_complex", f, "-map", f"[v{len(textos)}]", "-pix_fmt", "yuv420p", *extra, str(saida)], check=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)

    def roda(self, *a):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            r = c.main([str(x) for x in a])
        return r, o.getvalue(), e.getvalue()


class Cortes(Base):
    def test_acha_cada_corte_no_instante_certo(self):
        faz(self.d / "a.mp4", [(CORES[0], 1), (CORES[1], 2), (CORES[2], 1.5), (CORES[3], 3), (CORES[4], 2.5)])
        m = c.medir(self.d / "a.mp4", ocr=False)
        self.assertEqual(m["cortes"], 4)
        for deu, certo in zip(m["instantes"], [1, 3, 4.5, 7.5]):
            self.assertAlmostEqual(deu, certo, delta=0.05)
        self.assertEqual((m["duracao"], m["cortes_por_10s"], m["plano_medio_s"], m["largura"], m["altura"], m["fps"]), (10, 4, 2, 540, 960, 30))

    def test_plano_unico_nao_tem_corte(self):
        faz(self.d / "a.mp4", [("gray", 4)])
        m = c.medir(self.d / "a.mp4", ocr=False)
        self.assertEqual((m["cortes"], m["primeiro_corte_s"], m["plano_medio_s"]), (0, None, 4))
        self.assertIn("Cortes: 0", c.mostrar(m))

    def test_quadro_repetido_nao_vira_corte(self):
        # barra branca varrendo a tela a 24 quadros por segundo, exportada em 30: 1 em cada 5 quadros é repetido
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=540x960:r=24:d=6", "-f", "lavfi", "-i", "color=white:s=200x960:r=24:d=6",
                        "-filter_complex", "[0][1]overlay=x='170+300*sin(t*9)',fps=30", "-pix_fmt", "yuv420p", str(self.d / "a.mp4")], check=True)
        self.assertEqual(c.medir(self.d / "a.mp4", ocr=False)["instantes"], [])

    def test_corte_seco_no_meio_do_movimento(self):
        # a barra anda devagar e salta de lugar aos 2 s e aos 4 s, com o mesmo fundo
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=540x960:r=30:d=6", "-f", "lavfi", "-i", "color=white:s=140x960:r=30:d=6",
                        "-filter_complex", "[0][1]overlay=x='t*20+if(between(t,1.99,3.98),220,0)'", "-pix_fmt", "yuv420p", str(self.d / "a.mp4")], check=True)
        m = c.medir(self.d / "a.mp4", ocr=False)
        self.assertEqual([round(t) for t in m["instantes"]], [2, 4])

    def test_tela_preta_da_saida_nao_e_corte(self):
        faz(self.d / "a.mp4", [("red", 2), ("blue", 2), ("black", 0.1)])
        self.assertEqual(c.medir(self.d / "a.mp4", ocr=False)["instantes"], [2])

    def test_video_gravado_de_lado_no_celular(self):
        faz(self.d / "a.mp4", [("red", 1)])
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(self.d / "a.mp4"), "-c", "copy", str(self.d / "b.mp4")], check=True)
        m = c.medir(self.d / "b.mp4", ocr=False)
        self.assertEqual((m["largura"], m["altura"]), (960, 540))


class Fala(Base):
    SRT = "\ufeff1\r\n00:00:00,500 --> 00:00:02,000\r\numa duas três\r\n\r\n2\r\n00:00:02,000 --> 00:00:03,500\r\nquatro\r\ncinco\r\n\r\n3\r\n00:00:05,000 --> 00:00:06,000\r\nseis\r\n"

    def test_numeros_da_legenda(self):
        (self.d / "a.srt").write_text(self.SRT, encoding="utf-8")
        f = c.fala(c.ler_srt(self.d / "a.srt"), 10)
        self.assertEqual(f, {"tem_fala": True, "fala_comeca_s": 0.5, "fala_pct": 40.0, "palavras_por_min": 90, "fala_nos_3s": "uma duas três quatro cinco"})

    def test_legenda_em_cima_de_legenda_conta_uma_vez(self):
        self.assertEqual(c.fala([(0, 4, "a"), (2, 5, "b"), (3, 4, "c")], 10)["fala_pct"], 50)

    def test_acha_o_srt_do_lado_do_video(self):
        faz(self.d / "a.mp4", [("red", 10)])
        self.assertNotIn("tem_fala", c.medir(self.d / "a.mp4", ocr=False))
        (self.d / "a.srt").write_text(self.SRT, encoding="utf-8")
        self.assertEqual(c.medir(self.d / "a.mp4", ocr=False)["fala_pct"], 40)
        (self.d / "a.srt").write_text("", encoding="utf-8")
        self.assertIn("legenda está vazia", c.mostrar(c.medir(self.d / "a.mp4", ocr=False)))


class Conta(unittest.TestCase):
    def cx(self, *ts):
        return [{"t": t, "y": y, "h": h} for t, y, h in ts]

    def test_marca_dagua_nao_vira_legenda(self):
        q = [(t, self.cx(("@canal", .05, .02), (f"palavra{t}", .7, .05))) for t in range(8)]
        r = c.texto_na_tela(q)
        self.assertEqual((r["texto_fixo"], r["texto_posicao"], r["texto_altura_pct"], r["texto_trocas_por_10s"]), (["canal"], "baixo", 5.0, 10.0))
        self.assertNotIn("canal", r["texto_nos_3s"])

    def test_so_marca_dagua_e_nenhum_texto(self):
        r = c.texto_na_tela([(t, self.cx(("@canal", .05, .02))) for t in range(6)])
        self.assertEqual((r["texto_pct"], r["texto_trocas_por_10s"]), (0, 0))
        self.assertIn("além do que é fixo", c.mostrar({"video": "x", "duracao": 6, "largura": 1, "altura": 1, "fps": 30, "cortes": 0, "cortes_por_10s": 0, "plano_medio_s": 6, "primeiro_corte_s": None, **r}))

    def test_video_curto_nao_inventa_troca(self):
        self.assertIsNone(c.texto_na_tela([(0, self.cx(("oi tudo", .5, .05))), (.5, [])])["texto_trocas_por_10s"])


class Linha(Base):
    def test_compara_duas_pastas_e_pula_arquivo_ruim(self):
        for g, n in (("ref", 3), ("meu", 1)):
            (self.d / g).mkdir()
            faz(self.d / g / "v.mp4", [(CORES[i], 6 / (n + 1)) for i in range(n + 1)])
        (self.d / "meu" / "quebrado.mp4").write_text("nao sou video")
        r, o, e = self.roda("--comparar", self.d / "ref", self.d / "meu", "--sem-ocr")
        self.assertEqual(r, 1)
        self.assertIn("| cortes a cada 10 s | 5 | 1,67 |", o)
        self.assertIn("pulei", e)

    def test_json(self):
        faz(self.d / "a.mp4", [("red", 1), ("blue", 1)])
        r, o, _ = self.roda(self.d / "a.mp4", "--json", "--sem-ocr")
        self.assertEqual((r, json.loads(o)[0]["cortes"]), (0, 1))

    def test_erros_de_uso(self):
        for a in ([], ["--comparar", "x"], ["--srt", "x.srt", "a", "b"], ["--limiar", "0.2", "a"]):
            with self.assertRaises(SystemExit) as s:
                self.roda(*a)
            self.assertEqual(s.exception.code, 2)
        with self.assertRaises(SystemExit):
            self.roda(self.d / "nada.mp4")


@unittest.skipUnless(c.tem_ocr() and fonte(), "sem RapidOCR ou sem fonte")
class TextoDeVerdade(Base):
    def test_le_texto_posicao_e_trocas(self):
        faz(self.d / "a.mp4", [("gray", 9)], [("CANAL TESTE", .06, 28, 0, 9), ("COMECE AQUI", .75, 60, 0, 3), ("SEGUNDA PARTE", .75, 60, 3, 5), ("OUTRA FRASE", .75, 60, 5, 7)])
        m = c.medir(self.d / "a.mp4")
        self.assertEqual((m["cortes"], m["texto_fixo"], m["texto_posicao"]), (0, ["canalteste"], "baixo"))
        self.assertIn("COMECE", m["texto_nos_3s"].upper())
        self.assertAlmostEqual(m["texto_pct"], 100 * 10 / 12, delta=1)      # 6 quadros até os 3 s + 6 depois, os 2 últimos sem legenda
        self.assertEqual(m["texto_trocas_por_10s"], 4)                       # 2 trocas em 5 intervalos


if __name__ == "__main__":
    unittest.main()
