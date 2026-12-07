from datetime import date, datetime

from pywikibot import Site
from pywikibot.site import BaseSite

from service.ws_re.register.repo import DataRepo
from service.ws_re.register.statistic.base import past_years, statistic_volume_names
from service.ws_re.register.statistic.chart import HistoryCharts
from service.ws_re.register.statistic.picture import ProofReadPicture
from tools.bots.cloud_bot import CloudBot


class ReStatistic(CloudBot):
    def task(self) -> bool:
        assert self.wiki is not None
        # the statistic is built from the register data, make sure it is up to date before anything is printed
        DataRepo(update_repo=True)
        today = datetime.now().date()
        commons = Site(code="commons", fam="commons", user="THEbotIT")
        # the picture of a past year shows the state at its end, the one of the current year the state of today.
        # An unchanged picture isn't uploaded again.
        for year in past_years(today.year):
            ProofReadPicture(commons, self.logger, date(year, 12, 31)).update()
        ProofReadPicture(commons, self.logger, today).update()
        for volume_name in statistic_volume_names():
            ProofReadPicture(commons, self.logger, today).update_volume(volume_name)
        self.update_history_chart(today, commons)
        return True

    def update_history_chart(self, today: date, commons: BaseSite) -> None:
        assert self.wiki is not None
        HistoryCharts(self.wiki, commons, self.logger).update(today)


if __name__ == "__main__":  # pragma: no cover
    WS_WIKI = Site(code="de", fam="wikisource", user="THEbotIT")
    with ReStatistic(wiki=WS_WIKI, debug=True, log_to_wiki=False) as bot:
        bot.run()
