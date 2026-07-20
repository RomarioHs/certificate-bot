class ServiceError(Exception):
    """Базовая ошибка бизнес-логики. Хендлер показывает message пользователю."""
    message = "Произошла ошибка"


class ClubNotSelected(ServiceError):
    message = "Сначала выберите клуб"


class TooManyPending(ServiceError):
    message = "У вас уже есть необработанная заявка. Дождитесь ответа администратора."


class DailyLimitReached(ServiceError):
    message = "Вы исчерпали лимит заявок на сегодня. Попробуйте завтра."


class RequestAlreadyProcessed(ServiceError):
    message = "Эта заявка уже обработана"


class NoAdminsAvailable(ServiceError):
    message = "Нет доступных администраторов. Обратитесь в поддержку."

class InvalidMinutes(ServiceError):
    message = "Введите число минут от 1 до 600"


class CertificateNotActive(ServiceError):
    message = "Сертификат уже использован или отменён"


class NotEnoughMinutes(ServiceError):
    message = "На сертификате меньше минут, чем вы пытаетесь списать"