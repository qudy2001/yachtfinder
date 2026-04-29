from pipeline.sources.base import SourceConfig
from pipeline.sources.boats_com import BoatsComSource
from pipeline.sources.boattrader_com import BoattraderComSource
from pipeline.sources.boatsandoutboards_co_uk import BoatsAndOutboardsCoUkSource
from pipeline.sources.yachtworld_co_uk import YachtworldCoUkSource


def get_sources():
    return [
        BoatsComSource(SourceConfig(source_id="boats.com", base_url="https://uk.boats.com")),
        YachtworldCoUkSource(
            SourceConfig(source_id="yachtworld.co.uk", base_url="https://www.yachtworld.co.uk")
        ),
        BoattraderComSource(
            SourceConfig(source_id="boattrader.com", base_url="https://www.boattrader.com")
        ),
        BoatsAndOutboardsCoUkSource(
            SourceConfig(
                source_id="boatsandoutboards.co.uk",
                base_url="https://www.boatsandoutboards.co.uk",
            )
        ),
    ]
