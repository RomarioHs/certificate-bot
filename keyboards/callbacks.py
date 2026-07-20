from aiogram.filters.callback_data import CallbackData


class RequestAction(CallbackData, prefix="req"):
    action: str          # approve | reject
    request_id: int


class PlaceChoice(CallbackData, prefix="place"):
    request_id: int
    place: int


class TypeChoice(CallbackData, prefix="ctype"):
    request_id: int
    place: int
    type_id: int

class MinutesChoice(CallbackData, prefix="min"):
    request_id: int
    minutes: int


class CertAction(CallbackData, prefix="cert"):
    action: str
    certificate_id: int

class SuperMenu(CallbackData, prefix="sa"):
    section: str          # root | clubs | admins | search | stats | log


class ClubAction(CallbackData, prefix="sac"):
    action: str           # view | rename | toggle | add
    club_id: int = 0


class AdminAction(CallbackData, prefix="saa"):
    action: str           # view | toggle | clubs | add_manual | add_recent
    admin_id: int = 0


class AdminClubToggle(CallbackData, prefix="sact"):
    admin_id: int
    club_id: int


class AdminClubsSave(CallbackData, prefix="sacs"):
    admin_id: int


class PickUser(CallbackData, prefix="sapu"):
    user_id: int


class SearchMode(CallbackData, prefix="sas"):
    mode: str             # cert | user

class MyCerts(CallbackData, prefix="my"):
    section: str          # active | history
    page: int = 0


class MyCertView(CallbackData, prefix="myc"):
    certificate_id: int
    back: str = "active"


class MyCertQr(CallbackData, prefix="myq"):
    certificate_id: int