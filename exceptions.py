class NotOkStatusError(Exception):
    """Класс исключения ошибки статуса ответа от API."""


class EmptyJsonError(Exception):
    """Класс исключения отсутствия ключа JSON."""


class JsonError(Exception):
    """Класс исключения для ошибок ответа API."""
