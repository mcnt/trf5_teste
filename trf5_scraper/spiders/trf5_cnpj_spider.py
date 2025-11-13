import re
import time
import scrapy
import math
from trf5_scraper.items import ProcessoItem


class Trf5CnpjSpider(scrapy.Spider):
    name = 'trf5_cnpj'
    allowed_domains = ['www5.trf5.jus.br', 'cp.trf5.jus.br']
    start_urls = ['https://www5.trf5.jus.br/cp/']

    def __init__(self, cnpj=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not cnpj:
            raise ValueError('Provide -a cnpj=<CNPJ> to run this spider')
        self.cnpj = cnpj

    def parse(self, response):
        """Busca o formulário e envia o CNPJ/CPF para iniciar a busca."""
        forms = response.xpath('//form')
        if not forms:
            self.logger.error('Formulário de busca não encontrado')
            return

        candidates = ['filtro_CPFCNPJ', 'filtroCPF2', 'filtro', 'campo_cnpj', 'filtroCpfRequest', 'cpf', 'cnpj']
        numeric = re.sub(r'\D', '', self.cnpj)

        selected_form = None
        selected_inputs = []
        for f in forms:
            inputs = f.xpath('.//input/@name').getall()
            if any(any(c.lower() in (n or '').lower() for c in candidates) for n in inputs):
                selected_form = f
                selected_inputs = inputs
                break
        if selected_form is None:
            selected_form = forms[0]
            selected_inputs = selected_form.xpath('.//input/@name').getall()

        def mask_cnpj(numeric_cnpj: str) -> str:
            if len(numeric_cnpj) == 14:
                return f"{numeric_cnpj[0:2]}.{numeric_cnpj[2:5]}.{numeric_cnpj[5:8]}/{numeric_cnpj[8:12]}-{numeric_cnpj[12:14]}"
            return numeric_cnpj

        variants = list({self.cnpj, numeric, mask_cnpj(numeric)} - {''})

        formdata = {}
        for inp in selected_form.xpath('.//input[@name]'):
            name = inp.xpath('./@name').get()
            value = inp.xpath('./@value').get(default='')
        
            itype = (inp.xpath('./@type').get() or '').lower()
            if itype in ('submit', 'button', 'image'):
                continue
            formdata[name] = value

        found_fields = [n for c in candidates for n in selected_inputs if n and c.lower() in n.lower()]
        if not found_fields:
            # fallback genérico
            found_fields = ['filtro_CPFCNPJ']

        preferred_order = ['filtro_CPFCNPJ', 'filtroCPF2', 'filtroCpfRequest', 'filtro', 'cpf', 'cnpj']
        ordered_fields = []
        for p in preferred_order:
            for n in found_fields:
                if p.lower() in n.lower() and n not in ordered_fields:
                    ordered_fields.append(n)
        for n in found_fields:
            if n not in ordered_fields:
                ordered_fields.append(n)

        tries = variants
        if not tries:
            self.logger.error('Nenhuma variante de valor para CNPJ/CPF disponível')
            return

        first_val = tries[0]
        for field_name in ordered_fields:
            formdata[field_name] = first_val

        remaining = tries[1:]

        action = selected_form.xpath('./@action').get()
        form_action = response.urljoin(action) if action else response.urljoin('/cp/cp.do')

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'pt-BR,pt;q=0.9',
            'Referer': response.url,
        }

        formdata['tipo'] = 'xmlcpf'

        formdata.setdefault('exata', 'on')
        formdata.setdefault('tipoproc', 'T')
        formdata.setdefault('ordenacao cpf', 'P')
        formdata.setdefault('ordenacao', 'P')

        try:
            self.logger.debug('Form action: %s', form_action)
            fd_keys = ','.join(list(formdata.keys())[:20])
            sample_cnpj_field = next((k for k in formdata.keys() if 'cpf' in k.lower() or 'cnpj' in k.lower()), None)
            self.logger.debug('Formdata keys (sample): %s; cpf_field=%s', fd_keys, sample_cnpj_field)
        except Exception:
            pass

        yield scrapy.FormRequest(
            url=form_action,
            formdata=formdata,
            callback=self.parse_results,
            cb_kwargs={'cnpj': self.cnpj, 'remaining': remaining, 'form_action': form_action, 'cpf_fields': ordered_fields},
            dont_filter=True,
            headers=headers,
        )

    def _save_response(self, response):
        """Salva o HTML para debugging."""
        try:
            size = len(response.body or b'')
            if size:
                fname = 'last_cnpj_response.html'
                with open(fname, 'wb') as fh:
                    fh.write(response.body or b'')
                if size > 2000:
                    ts_name = f"last_cnpj_response_{int(time.time())}.html"
                    with open(ts_name, 'wb') as fh:
                        fh.write(response.body or b'')
        except Exception:
            pass

    def parse_results(self, response, cnpj=None, remaining=None, form_action=None, cpf_fields=None):
        """Extrai os processos da página e segue a paginação."""
        self._save_response(response)
        if getattr(response, 'status', 200) == 404:
            return

        table = response.xpath('//table[contains(@class, "consulta_resultados") or contains(@class, "consulta_parametros")]')
        rows = table.xpath('.//tbody/tr[not(contains(@style, "display: none"))]') or table.xpath('.//tr') if table else []

        scraped_count = 0
        for row in rows:
            row_text = row.xpath('string(.)').get() or ''
            m = re.search(r"\d{4,}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", row_text)
            if not m:
                continue

            proc_text = m.group(0)
            cols = row.xpath('.//td')
            def get_col(i):
                return cols[i-1].xpath('string(.)').get(default='').strip() if len(cols) >= i else ''

            item = ProcessoItem()
            item['numero_processo'] = proc_text
            item['numero_legado'] = ''
            item['data_autuacao'] = None
            item['envolvidos'] = []
            item['relator'] = ''
            item['movimentacoes'] = []
            item['source'] = response.url
            item['discovered_by'] = 'cnpj'
            item['cnpj_consultado'] = cnpj
            item['classe'] = get_col(2)
            item['data_movimento'] = get_col(3)
            item['hora_movimento'] = get_col(4)
            item['ultima_movimentacao'] = get_col(5)
            yield item
            scraped_count += 1

        if not rows and remaining:
        
            next_val = remaining[0]
            next_remaining = remaining[1:]
        
            new_formdata = {}
            for inp in response.xpath('//form//input[@name]'):
                name = inp.xpath('./@name').get()
                if not name:
                    continue
                itype = (inp.xpath('./@type').get() or '').lower()
                if itype in ('submit', 'button', 'image'):
                    continue
                new_formdata[name] = inp.xpath('./@value').get(default='')

            new_formdata['tipo'] = 'xmlcpf'
            new_formdata.setdefault('exata', 'on')
            new_formdata.setdefault('tipoproc', 'T')
            new_formdata.setdefault('ordenacao cpf', 'P')
            new_formdata.setdefault('ordenacao', 'P')

            if cpf_fields:
                for fn in cpf_fields:
                    new_formdata[fn] = next_val
            else:
            
                for fn in ('filtro_CPFCNPJ', 'filtroCPF2', 'filtroCpfRequest'):
                    if fn in new_formdata:
                        new_formdata[fn] = next_val

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'pt-BR,pt;q=0.9',
                'Referer': response.url,
            }
            yield scrapy.FormRequest(
                url=form_action or response.url,
                formdata=new_formdata,
                callback=self.parse_results,
                cb_kwargs={'cnpj': cnpj, 'remaining': next_remaining, 'form_action': form_action, 'cpf_fields': cpf_fields},
                dont_filter=True,
                headers=headers,
            )
            return


        paged = set()
        for a in response.xpath('//a[@href]'):
            text = (a.xpath('string(.)').get() or '').strip().lower()
            href = a.xpath('./@href').get()
            if not href:
                continue
            if text in ('próxima', 'proxima', 'next', '>', '»') or a.xpath('./@rel').get() == 'next' or re.match(r'^\d+$', text):
                url = response.urljoin(href)
                if url not in paged:
                    paged.add(url)
                    headers = {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'pt-BR,pt;q=0.9',
                        'Referer': response.url,
                    }
                    try:
                        self.logger.debug('Agendamento paginação: text=%s url=%s', text, url)
                    except Exception:
                        pass
                    yield scrapy.Request(
                        url,
                        callback=self.parse_results,
                        cb_kwargs={'cnpj': cnpj, 'form_action': form_action, 'cpf_fields': cpf_fields, 'remaining': remaining},
                        dont_filter=True,
                        headers=headers,
                    )
        try:
            total_text = response.xpath('//span[@class="texto_consulta"]/text()').get() or ''
            total_match = re.search(r"(\d+)", total_text.replace('.', ''))
            if total_match:
                total = int(total_match.group(1))
                per_page = scraped_count or 10
                pages = math.ceil(total / per_page)
                sample = response.xpath('//table[contains(@class, "consulta_paginas")]//a[@href]/@href').get()
                if sample:
                    base_href = sample.rsplit('/', 1)[0]
                    scheduled = 0
                    for idx in range(1, pages):
                        page_url = response.urljoin(f"{base_href}/{idx}")
                        if page_url not in paged:
                            paged.add(page_url)
                            scheduled += 1
                            yield scrapy.Request(
                                page_url,
                                callback=self.parse_results,
                                cb_kwargs={'cnpj': cnpj, 'form_action': form_action, 'cpf_fields': cpf_fields, 'remaining': remaining},
                                dont_filter=True,
                                headers=headers,
                            )
                    try:
                        self.logger.debug('Agendadas %d páginas adicionais (total=%d per_page=%d)', scheduled, total, per_page)
                    except Exception:
                        pass
        except Exception:
            pass
