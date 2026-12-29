"""Definições dos indicadores. A página de metodologia e o README espelham este módulo."""

from __future__ import annotations

TIPO_PRUDENCIAL = 1009

# TCB do cadastro IF.data (tipo de consolidado bancário).
TCB_LABEL = {
    "b1": "Banco comercial, múltiplo com carteira comercial ou caixa",
    "b2": "Banco múltiplo sem carteira comercial, de investimento ou de câmbio",
    "b3S": "Cooperativa de crédito singular",
    "b3C": "Central ou confederação de cooperativas",
    "b4": "Banco de desenvolvimento",
    "n1": "Não bancário de crédito",
    "n2": "Não bancário de mercado de capitais",
    "n4": "Instituição de pagamento",
}

# Recorte deste protótipo: quem capta depósito de varejo (CDB/LCI/LCA ou depósito de cooperativa).
TCB_INCLUIDOS = ("b1", "b2", "b3S")

# Nome normalizado do relatório prudencial -> chave interna.
RELATORIOS = {
    "ativo": "ativo",
    "passivo": "passivo",
    "demonstracao de resultado": "demonstracao de resultado",
    "informacoes de capital": "informacoes de capital",
    "resumo": "resumo",
}

# Cada campo bruto é lido da primeira folha cujo nome, depois de limpar o sufixo
# entre parênteses, coincide. A ordem em "relatorios" é a prioridade.
CAMPOS_BRUTOS = {
    "ativo_total": {
        "nome": "ativo total",
        "relatorios": ("ativo", "resumo"),
    },
    "disponibilidades": {
        "nome": "disponibilidades",
        "relatorios": ("ativo",),
    },
    "aplicacoes_interfinanceiras": {
        "nome": "aplicacoes interfinanceiras de liquidez",
        "relatorios": ("ativo",),
    },
    "depositos": {
        "nome": "depositos",
        "aliases": ("depositos", "deposito total"),
        "relatorios": ("passivo",),
    },
    "patrimonio_liquido": {
        "nome": "patrimonio liquido",
        "relatorios": ("passivo", "resumo"),
    },
    "lucro_liquido": {
        "nome": "lucro liquido",
        "relatorios": ("demonstracao de resultado", "resumo"),
    },
    "indice_basileia": {
        "nome": "indice de basileia",
        "relatorios": ("informacoes de capital", "resumo"),
    },
    "indice_imobilizacao": {
        "nome": "indice de imobilizacao",
        "relatorios": ("informacoes de capital", "resumo"),
    },
}

