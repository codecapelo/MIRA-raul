# Qwen4-35B-A3B como médico e revisor único, condição v6.3, 10 casos difíceis (04-12-2026)

Pedido do usuário: rodar o Qwen4-35B-A3B como médico **e** como único revisor na versão complexa (v6.3) dos casos mais difíceis, para medir a qualidade dele nesse cenário. Autorizado: ledger novo com teto de US$ 1,40, piloto em 2 casos curtos antes do resto. Script: `scripts/run_v63_qwen35.py` (não altera arquivos congelados; sobrescreve atributos em tempo de execução e usa a pasta `runs/v5/v6_qwen35`, ledger próprio, Git-ignorada).

## Condição
Igual à v6.3: mesa v6.2, correção de revisor fix3, regra do estágio final, paciente Sonnet 5.5 (assinatura), associador estrito GLM-4.5-Air, juiz binário Gemini 3.1 Pro, mesmos prompts. Diferenças: o médico é o Qwen4-35B-A3B ao vivo (não a fase GLM congelada) e os dois estágios de revisão são o mesmo modelo. Rota OpenRouter pinada na Alibaba, sem fallback; esforço de raciocínio `xhigh`, 32768 tokens, amostragem do cartão do modelo (temperature 1,0, top_p 0,95, top_k 20), igual ao braço G1. Conferido nos traces: médico e os três chamados de revisão sempre `qwen/qwen4-35b-a3b` via Alibaba.

## Escolha dos 10 casos
"Os 10 mais difíceis" = os 8 casos conhecidos já usados na comparação v6.3 (públicos 001–005; fechados 011, 017, 018, só em agregado) mais os dois públicos seguintes pela menor acurácia histórica (009 e 010). As cópias v6 de 009 e 010 foram geradas com `scripts/build_v6_cases.py` (sem custo, sem licença recuperada; não passaram por piloto v6 antes). A ordem de dificuldade vem de `results/all_runs.csv`, não de revisão médica.

## Resultado (uma execução por caso, juiz LLM, sem revisão médica)
| Caso | Desfecho | Observação |
|---|---|---|
| 001 | **falha de validação do revisor final** | JSON sem a chave de fechamento (`}` faltando); sem juiz; 40 chamadas do médico |
| 002 | aceito | |
| 003 | aceito | |
| 004 | aceito | |
| 005 | aceito | piloto |
| 009 | **falha de validação do revisor final** | JSON com `)` no lugar do fim do objeto (`...])}`) |
| 010 | **rejeitado** | acertou a região (sangramento abdominal) mas propôs tumor vascular como causa mais provável e deixou a gravidez ectópica abdominal primária como não comprovada |
| 011 (fechado) | rejeitado | só agregado |
| 017 (fechado) | aceito | só agregado; proposta de conduta rejeitada |
| 018 (fechado) | aceito | só agregado |

- Juiz binário: **6 aceitos em 8 encontros julgados** (Wilson 95%: 0,41–0,93); **2 falhas de validação em 10** (001 e 009), ambas no estágio final, `finish_reason` = stop, saída de ~2,2 mil e ~2,8 mil tokens. Pelo protocolo uma falha do revisor é falha do braço e **não foi repetida**; nenhum texto foi consertado. Os dois encontros não foram julgados e não entram no placar.
- Comparação (mesmos 8 casos da v6.3, outros revisores com médico GLM congelado): Opus/Sol/Astra/Kimi 8/8, Sonnet 6/8, Qwen 4 Max 6/8 com 2 falhas de validação. Aqui entram dois casos a mais e o médico também mudou; **não é comparação equivalente**. Nos 8 casos em comum (001–005, 011, 017, 018) o Qwen4-35B tem 6 aceitos, 1 rejeitado (011) e 1 falha de validação (001).
- Os dois casos de encontro mais longo (001 com 40 chamadas do médico e 010 com 45) foram a falha de validação e a rejeição pelo juiz; a outra falha (009) teve 13 chamadas. Com este n não dá para dizer que o tamanho do encontro explica o resultado.

## Custo e tempo
- Gasto OpenRouter do braço (ledger próprio): **US$ 0,384 de US$ 1,40** (restam US$ 1,016), 10 casos; por encontro terminal US$ 0,019–0,072 (mediana ~0,04). O guard de conta foi checado após cada caso e passou. Paciente pela assinatura: equivalente em API US$ 0,01–0,14 por caso, fora do ledger.
- Duração por encontro: 2 a 8 minutos (mediana ~4 min); o mais longo foi o 010 (479 s).

## Limites
Casos conhecidos (possível contaminação, sobretudo nos fechados), uma execução por caso, sem teste de significância, juiz LLM mede só o texto diagnóstico, dois casos (009, 010) fora do conjunto validado da v6.3, médico e revisor são o mesmo modelo (nenhum controle independente), revisão médica pendente. Não permite afirmar superioridade ou segurança clínica.

