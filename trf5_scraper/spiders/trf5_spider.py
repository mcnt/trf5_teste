import re
import scrapy
from urllib.parse import urljoin
import dateparser
from trf5_scraper.items import ProcessoItem

class Trf5Spider(scrapy.Spider):
    name = 'trf5'
    allowed_domains = ['www5.trf5.jus.br', 'cp.trf5.jus.br', 'www.trf5.jus.br', 'portal.trf5.jus.br']
    start_urls = ['http://www5.trf5.jus.br/cp/']

    def __init__(self, processes=None, cnpj=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.processes = [p.strip() for p in processes.split(',')] if processes else []
        self.cnpj = cnpj

    def parse(self, response):
        form = response.xpath('//form')[0] if response.xpath('//form') else None

        if self.processes:
            for proc in self.processes:
                yield from self._submit_search(response, form, proc)
        elif self.cnpj:
            candidates = ['filtro_CPFCNPJ', 'filtroCPF2', 'filtro', 'campo_cnpj', 'filtroCPF']
            variants = {self.cnpj, re.sub(r'\D', '', self.cnpj)}
            extras_list = [{}, {'exata': 'on'}, {'mostrarInativos': 'on'}, {'ordenacao': 'Data', 'exata': 'on'}]
            for f in candidates:
                for val in variants:
                    for extras in extras_list:
                        formdata = {f: val}
                        formdata.update(extras)
                        yield scrapy.FormRequest.from_response(
                            response, formxpath='//form', formdata=formdata,
                            callback=self.parse_search_results,
                            cb_kwargs={'query': self.cnpj, 'attempt': f'{f}={val} {extras}'}
                        )

    def _submit_search(self, response, form, proc):
        if not form:
            yield scrapy.Request(urljoin(response.url, f'?numero={proc}'),
                                 callback=self.parse_search_results, cb_kwargs={'query': proc})
            return
        candidates = ['numOriginario', 'numProcessExec', 'numRequisitorio', 'numero_processo',
                      'numProcesso', 'numProcess', 'filtro']
        field = self._select_form_field(response, candidates)
        variants = {proc, re.sub(r'\D', '', proc)}

        for f in [field] + [c for c in candidates if c != field]:
            for val in variants:
                formdata = {f: val, 'exata': 'on'}
                yield scrapy.FormRequest.from_response(
                    response, formxpath='//form', formdata=formdata,
                    callback=self.parse_search_results, cb_kwargs={'query': proc}
                )

    def _select_form_field(self, response, candidates):
        inputs = response.xpath('//form//input/@name').getall()
        for c in candidates:
            for i in inputs:
                if c.lower() in i.lower():
                    return i
        return None

    def parse_search_results(self, response, query=None, **_):
        proc_pattern = r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}"
        anchors = response.xpath('//a[string-length(normalize-space(.))>0]')
        found_any = False
        for a in anchors:
            text = (a.xpath('string(.)').get() or '').strip()
            if not text:
                continue
            m = re.search(proc_pattern, text)
            if not m:
                m = re.search(r"\d{4,}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", text)
            if not m:
                continue
            found_any = True
            row = a.xpath('ancestor::tr[1]')
            cols = [c.xpath('string(.)').get(default='').strip() for c in row.xpath('.//td')]
            item = ProcessoItem()
            item['numero_processo'] = m.group(0)
            item['numero_legado'] = ''
            item['data_autuacao'] = None
            item['envolvidos'] = []
            item['relator'] = ''
            item['movimentacoes'] = []
            item['source'] = response.url
            item['discovered_by'] = 'cnpj'
            item['cnpj_consultado'] = query
            if len(cols) >= 2:
                item['classe'] = cols[1]
            if len(cols) >= 3:
                item['data_movimento'] = cols[2]
            if len(cols) >= 4:
                item['hora_movimento'] = cols[3]
            if len(cols) >= 5:
                item['ultima_movimentacao'] = cols[4]
            yield item
        if found_any:
            return

        links = response.xpath('//a[contains(@href, "processo") or contains(text(), "-")]/@href').getall()
        if not links:
            links = response.xpath('//a[@href]/@href').re(r'.*(\d{4,}).*')

        portal_links = [href for href in links if 'portal.trf5.jus.br' in href]
        if portal_links:
            proc_pattern = r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}"
            found = set(re.findall(proc_pattern, response.text))
            form = response.xpath('//form')[0] if response.xpath('//form') else None
            if found:
                for proc in found:
                    yield from self._submit_search(response, form, proc)
                return
            for href in portal_links:
                url = urljoin(response.url, href.strip())
                yield scrapy.Request(url, callback=self.parse_process)
            return

        for href in links:
            yield scrapy.Request(urljoin(response.url, href.strip()), callback=self.parse_process)

        if self._looks_like_process_page(response):
            yield from self.parse_process(response)

    def _looks_like_process_page(self, response):
        text = ' '.join(response.xpath('//body//text()').getall()).lower()
        return any(k in text for k in ['relator', 'movimenta', 'autuação', 'autuacao'])

    def parse_process(self, response):
        item = ProcessoItem()
        html_text = response.text
        proc_pattern = r'\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}'
        proc_text = response.xpath("//p[contains(., 'PROCESSO Nº')]//text()").get()
        item['numero_processo'] = re.search(proc_pattern, proc_text or html_text)
        item['numero_processo'] = item['numero_processo'].group(0) if item['numero_processo'] else None
        numero_legado = response.xpath(
            "//td[contains(., 'PROC. ORIGIN')]/u/text() | "
            "//td[contains(., 'PROC. ORIGIN')]/text()"
        ).re_first(r'\d+')
        item['numero_legado'] = numero_legado or ''
        data_aut = response.xpath("//*[contains(., 'AUTUADO EM')]/text()").re_first(r'\d{2}/\d{2}/\d{4}')
        item['data_autuacao'] = self._parse_date(data_aut)
        item['envolvidos'] = self._parse_envolvidos(response)
        item['relator'] = self._parse_relator(response)
        item['movimentacoes'] = self._parse_movimentacoes(response)
        if not item['numero_processo'] and item['numero_legado']:
            item['numero_processo'] = item['numero_legado']
        yield item

    def _parse_envolvidos(self, response):
        table = response.xpath("//table[.//td[contains(., 'APTE') or contains(., 'APDO')]]")
        if not table:
            return []
        envolvidos = []
        for tr in table.xpath('.//tr'):
            tds = [td.xpath('string(.)').get(default='').strip() for td in tr.xpath('.//td')]
            if len(tds) >= 2 and tds[0].strip():
                envolvidos.append({'papel': tds[0].strip(), 'nome': tds[1].strip(': ').strip()})
        return envolvidos

    def _parse_relator(self, response):
        rel = ' '.join(response.xpath("//td[contains(., 'RELATOR')]/following-sibling::td[1]//text()").getall())
        rel = re.sub(r'(?i)(relator|desembargador(a)?|federal|exmo\.?|sr(a)?|dr\.?|doutor)', '', rel)
        return re.sub(r'\s+', ' ', rel).strip()

    def _parse_movimentacoes(self, response):
        movs = []
        for a in response.xpath("//a[starts-with(@name, 'mov_')]"):
            date_text = a.xpath('text()').get()
            table = a.xpath('ancestor::table[1]')
            text = ' '.join(table.xpath('.//tr[position()>1]//text()').getall()).strip() if table else ''
            movs.append({'data': self._parse_date(date_text), 'texto': text})
        return movs

    def _parse_date(self, text):
        if not text:
            return None
        parsed = dateparser.parse(text, languages=['pt'])
        return parsed.isoformat() if parsed else text