# Indicadores exibidos, na ordem da ficha.
INDICADORES = [
    {
        "id": "basileia",
        "nome": "Índice de Basileia",
        "unidade": "percent",
        "curta": "Patrimônio de referência dividido pelos ativos ponderados pelo risco, como o BC publica.",
        "relatorio": "Informações de Capital",
        "campo": "Índice de Basileia (n) = (e) / (j)",
        "formula": (
            "Valor divulgado, não recalculado. O título da coluna do IF.data define "
            "(n) = (e) / (j): patrimônio de referência para comparação com o RWA dividido "
            "pelos ativos ponderados pelo risco. O arquivo traz a razão (0,15 significa 15%). "
            "A tela multiplica por 100."
        ),
    },
    {
        "id": "imobilizacao",
        "nome": "Índice de Imobilização",
        "unidade": "percent",
        "curta": "Índice pronto publicado no relatório de capital. Esta versão não reconstrói a fração.",
        "relatorio": "Informações de Capital",
        "campo": "Índice de Imobilização (p)",
        "formula": (
            "Valor divulgado na coluna Índice de Imobilização. Diferente da Basileia, o título "
            "não escreve o numerador e o denominador. Por isso o protótipo não recomputa o índice "
            "a partir de outras rubricas. O arquivo traz a razão; a tela multiplica por 100. "
            "A definição regulatória está no PDF de metodologia do IF.data."
        ),
    },
    {
        "id": "liquidez",
        "nome": "Proxy de liquidez imediata",
        "unidade": "percent",
        "curta": "Disponibilidades mais aplicações interfinanceiras, dividido pelos depósitos.",
        "relatorio": "Ativo e Passivo",
        "campo": "Disponibilidades (a), Aplicações Interfinanceiras de Liquidez (b), Depósitos (a)",
        "formula": (
            "(Disponibilidades + Aplicações interfinanceiras de liquidez) / Depósitos. "
            "É uma conta deste protótipo. O recorte do IF.data usado aqui não traz LCR nem NSFR. "
            "Fica em branco se os depósitos forem menores ou iguais a zero ou se faltar alguma parcela."
        ),
    },
    {
        "id": "lucro",
        "nome": "Lucro líquido do trimestre",
        "unidade": "brl",
        "curta": "Resultado do trimestre, separado do acumulado semestral que o IF.data publica em junho e dezembro.",
        "relatorio": "Demonstração de Resultado",
        "campo": "Lucro Líquido (z)",
        "formula": (
            "O relatório avisa, com base na Lei 4.595/1964, que março é janeiro–março, "
            "junho é janeiro–junho, setembro é julho–setembro e dezembro é julho–dezembro. "
            "Março e setembro entram como publicados. Junho é o valor de junho menos o de março. "
            "Dezembro é o valor de dezembro menos o de setembro. Se a data-base necessária "
            "não existir para a instituição, o trimestre fica em branco. Não há rateio. "
            "O JSON está em reais; a interface oficial do BC divide por 1.000 e rotula R$ mil."
        ),
    },
    {
        "id": "roe",
        "nome": "Retorno sobre o PL no trimestre",
        "unidade": "percent",
        "curta": "Lucro líquido do trimestre dividido pelo patrimônio líquido. Não é ROE de doze meses.",
        "relatorio": "Demonstração de Resultado e Passivo",
        "campo": "Lucro Líquido (z) já isolado no trimestre, Patrimônio Líquido (j)",
        "formula": (
            "Lucro líquido do trimestre / Patrimônio líquido. Os dois estão em reais no arquivo, "
            "então a unidade do JSON não altera a razão. Não anualizamos. Fica em branco se o "
            "patrimônio líquido for menor ou igual a zero ou se o lucro do trimestre estiver em branco."
        ),
    },
    {
        "id": "crescimento_depositos",
        "nome": "Variação dos depósitos",
        "unidade": "percent",
        "curta": "Depósitos desta data-base contra o trimestre civil anterior.",
        "relatorio": "Passivo",
        "campo": "Depósitos (a)",
        "formula": (
            "Depósitos da data-base / depósitos do trimestre civil anterior − 1. "
            "Até 2024 a coluna do passivo se chama Depósito Total (a); de 2025 em diante, Depósitos (a). "
            "Não usamos a última observação disponível se houver um buraco: a base anterior "
            "tem de ser exatamente o trimestre anterior. Fica em branco se essa base não "
            "estiver carregada ou se os depósitos anteriores forem menores ou iguais a zero. "
            "A primeira data-base da janela fica sem variação."
        ),
    },
    {
        "id": "ativo",
        "nome": "Ativo total",
        "unidade": "brl",
        "curta": "Ativo total do balanço publicado no IF.data.",
        "relatorio": "Ativo",
        "campo": "Ativo Total (k) = (a) + (b) + (c) + (d) + (e) + (f) + (g) + (h) + (i) + (j)",
        "formula": (
            "Valor da coluna Ativo Total. O título do BC descreve a soma das rubricas (a) a (j). "
            "Não recalculamos a soma. O JSON está em reais."
        ),
    },
    {
        "id": "peso_depositos",
        "nome": "Peso dos depósitos no ativo",
        "unidade": "percent",
        "curta": "Depósitos divididos pelo ativo total.",
        "relatorio": "Passivo e Ativo",
        "campo": "Depósitos (a), Ativo Total (k)",
        "formula": (
            "Depósitos / Ativo total. Fica em branco se o ativo total for menor ou igual a zero "
            "ou se os depósitos não tiverem sido informados."
        ),
    },
]

FONTE_IFDATA = "https://www3.bcb.gov.br/ifdata/"
FONTE_DADOS_ABERTOS = (
    "https://dadosabertos.bcb.gov.br/dataset/ifdata---dados-selecionados-de-instituies-financeiras"
)
FONTE_ODATA = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"
FONTE_METODOLOGIA = (
    "https://www.bcb.gov.br/conteudo/dadosabertos/BCBDesig/IFData%20-%20Esclarecimentos%20e%20Metodologia.pdf"
)
REST_2025 = "https://www3.bcb.gov.br/ifdata/rest/relatorios2025a2030"
REST_2000 = "https://www3.bcb.gov.br/ifdata/rest/relatorios2000a2024"
REST_ARQUIVOS = "https://www3.bcb.gov.br/ifdata/rest/arquivos"

DISCLAIMER = (
    "Estudo informativo com dados públicos do Banco Central (IF.data). "
    "Não é recomendação de investimento, não é consultoria e não é classificação de risco de crédito. "
    "Não há nota, rating nem indicação de comprar ou evitar. "
    "Cada número aparece com a data de referência e a fonte. "
    "A garantia do FGC, quando existe, tem limite e regra próprios e não é medida aqui."
)
