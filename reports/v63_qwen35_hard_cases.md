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

## Custos da v6.3 do Qwen4-35B ao lado dos outros braços (04-12-2026)
Script `scripts/v63_q35_cost.py` (somente leitura; usa as mesmas linhas por chamada de `scripts/v63_commercial_cost.py`). Custo por encontro, em US$. Braços com médico GLM 5.3 Flash congelado: a fase do médico é paga uma vez (média dos 8 casos); no 35B o médico é o próprio modelo, ao vivo. Opus, Sonnet, Sol e Astra: equivalente de API pela assinatura (Sol e Astra, estimativa pela tabela do OpenRouter); Qwen 4 Max, Kimi e 35B: cobrança real do OpenRouter. O paciente (Sonnet pela assinatura) é equivalente de API em todos. Os dois juízes ficam fora da "implantação".

| Braço | Médico | Associador | Paciente | Revisor | Implantação | Com juízes | Cobrado no OpenRouter |
|---|---|---|---|---|---|---|---|
| Opus 5.5 | 0,0040 | 0,0100 | 0,1102 | 0,2683 | 0,3926 | 0,4030 | 0,0245 |
| Sonnet 5.5 | 0,0040 | 0,0094 | 0,1117 | 0,1711 | 0,2963 | 0,3055 | 0,0226 |
| Sol 6.2 | 0,0040 | 0,0092 | 0,1026 | 0,1256 | 0,2414 | 0,2514 | 0,0232 |
| Astra 6.2 | 0,0040 | 0,0095 | 0,1032 | 0,3615 | 0,4782 | 0,4882 | 0,0235 |
| Kimi K3.1 Pro | 0,0040 | 0,0082 | 0,0942 | 0,1315 | 0,2379 | 0,2480 | 0,1537 |
| Qwen 4 Max | 0,0040 | 0,0090 | 0,1096 | 0,0551 | 0,1778 | 0,1857 | 0,0761 |
| Qwen4-35B, 8 casos em comum | 0,0071 | 0,0130 | 0,1156 | 0,0085 | 0,1442 | 0,1526 | 0,0370 |
| Qwen4-35B, 10 casos | 0,0092 | 0,0139 | 0,1078 | 0,0081 | 0,1390 | 0,1462 | 0,0384 |

O revisor 35B custa cerca de 6,5 vezes menos que o Qwen 4 Max, embora gaste de 2 a 3 vezes mais tokens de saída e de raciocínio por encontro (saída 21,4 mil contra 9,6 mil; raciocínio 18,1 mil contra 6,2 mil; mediana por chamada de revisão 31 s contra 62 s). Cerca de 78% da implantação do 35B é o paciente simulado; médico mais revisor somam US$ 0,017 por encontro. O 001 do 35B terminou em falha, e o gasto das suas chamadas entra na média. As repetições de 001 e 009 gastaram cerca de US$ 0,027 (só revisores e juízes).

## Raciocínio do 35B e diferença para o Qwen 4 Max
Duas fontes: (1) números calculados sem modelo (`scripts/v63_q35_reasoning.py metrics`; tokens de raciocínio, parte do raciocínio na saída, marcadores de hesitação por 1000 caracteres, cortes por tamanho) e (2) análise automática do Claude Opus 5.5 pela assinatura (esforço high, uma chamada por caso, sem retentativas, mais uma síntese), a partir do raciocínio registrado do 35B como médico e como revisor e do Qwen 4 Max como revisor. As análises por caso e a síntese contêm texto dos casos fechados (011, 017 e 018) e por isso ficam só na pasta de dados ignorada pelo Git e no artifact privado; aqui entram só números e conclusões gerais. Limite central: o 35B revisou a própria consulta e o Qwen 4 Max a consulta congelada do GLM 5.3 Flash, então a diferença mistura revisor e material lido.

| Medida (8 casos em comum) | Qwen4-35B | Qwen 4 Max |
|---|---|---|
| Tokens de raciocínio por chamada de revisão | 6.289 | 1.495 |
| Mediana de tokens de raciocínio por encontro | 14.456 | 3.860 |
| Parte da saída que é raciocínio | 84% | 65% |
| 1º estágio, por chamada (raciocínio) | 8.724 | 1.889 |
| 2º estágio, por chamada | 8.014 | 1.810 |
| Estágio final, por chamada | 2.343 | 786 |
| Hesitações por 1000 caracteres | 1,56 | 1,11 |
| Chamadas cortadas por tamanho | 0 | 0 |

