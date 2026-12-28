"""pdw.campaign.*: the Promotions page (campaign.swf)."""
from api.routes import Query, endpoint, query_int
from utils import promotions, save_data
from utils.promotions import PROMOTIONS


def _refused(reason: str) -> dict:
    return {"error": {"code": 400, "details": {"campaign": reason}}}


@endpoint("pdw.campaign.campaign_list")
def campaign_list(_query: Query) -> dict:
    """Return the promotions. The site's front page asks for them too, without a login."""
    return {"campaign_list": promotions.listed()}


@endpoint("pdw.campaign.campaign_detail")
def campaign_detail(query: Query) -> dict:
    """Return a promotion, and whether the player can take part."""
    return {"campaign": promotions.detail(PROMOTIONS[query_int(query, "campaign_id", 0)])}


@endpoint("pdw.campaign.campaign_id_check", methods=("POST",))
def campaign_id_check(query: Query) -> dict:
    """Check the password (word) or the chosen Pokémon (sub_id) of a promotion, and start its gift scene."""
    save_data.require_gscd()
    promotion = PROMOTIONS[query_int(query, "campaign_id", 0)]
    entered = promotions.enter(promotion, query.get("word", ""), query_int(query, "sub_id", 0))
    return _refused(entered) if isinstance(entered, str) else entered


@endpoint("pdw.campaign.campaign_clear", methods=("POST",))
def campaign_clear(query: Query) -> dict:
    """Hand over the gift at the end of the gift scene."""
    save_data.require_gscd()
    if not promotions.clear(PROMOTIONS[query_int(query, "campaign_id", 0)], query.get("result", "")):
        return _refused(promotions.words("wrong_word"))
    return {}
