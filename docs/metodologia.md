# Metodologia

O assistente procura neste arquivo e nas definições de `pipeline/definitions.py`.

## Fonte e defasagem
Tudo sai do IF.data, relatório trimestral do Banco Central do Brasil. Ele é publicado 60 dias depois de março, junho e setembro e 90 dias depois de dezembro. Em dezembro o Banco Central republica os quatro trimestres anteriores se a instituição reapresentar documento.

## Recorte de instituições
Conglomerados prudenciais e instituições independentes (tipo 1009): bancos comerciais e múltiplos com carteira comercial (b1), bancos de investimento ou câmbio (b2) e cooperativas de crédito singulares (b3S). Ficam de fora centrais de cooperativas, bancos de desenvolvimento, não bancários e instituições de pagamento. É limite de escopo, não um juízo.

## Segmentos prudenciais S1 a S5
O Banco Central divide as instituições em segmentos por porte e relevância, de S1 (as maiores) a S5 (as menores, com regras simplificadas). O segmento usado é o do cadastro do IF.data em cada data-base.

## Percentil
Para cada indicador, data-base e segmento, o percentil é a parcela das instituições com valor menor ou igual. A própria instituição entra na conta. O S1 tem poucas instituições, então o percentil ali é grosso. Percentil descreve posição, não é nota e não diz se o valor é adequado.

## Conglomerado e emissor do título
O número é do conglomerado prudencial. Um CDB, uma LCI ou uma LCA é emitido por uma pessoa jurídica, que pode ser só uma parte desse conjunto.

## Valor não informado
Quando a instituição não informa um campo, ele fica em branco. Nada é estimado.

## O que não é
Estudo informativo. Não é recomendação de investimento, consultoria nem classificação de risco de crédito.
