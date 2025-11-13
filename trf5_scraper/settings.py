BOT_NAME = 'trf5_scraper'

SPIDER_MODULES = ['trf5_scraper.spiders']
NEWSPIDER_MODULE = 'trf5_scraper.spiders'

ROBOTSTXT_OBEY = False

CONCURRENT_REQUESTS = 4
DOWNLOAD_DELAY = 0.5

# Pipelines
ITEM_PIPELINES = {
    'trf5_scraper.pipelines.JsonLinesPipeline': 300,
}

OUTPUT_FILE = 'output.jl'


LOG_LEVEL = 'INFO'
