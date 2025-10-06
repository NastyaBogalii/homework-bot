import logging
import os
import sys
import time
from http import HTTPStatus

import requests
from dotenv import load_dotenv
from exceptions import JsonRequestError, NotOkStatusError
from telebot import TeleBot

load_dotenv()


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}

VARIABLES = ['PRACTICUM_TOKEN', 'TELEGRAM_CHAT_ID', 'TELEGRAM_TOKEN']

NO_VARIABLES = (
    'Отсутствуют обязательные переменные окружения: {missing_variables}'
)

PROGRAMM_STOP_WORK = (
    'Программа принудительно остановила работу из-за отсутствия '
    'обязательных переменных окружния: {missing_variables}'
)

SENDING_ATTEMP = 'Попытка отправки соoбщения: {message}'

SUCCESSFUL_SENDING = 'Сообщение отправлено: {message}'

FAILED_SENDING = 'Ошибка {error} при отправке сообщения: {message}'

SENDING_REQUEST = (
    'Отправлен запрос API {url}. Параметры: headers = {headers}, '
    'params = {params}.')

CONNECTION_ERROR = (
    'Сбой в работе программы: Во время подключения к эндпоинту {url}. '
    'Параметры: headers = {headers}, params = {params} произошла '
    'ошибка. Произошла ошибка: {text}'
)

STATUS_CODE_ERROR = (
    'Получен статус: {status_code} при запросе к эндпоинту: {url}.'
    ' Параметры запроса: headers = {headers}, params = {params}. '
)

API_NOT_DICT = 'В ответе API тип данных не dict, a {type}'

NOT_LIST_TYPE = (
    'В ответе API под ключом homeworks тип данных не list, a {type}')

NO_KEY_IN_RESPONSE = 'Пришёл ответ от API не содержащий ключа homeworks'

NO_STATUS_KEY = 'В ответе API домашнего задания нет ключа status'

NO_HOMEWORK_NAME_KEY = 'В ответе API домашнего задания нет ключа homework_name'

UNEXPECTED_VALUE = 'Неожиданное принятое значение: {status}'

CHANGED_STATUS = (
    'Изменился статус проверки работы "{homework_name}". {verdict}')

NO_NEW_STATUS = 'Отсутствуют новые статусы домашних работ.'

CURRENT_STATUS = 'Текущий статус домашней работы: {message}'

PROGRAM_MALFUNCTION = 'Сбой в работе программы: {message}'

JSON_REQUEST_ERROR = (
    'Проблема: {problem}'
    'Параметры запроса к эндпоинту {url}: '
    'headers = {headers}, params = {params}.'
)


def check_tokens():
    """Проверка доступа переменных окружения."""
    missing_variables = [token for token in VARIABLES if not globals()[token]]

    if missing_variables:
        logging.critical(
            NO_VARIABLES.format(missing_variables=missing_variables)
        )
        raise ValueError(
            PROGRAMM_STOP_WORK.format(missing_variables=missing_variables)
        )


def send_message(bot, message):
    """Отправка сообщений в чат Telegram."""
    try:
        logging.debug(SENDING_ATTEMP.format(message=message))
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logging.debug(SUCCESSFUL_SENDING.format(message=message))
        return True
    except Exception as error:
        logging.error(FAILED_SENDING.format(
            error=error, message=message), exc_info=True)
        return False


def get_api_answer(timestamp):
    """Делает запрос к эндпоинту API-сервиса."""
    request_parametrs = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': {'from_date': timestamp}
    }

    logging.debug(
        SENDING_REQUEST.format(**request_parametrs)
    )

    try:
        response = requests.get(**request_parametrs)
    except requests.RequestException as error:
        raise ConnectionError(
            CONNECTION_ERROR.format(text=error, **request_parametrs)
        )
    if response.status_code != HTTPStatus.OK:
        raise NotOkStatusError(
            STATUS_CODE_ERROR.format(
                status_code=response.status_code, **request_parametrs))
    data_json = response.json()
    for name in ('code', 'error'):
        if name in data_json:
            raise JsonRequestError(
                JSON_REQUEST_ERROR.format(
                    problem=data_json['code'], **request_parametrs))
    return data_json


def check_response(response):
    """Проверка ответа API на соотвествие документации."""
    if not isinstance(response, dict):
        raise TypeError(API_NOT_DICT.format(type=type(response)))

    if 'homeworks' not in response:
        raise KeyError(NO_KEY_IN_RESPONSE)

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError(
            NOT_LIST_TYPE.format(type=type(homeworks)))
    return homeworks


def parse_status(homework):
    """Извлекает статус домашней работы."""
    if 'status' not in homework:
        raise KeyError(NO_STATUS_KEY)
    if 'homework_name' not in homework:
        raise KeyError(NO_HOMEWORK_NAME_KEY)
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(UNEXPECTED_VALUE.format(status=status))
    return (
        CHANGED_STATUS.format(
            homework_name=homework['homework_name'],
            verdict=HOMEWORK_VERDICTS[status]))


def main():
    """Основная логика работы бота."""
    check_tokens()
    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    last_message = ' '

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if not homeworks:
                logging.debug(NO_NEW_STATUS)
                continue
            message = parse_status(homeworks[0])
            logging.debug(CURRENT_STATUS.format(message=message))
            if message != last_message and send_message(bot, message):
                last_message = message
                timestamp = response.get('current_date', timestamp)

        except Exception as error:
            error_message = PROGRAM_MALFUNCTION.format(error=error)
            logging.error(message)
            if (error_message != last_message
                    and send_message(bot, error_message)):
                last_message = error_message

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s, %(levelname)s, %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(f'{__file__}.log', encoding='utf-8'),
        ]
    )
    main()
