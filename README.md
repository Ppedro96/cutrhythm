# cutrhythm

**Mede o ritmo de edição de um vídeo: cortes, fala e texto na tela, em números.**

"Deixa mais dinâmico" não diz o que mudar. Isto diz quantos cortes o vídeo tem a cada 10 segundos, quando sai o primeiro, quanto tempo tem gente falando e de quanto em quanto a legenda troca. Dá pra medir a sua referência, medir o seu vídeo e ver a diferença.

*English: see [README.en.md](README.en.md).*

```
$ cutrhythm RackLab-parafuso-final.mp4

## RackLab-parafuso-final.mp4
18,67 s, 1080x1920, 30 quadros por segundo
Cortes: 4, ou 2,14 a cada 10 s. Plano médio de 3,73 s, primeiro corte em 2,47 s.
Fala: começa em 0,17 s, ocupa 25% do vídeo, 167 palavras por minuto.
  Nos 3 primeiros segundos: "Montei! De primeira! E esse aqui?"
Texto na tela: em 81,8% do tempo, no meio, letra com 4,3% da altura, troca 6 vezes a cada 10 s.
  Nos 3 primeiros segundos: "Quando você monta o PC | e sobra um parafuso | FONTE | Montei! De primeira! | E esse aqui? | Veio a mais | LACRADO | MANUAL"
  Fixo na tela: 360, 66, byte360, insight, racklabbyte360tech
```

Roda na sua máquina, sem mandar o vídeo pra lugar nenhum.

## Instalar

Python 3.10 ou mais novo e o [ffmpeg](https://ffmpeg.org) 4.3 ou mais novo.

```bash
pip install "cutrhythm[ocr] @ git+https://github.com/Ppedro96/cutrhythm"
```

Sem o `[ocr]` ele mede cortes e fala, e pula o texto na tela.

## Usar

```bash
cutrhythm video.mp4                         # um vídeo, ou uma pasta
cutrhythm --comparar referencias/ meus/     # mediana de cada pasta, lado a lado
cutrhythm video.mp4 --json                  # tudo em JSON, com o instante de cada corte
cutrhythm video.mp4 --sem-ocr               # sem texto na tela, bem mais rápido
```

**A fala vem da legenda.** Deixe um `.srt` com o mesmo nome do vídeo na mesma pasta, ou passe `--srt`. Qualquer Whisper gera, por exemplo `whisper video.mp4 --language pt --output_format srt`.

A comparação sai como tabela em Markdown:

| | referencias | meus |
|---|---|---|
| cortes a cada 10 s | 5 | 1,67 |
| plano médio (s) | 1,5 | 3 |
| primeiro corte (s) | 1,5 | 3 |

## O que cada número quer dizer

- **Corte:** a imagem troca de uma vez. O quadro tem que mudar pelo menos 8% e pelo menos o dobro do que mudam os quadros logo antes e logo depois. Gesto e câmera na mão mexem em vários quadros seguidos, corte mexe em um só.
- **Plano médio:** duração do vídeo dividida pelo número de planos.
- **Fala:** soma dos trechos da legenda. Trecho em cima de trecho conta uma vez só.
- **Texto na tela:** olha 2 quadros por segundo até os 3 s, depois 1 por segundo, por até 90 s. A letra maior de cada quadro vale como legenda. O que aparece em 60% dos quadros ou mais, como o seu @, entra como fixo e fica fora da conta.

## Quanto acerta nos cortes

Rodamos em 54 vídeos curtos e longos de redes sociais, 47 minutos no total. Não temos a contagem deles feita à mão, então comparamos com os dois detectores do [PySceneDetect](https://github.com/Breakthrough/PySceneDetect):

| | achou, dos 341 cortes em que os dois concordam | marcou | nenhum dos dois marcou |
|---|---|---|---|
| 0.2.0 | 292 (86%) | 359 | 7 |
| 0.1.0 | 288 (84%) | 376 | 13 |

A diferença maior aparece em vídeo gravado a 24 quadros por segundo e exportado em 30, que fica com quadro repetido. Num deles, a 0.1.0 marcava 35 cortes e 25 eram gesto. Agora marca 24, com 4 gestos.

Quatro vídeos foram conferidos quadro a quadro: ele achou 55 de 56 cortes. São os mesmos vídeos usados pra ajustar a regra, então nos seus pode acertar menos.

O que ele ainda erra: perde troca entre duas telas escuras e transição com efeito (zoom, borrão, círculo abrindo), e às vezes conta um gesto muito brusco. Com `--limiar 5` acha um pouco mais (89%) e traz bem mais alarme falso: 55 dos 461 que marca. Se você precisa só dos cortes, o PySceneDetect é a ferramenta certa.

## Limites

- Transição lenta, como fade e dissolve, não conta como corte. Zoom e movimento dentro do plano também não.
- O texto na tela leva perto de 1 segundo por segundo de vídeo, num processador comum.
- A posição do texto é a mediana: vídeo com legenda embaixo e título em cima dá um lugar só.
- Mede ritmo. Não diz se o vídeo é bom, e copiar os números de um vídeo que deu certo não garante nada.
- Testado em Linux, com Python 3.14. No Windows e no Mac, não.

## Testar

```bash
python -m unittest -v testes/test_cutrhythm.py
```

São 16 testes. Eles fazem os vídeos de prova na hora, com corte e texto em lugar conhecido.

## De onde veio

Nasceu na [Insight 360](https://insight360.marketing), pra comparar os cortes que a gente entrega com vídeo que serve de referência. O texto na tela é lido pelo [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache 2.0). [Licença MIT](LICENSE).