Como médico, o 35B usou 723 tokens de raciocínio por mensagem (182 mensagens em 10 encontros; 70% da saída), com 4,35 hesitações por 1000 caracteres.

Leitura da análise do Opus (automática, sem revisão médica, uma execução por caso):
- **Veredito por caso sobre quem raciocinou melhor como revisor (8 comuns):** Qwen 4 Max em 6, 35B em 1 (caso 001) e empate em 1 (003). Nos casos 009 e 010 só o 35B existe.
- **Como médico**, o 35B abre bem (anamnese focada, exames de primeira linha cedo) mas ancora depois do primeiro achado forte e não revisa a hipótese diante de dados discordantes; em encontros longos (001 e 010, mais de 30 turnos) entra em laço, anunciando que parou de pedir exames enquanto continua chamando ferramentas.
- **Como revisor** é sistemático e se corrige bem diante de dado novo de imagem ou angiografia, mas é prolixo e o estágio final às vezes perde ou inverte o que o raciocínio já tinha conquistado; houve invenções pontuais (fármacos, um espécime e uma cronologia) e duas falhas de formato (001 e 009).
- **Qwen 4 Max** é mais enxuto e mantém no estágio final o que construiu, sem falha de formato nos encontros que julgou; também ancorou em pontos próprios. As falhas de formato do Max (001 e 017) foram da própria execução anterior.
- O volume extra de raciocínio do 35B não se converte em qualidade proporcional: parte dos tokens vai para listas guiadas pelo modelo de saída e para laços sobre formato.
- Os juízes automáticos foram lenientes: não captaram erros de mecanismo nem diferenças de completude, e as duas falhas de JSON escondem conteúdo provavelmente correto. Então "correto" e "incorreto" não medem a qualidade do raciocínio.

Custo da análise: pela assinatura (Opus 5.5 high), equivalente de API de US$ 6,60 para 10 chamadas por caso e a síntese; nada no OpenRouter. Artifact: páginas "Custos v6.3: 35B vs outros" e "Raciocínio do 35B vs Qwen 4 Max".

## Notas de 1 a 5 de quem fez o papel de médico (04-12-2026)
`scripts/likert_proposals.py`: mesma rubrica, mesmos juízes e mesmo código das notas do revisor (`src/mira_v6/judge_likert.py`), aplicados à proposta, isto é, ao diagnóstico que o médico registrou antes de qualquer revisor. Juiz 1 = Gemini 3.1 Pro (OpenRouter), juiz 2 = Claude Sonnet 5.5 (assinatura); só veem a referência e a proposta. Médicos: Qwen4-35B-A3B (10 casos, primeira execução) e GLM 5.3 Flash (fase do médico do braço GLM: congelada nos 8 casos, ao vivo em 009 e 010). Proposta vazia (o médico não chegou a registrar diagnóstico) não vai aos juízes e vale 1 pela definição da escala.

**Correção (04-12-2026):** a primeira versão desta seção usava, para o GLM, propostas de um braço mais antigo (`glm_both_q1`), não dos encontros que os outros revisores e o braço GLM desta comparação realmente usaram (fase do médico congelada; no 004, por exemplo, o encontro antigo não registrou diagnóstico e o usado registrou). Valores abaixo vêm dos encontros usados de fato; a conclusão anterior de "empate" estava errada.

| Médico | Casos | Média j1 / j2 | Notas 4 ou 5 (j1 / j2) | Sem proposta |
|---|---|---|---|---|
| Qwen4-35B | 10 | 2,80 / 2,70 | 5 / 4 | 2 (001 e 010, encontros de 40 e 45 chamadas) |
| Qwen4-35B, 8 casos sem 009 e 010 | 8 | 3,25 / 3,12 | 5 / 4 | — |
| GLM 5.3 Flash | 10 | 3,90 / 3,60 | 7 / 7 | 0 |
| GLM 5.3 Flash, 8 casos sem 009 e 010 | 8 | 3,88 / 3,75 | 6 / 6 | 0 |

