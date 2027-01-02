"""What can go wrong with the HR website, in words that can stand in the report."""


class SiteError(Exception):
    reason = "the website did not work as expected"


class SiteTimeout(SiteError):
    reason = "the website did not answer in time"


class SiteUnavailable(SiteError):
    reason = "the website could not be reached"


class PageChanged(SiteError):
    reason = "the page does not look as expected"


class SaveNotConfirmed(SiteError):
    reason = "the website did not confirm the save"


class BrowserLost(SiteError):
    reason = "the browser stopped working"
