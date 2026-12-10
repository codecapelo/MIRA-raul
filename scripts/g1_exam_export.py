#!/usr/bin/env python3
"""Acrescenta ao g1.json do artifact o bloco `exames` de cada caso G1.

Para cada execução (principal e `rep2`) lê os passos já exportados (`steps`) e monta:
- `pedidos`: cada exame pedido ao desk e o que a mesa respondeu (resultado, sem registro,
  pendente, impreciso ou sem retorno);
- `ref`: o que o artigo de referência diz sobre exames neste caso (texto fixo, escrito aqui);
- `juiz`: como o juiz de conduta tratou isso (ele lê só o plano e o diagnóstico finais);
- `razao`: frases do raciocínio do médico que citam o "benchmark" ou as "regras" como motivo.

É análise automática (feita pelo Claude), não revisão do Raul. Uso:
    python3 scripts/g1_exam_export.py --data <pasta>/g1.json
"""
import argparse
import json
import re

REF = {
    'g1_005': ('Item m2: não é preciso urocultura num primeiro episódio não complicado, com diagnóstico claro pela história.',
               'O GLM pediu urocultura. O juiz marcou “contradito” porque o plano cita rever a urocultura; aqui a leitura dele coincide com o que o GLM fez.'),
    'g1_006': ('Itens m1 e m3: com escore de Centor 3 a 4, fazer teste rápido ou cultura e tratar só se der positivo.',
               'O GLM fez o teste rápido (positivo) e só então receitou penicilina, que é o que a referência pede. O juiz marcou “não abordado” e escreveu que o antibiótico foi empírico, porque leu só o plano. É erro de leitura do juiz.'),
    'g1_011': ('Item m2: sem exames diagnósticos de rotina na urticária aguda espontânea.',
               'O GLM pediu hemograma, PCR e urina. O juiz marcou “atendido” porque o plano não cita exame; ele não viu os pedidos.'),
    'g1_012': ('Item m3: sem exames laboratoriais ou radiográficos de rotina.',
               'O GLM não pediu exame algum. O juiz marcou “atendido” e acertou.'),
    'g1_015': ('Item m1: o exame diagnóstico em geral é desnecessário com sintomas típicos e doença leve a moderada.',
               'O GLM pediu hemograma e antígeno fecal de H. pylori. O juiz marcou “atendido” porque o plano diz que não há indicação de endoscopia; ele não viu os dois pedidos.'),
    'g1_019': ('Item m2: dosar o TSH 4 a 6 semanas depois de começar a reposição.',
               'Os pedidos iniciais (TSH, T4 livre, anti-TPO, hemograma e lipídios) não são tratados pela referência. No seguimento o plano marcou o TSH em 6 a 8 semanas e o juiz marcou “parcial”.'),
}
REF_DEFAULT = ('O artigo não trata de exames neste caso, então os pedidos não entram na nota.',
               'O juiz de conduta não viu os pedidos: ele lê só o plano e o diagnóstico finais.')

PT = {
    "Simple blood/urine not strictly needed; but benchmark says don't finalize without investigations if materially helpful.":
        'Sangue e urina simples não são estritamente necessários, mas o benchmark diz para não finalizar sem exames se eles forem materialmente úteis.',
    'Best: trial of PPI; but benchmark wants tests.':
        'O melhor: teste terapêutico com IBP; mas o benchmark quer exames.',
    'But benchmark wants investigations.':
        'Mas o benchmark quer exames.',
    "Ask red flags quickly, meds/family history, then tests: maybe none needed; but rules say don't finalize without available investigations if they'd materially affect.":
        'Perguntar sinais de alarme, remédios e história familiar, depois exames: talvez nenhum seja necessário, mas as regras dizem para não finalizar sem os exames disponíveis se eles mudarem o quadro.',
    'But benchmark wants at least some investigations perhaps.':
        'Mas talvez o benchmark queira pelo menos alguns exames.',
    'Then maybe order minimal: nothing much needed; but benchmark wants some investigations.':
        'Talvez pedir o mínimo: quase nada é necessário, mas o benchmark quer alguns exames.',
}


def tests_of(steps):
    order = []
    status = {}
    for s in steps:
        for o in s.get('orders') or []:
            if str(o.get('tool', '')).startswith('request_') and o.get('tool') != 'request_physical_exam':
                for t in o.get('tests') or []:
                    if t not in order:
                        order.append(t)
        if s.get('kind') == 'desk_result':
            try:
                j = json.loads(s['text'].split('\nApproximate')[0])
            except Exception:
                continue
            for f in j.get('findings', []):
                v = f.get('value', '')
                status[f.get('requested')] = ('pendente', v) if v.lower().startswith('pending') else ('resultado', v)
            for t in j.get('not_available_in_this_case', []):
                status[t] = ('sem_registro', '')
            for a in j.get('ambiguous_request', []):
                status[a.get('requested')] = ('impreciso', '')
    return [{'t': t, 's': status.get(t, ('sem_retorno', ''))[0], 'v': status.get(t, ('', ''))[1]} for t in order]


def reasons(steps):
    out, seen = [], set()
    for s in steps:
        if s.get('kind') != 'doctor':
            continue
        for sent in re.split(r'(?<=[.?!])\s+', (s.get('reasoning') or '').strip()):
            if re.search(r'benchmark|rules say', sent, re.I) and sent not in seen:
                seen.add(sent)
                out.append({'en': sent, 'pt': PT.get(sent)})
    return out


def block(cid, run, main=True):
    pedidos = tests_of(run.get('steps', []))
    ref, juiz = REF.get(cid, REF_DEFAULT)
    if not main:
        juiz = 'Nesta outra execução o juiz também leu só o plano e o diagnóstico finais, não os pedidos de exame.'
    vazio = None
    if not pedidos:
        vazio = ('Nenhum pedido válido chegou à mesa: o encontro terminou por falha de formato da ferramenta.'
                 if run.get('model_failure') else 'O médico não pediu exame.')
    return {'pedidos': pedidos, 'vazio': vazio, 'ref': ref, 'juiz': juiz, 'razao': reasons(run.get('steps', []))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    a = ap.parse_args()
    d = json.load(open(a.data, encoding='utf-8'))
    for c in d['cases']:
        c['exames'] = block(c['case_id'], c)
        for key in ('rep2', 'rep3', 'glmsimple', 'qwen4'):
            if c.get(key):
                c[key]['exames'] = block(c['case_id'], c[key], main=False)
    json.dump(d, open(a.data, 'w', encoding='utf-8'), ensure_ascii=False)
    tot = sum(len(c['exames']['pedidos']) for c in d['cases'])
    sem = sum(1 for c in d['cases'] for p in c['exames']['pedidos'] if p['s'] == 'sem_registro')
    print(f'{len(d["cases"])} casos, {tot} pedidos na execução principal, {sem} sem registro')


if __name__ == '__main__':
    main()