O GLM como médico fica à frente: o 35B empata em 004 e 005, tem um ponto a mais só no juiz 2 em 003 e fica à frente no 011 (2 / 2 contra 1 / 1); o GLM fica à frente em 001, 002 (juiz 2), 009, 010, 017 e 018. No 009 e no 010 o médico GLM jogou ao vivo (sem fase congelada). O 35B não registrou diagnóstico nos encontros de 40 e 45 chamadas (001, 010) e errou por completo 009 e 017. O revisor 35B levantou o texto final em 017 (1 para 4 / 3), 010 (1 para 2 / 2) e 003 (4 / 5 para 5 / 5), subiu um ponto no juiz 2 em 002 e 005, manteve 004 e 018 e piorou o 011 no juiz 2 (2 para 1). Notas por caso (incluindo fechados) só no artifact privado; justificativas em `runs/v5/v6_qwen35/likert_doctor.json` (ignorado pelo Git; as do braço antigo ficam sob a chave `glm_doctor`).

Custo: US$ 0,0984 do juiz 1 no OpenRouter (15 julgamentos), atribuído ao ledger do braço pela diferença estável da conta (antes: conta = ledger = US$ 0,4726; três medições finais iguais; backup `budget_before_likert_doctor_attribution.sqlite`). Ledger do braço = conta: US$ 0,5709 de US$ 1,40.

Custo da correção: US$ 0,0746 (finais do GLM, 10 casos, mais 2 propostas ao vivo) e US$ 0,0523 (regradeação das 8 propostas) do juiz 1 no OpenRouter, atribuídos ao ledger do braço pela diferença estável da conta (backups `budget_before_likert_glm_attribution.sqlite` e `budget_before_likert_glm_arm_doctor_attribution.sqlite`).

## GLM 5.3 Flash como médico e como revisor, contra o Qwen4-35B (04-12-2026, a pedido)
`scripts/run_v63_glm.py` (variante `glm_glmboth_v62fix3glm`, ledger `runs/v5/v6_qwen35`). Nos 8 casos com fase do médico congelada (001–005, 011, 017, 018) o médico GLM é reaproveitado sem gasto novo e os dois estágios de revisão rodam ao vivo com o GLM (esforço alto, 16 mil tokens); nos 009 e 010 o GLM joga o encontro inteiro ao vivo (política original do médico). Uma execução por caso, sem repetição.

| | GLM (médico + revisor) | Qwen4-35B (médico + revisor) |
|---|---|---|
| Aceitos pelo juiz binário | 8 de 10 (rejeitados 010, 011) | 6 de 10 (rejeitados 010, 011; falhas de formato 001, 009) |
| Nota final média j1 / j2 | 4,00 / 3,70 (10 casos) | 3,88 / 3,62 (8 terminados); 3,30 / 3,10 contando as 2 falhas como 1 |
| Nota da proposta do médico j1 / j2 | 3,90 / 3,60 | 2,80 / 2,70 |
| Falhas de formato no revisor | 0 em 29 chamadas | 2 (001, 009), 001 repetido |
| Implantação por encontro | US$ 0,118 | US$ 0,139 |
| Revisor por encontro | US$ 0,0040 | US$ 0,0081 |
| Cobrado no OpenRouter por encontro | US$ 0,0256 | US$ 0,0384 |
| Raciocínio do revisor por chamada (8 comuns) | 1.059 tokens | 6.289 tokens |

O 010 é o caso mais informativo: a proposta do médico GLM foi correta (5 / 4) e o revisor GLM a piorou para 2 / 1; no 011 os dois erraram desde a proposta. O revisor GLM corrigiu propostas erradas em 001 e 003. Confusões: esforço e teto de tokens do revisor diferentes (alto/16 mil contra máximo/32 mil), médico GLM congelado em 8 casos e ao vivo em 2, médico do 35B sempre ao vivo, uma execução por caso, juízes de LLM, sem revisão médica; n = 10 não estabelece diferença.

**Erro registrado:** as duas primeiras execuções "GLM em 009 e 010" (variante `glm_q35both_v62fix3q35`) usaram por engano o 35B como médico (mapeamento `--doctor glm` errado em `run_v63_qwen35.py`, opção removida). Descartadas da comparação, marcadas com `INVALID.md`; custo em torno de US$ 0,03 por caso permanece no ledger. As oito execuções com médico congelado falharam na primeira tentativa por falta das linhas de replay no ledger do braço (nenhuma chamada paga foi feita); foram inseridas 155 linhas settled de custo zero com referência ao ledger de origem (backup `budget_before_frozen_replay_rows.sqlite`) para não contar o custo duas vezes.

Ledger do braço = conta: US$ 0,9169 de US$ 1,40 (restam US$ 0,483).
