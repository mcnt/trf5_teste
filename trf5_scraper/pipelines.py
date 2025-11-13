import json
import re
import os
from datetime import datetime



class JsonLinesPipeline:
    """Simple JSON Lines pipeline. Writes items to the file specified by settings OUTPUT_FILE.

    Do not commit the output file to the repo. It's kept configurable.
    """

    def __init__(self, output_file):
        self.output_file = output_file
        self.file = None
        self._seen = set()

    @classmethod
    def from_crawler(cls, crawler):
        output_file = crawler.settings.get('OUTPUT_FILE', 'output.jl')
        return cls(output_file)

    def open_spider(self, spider):
        dirname = os.path.dirname(self.output_file)
        if dirname and not os.path.exists(dirname):
            os.makedirs(dirname, exist_ok=True)
        self.file = open(self.output_file, 'w', encoding='utf-8')

    def close_spider(self, spider):
        if self.file:
            self.file.close()

    def process_item(self, item, spider):
        obj = dict(item)
        for k, v in obj.items():
            if isinstance(v, datetime):
                obj[k] = v.isoformat()
        chave = obj.get('numero_processo') or obj.get('numero_legado')

        proc_pattern = r"\d{4,}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}"
        if chave and isinstance(chave, str):

            if re.search(r'[A-Za-zÀ-ÖØ-öø-ÿ]', chave) and not re.search(proc_pattern, chave):
                spider.logger.debug(f'JsonLinesPipeline: skipping non-process chave={chave!r}')
                return item
        if chave:
            if chave in self._seen:
                spider.logger.debug(f'JsonLinesPipeline: skipping duplicate numero_processo={chave}')
                return item
            self._seen.add(chave)

        line = json.dumps(obj, ensure_ascii=False)
        self.file.write(line + "\n")
        return item