## Notas de 1 a 5 dos textos finais (04-12-2026, a pedido)
`scripts/likert_run.py` sem alteração, mesma rubrica em rascunho e mesmos juízes da comparação v6.3: juiz 1 = Gemini 3.1 Pro (OpenRouter), juiz 2 = Claude Sonnet 5.5 high (assinatura; família diferente da do autor, como no Qwen 4 Max). Só os 8 encontros terminais (001 e 009 não têm diagnóstico final). Saída em `runs/v5/v6_qwen35/likert_q35.json` (Git-ignorada, contém casos fechados). Custo: delta estável da conta US$ 0,0559 (só o juiz 1; o juiz 2 é assinatura; a primeira medição, 0,0300, foi feita antes de a conta terminar de atualizar; duas medições posteriores concordam em 0,0559), atribuído ao ledger do braço por diferença de conta, com backup `budget_before_likert_q35_attribution.sqlite` e as medições guardadas ao lado do ledger.

| Caso | Qwen4-35B (juiz 1 / juiz 2) | Opus | Sonnet | Sol | Astra | Kimi | Qwen 4 Max |
|---|---|---|---|---|---|---|---|
| 002 | 4 / 4 | 5 / 5 | 5 / 5 | 5 / 5 | 4 / 4 | 5 / 4 | 4 / 4 |
| 003 | 5 / 5 | 5 / 5 | 4 / 4 | 4 / 4 | 4 / 4 | 5 / 5 | 5 / 4 |
| 004 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 |
| 005 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 4 | 5 / 5 |
| 010 | 2 / 2 | (não rodado nos outros) | | | | | |
| 011 | 2 / 1 | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 4 | 5 / 5 | 5 / 5 |
| 017 | 4 / 3 | 5 / 5 | 5 / 5 | 4 / 4 | 4 / 4 | 4 / 4 | falha de validação |
| 018 | 4 / 4 | 5 / 5 | falha de validação | 5 / 5 | 5 / 5 | 5 / 4 | 5 / 5 |

Médias (juiz 1 / juiz 2): Qwen4-35B 3,88 / 3,62 nos 8 encontros e **4,14 / 3,86 nos 7 em comum com os outros braços** (sem o 010); Opus 4,88 / 4,88; Sonnet 4,86 / 4,71; Sol 4,62 / 4,62; Astra 4,50 / 4,38; Kimi 4,75 / 4,38; Qwen 4 Max 4,83 / 4,67 (6 encontros). As médias dos outros braços incluem o caso 001 (nota 4 a 5) e não incluem o 010; nos 7 casos em comum eles ficam entre 4,43 e 5,00.

Leitura: o 35B ficou 0,5 a 1,0 ponto abaixo dos outros nos casos em comum, e quase toda a diferença vem do 011 (nota 2 e 1 contra 5), caso em que ele próprio, como médico, já havia proposto o diagnóstico errado e a revisão não o corrigiu. Nos outros cinco casos em comum ele fica entre 4 e 5 (juiz 1), 0 a 1 ponto abaixo, dentro da variação de um juiz de LLM com rubrica em rascunho. O 017 teve notas 4 e 3: o juiz binário aceitou, o segundo juiz foi mais rígido. Com n = 7, sem teste de significância e sem revisão médica, isto indica que o 35B tende a produzir diagnósticos corretos mas menos completos que os revisores grandes, não que a diferença seja estatisticamente estabelecida.

## Repetição dos encontros com falha de formato (04-12-2026, a pedido)
Os encontros 001 e 009 foram rodados de novo (`scripts/run_v63_qwen35.py --rep 2`, variante `qwen35_q35both_v62fix3q35r2`): a fase do médico da primeira execução é copiada (reproduzida das respostas armazenadas, sem novo gasto) e só as três chamadas de revisão rodam ao vivo, com o mesmo modelo e parâmetros. A primeira execução de cada caso continua registrada e contada como falha; a repetição é uma segunda amostra do revisor e não substitui o placar acima. Cada caso foi repetido uma vez.

| Caso | 1ª execução | Repetição |
|---|---|---|
| 009 | falha de validação (JSON com parêntese no lugar do fim do objeto) | **terminou e foi aceito pelo juiz**; proposta do médico errada, corrigida pela revisão; notas 5 / 4 |
| 001 | falha de validação (JSON sem a chave de fechamento) | **falhou de novo** na mesma etapa (revisão final): JSON malformado, com um texto solto sem nome de campo depois de uma lista |

Leitura: o erro de formato do estágio final do 35B é intermitente (um dos dois casos passou na segunda amostra) e, no 001, repetiu-se com saída diferente, no caso de encontro mais longo (40 chamadas do médico). Com a repetição, os encontros julgados passam de 6 de 8 para 7 de 9 (contando a repetição do 009 além da primeira execução do restante); pelo protocolo o placar oficial segue com a primeira execução, ou seja 6 de 8 julgados e 2 falhas em 10. O 001 não foi rodado uma terceira vez.

Custo da repetição: US$ 0,0277 novos no ledger (revisões e juízes) mais US$ 0,0053 da nota 1–5 do 009 repetido (atribuído por diferença estável de conta, backup `budget_before_likert_q35_r2_attribution.sqlite`). Ledger do braço = conta: US$ 0,472558 de US$ 1,40.
