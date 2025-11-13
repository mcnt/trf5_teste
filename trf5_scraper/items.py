from scrapy import Item, Field


class ProcessoItem(Item):
    # Main fields requested
    numero_processo = Field()   # string
    numero_legado = Field()     # string
    data_autuacao = Field()     # ISO datetime string
    envolvidos = Field()        # list of {papel, nome}
    relator = Field()           # string
    movimentacoes = Field()     # list of {data, texto}
    # Optional metadata when discovery comes from CNPJ search
    source = Field()            # URL or link where the process was discovered
    discovered_by = Field()     # e.g. 'cnpj' or 'process'
    # Fields present in CNPJ listing pages
    classe = Field()
    data_movimento = Field()
    hora_movimento = Field()
    ultima_movimentacao = Field()
    cnpj_consultado = Field()
