from aiogram.fsm.state import State, StatesGroup


class RejectRequest(StatesGroup):
    waiting_reason = State()

class IssueCertificate(StatesGroup):
    waiting_minutes = State()


class SpendCertificate(StatesGroup):
    waiting_minutes = State()

class ClubForm(StatesGroup):
    waiting_name = State()
    waiting_new_name = State()


class AdminForm(StatesGroup):
    waiting_telegram_id = State()


class SearchForm(StatesGroup):
    waiting_query = State()