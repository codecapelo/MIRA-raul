# v6.3: Claude Opus 5.6 e Sonnet 5.6 como revisores (26-12-2026)

A pedido do usuário, com o mesmo esqueleto da comparação de revisores (`reports/v63_reviewer_protocol.md`): condição congelada `config/frozen/v63.json` (conferida, sem diferenças), médico GLM 5.3 Flash congelado por caso, paciente Sonnet 5.5, associador estrito, juiz binário Gemini 3.1 Pro, esforço high, os dois estágios de revisão no mesmo modelo, uma execução por caso, sem retentativa. Script novo: `scripts/run_v63_claude56.py` (só registra os dois braços; não altera arquivos congelados). Código de relatório: `scripts/v63_report.py`.

**8 casos conhecidos (públicos 001–005; fechados 011, 017, 018, só em agregado), escolhidos por terem errado antes (efeito de seleção), juiz LLM, sem revisão médica.**

## Resultado

| Revisor | Juiz binário | Falhas de validação | Nota 1–5, juiz 2 | Fase do revisor, mediana (p90) | Chamada, mediana (p90) | Equivalente em API do revisor, por encontro | OpenRouter novo, por encontro |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Opus 5.6** (26-12) | 8/8 | 0 | 4,75 | 101 s (124) | 22 s (29) | US$ 0,29 | US$ 0,015 |
| **Sonnet 5.6** (26-12) | 8/8 | 0 | 4,75 | 88 s (109) | 18 s (22) | US$ 0,15 | US$ 0,013 |
| Opus 5.5 | 8/8 | 1 (primeira execução do 004) | 4,88 | 103 s (120) | 22 s (27) | US$ 0,27 | US$ 0,015 |
| Sonnet 5.5 | 6/8 (7 terminais) | 1 (caso 018) | 4,71 (7) | 91 s (108) | 21 s (30) | US$ 0,17 | US$ 0,013 |
| Sol 6.2 | 8/8 | 0 | (outro juiz) | 162 s (234) | 44 s (66) | US$ 0,13 (est.) | US$ 0,014 |
| Astra 6.2 | 8/8 | 0 | (outro juiz) | 104 s (143) | 23 s (36) | US$ 0,36 (est.) | US$ 0,014 |
| Kimi K3.1 Pro | 8/8 | 0 | (outro juiz) | 422 s (681) | 130 s (284) | US$ 0,13 (cobrado) | US$ 0,144 |

- Wilson 95% do juiz binário: 8/8 = 0,68–1,00.
- **Juiz 2 só compara os Claude entre si:** para autores Claude ele é o GPT-6.1 Sol (assinatura); para Sol, Astra e Kimi foi o Claude Sonnet 5.5, por isso essas notas não estão na tabela.
- **Juiz 1 (Gemini 3.1 Pro) não foi rodado nos braços 5.6:** custaria cerca de US$ 0,10 e restavam US$ 0,057 do limite de US$ 0,28. Sem ele a nota média da regra de decisão não é comparável.
- Equivalente em API do Claude: valor informado pelo CLI, como nos braços 5.5. O CLI não reconhece os IDs 5.6 (aviso `unrecognized_model`), mas o modelo servido foi conferido em todas as chamadas (`claude-opus-5-6`, `claude-sonnet-5-6`).

## Leitura
- **O conjunto de casos deixou de discriminar no juiz binário:** seis dos sete revisores fazem 8/8. Para escolher entre eles são necessários casos mais difíceis ou novos, e repetições.
- Entre os Claude, as notas do juiz 2 ficam entre 4,71 e 4,88: diferença de um ponto em um ou dois casos, dentro do ruído de uma execução.
- Sonnet 5.6 foi o mais rápido e custou cerca de metade do Opus 5.6, com o mesmo acerto e a mesma nota 2. É a escolha provisória entre os dois; não é afirmação de superioridade e a regra de decisão completa depende do juiz 1.
- Sonnet 5.6 (8/8) contra Sonnet 5.5 (6/8) não demonstra melhora: a repetição do 5.5 nos dois casos não aceitos passou nos dois (`reports/v63_reviewer_comparison_2026-11-18.md`).

## Juiz binário instável no caso 003 (público)
A proposta do médico é o mesmo texto em todos os braços. O juiz binário a aceitou em cinco (Opus 5.5, Sonnet 5.5, Sol, Astra, Kimi, rodados em novembro) e a rejeitou nos dois braços de 26-12. Por isso `proposal_correct` aparece como 5/8 nos braços 5.6 e 6/8 nos anteriores sem que nada do médico tenha mudado. Não sabemos se é variação de amostragem ou mudança no modelo servido desde novembro. Os diagnósticos finais dos braços 5.6 foram todos aceitos; ainda assim, diferenças de um caso no juiz binário não são confiáveis.

## Operação
Mesmo ledger da comparação (`runs/v5/v6_qwen`, teto US$ 5,50). A trava de conta conta a partir de uma base nova (`credits_before_claude56.json`), autorizada pelo usuário porque outros braços gastaram em outros ledgers desde novembro; a base histórica não foi alterada. Limite dos dois braços: US$ 0,28. Gasto: **US$ 0,2225**, ledger = conta (delta), todas as chamadas liquidadas; restam US$ 0,08 de crédito na conta. Piloto nos casos 003 e 005 antes dos outros seis. Os revisores e o paciente usaram a assinatura. O juiz 2 (16 julgamentos, assinatura do Codex) está em `runs/v5/v6_qwen/likert_claude56.json` (ignorado pelo Git).
