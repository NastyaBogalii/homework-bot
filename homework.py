import logging
import os
import sys
import time
from http import HTTPStatus
import requests

from exceptions import NotOkStatusError, EmptyJsonError, JsonError
from telebot import TeleBot
from dotenv import load_dotenv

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

CHANGE_STATUS_PHRASE = (
    'Изменился статус проверки работы "{homework_name}". {verdict}')

NO_VARIABLES = (
    'Отсутствуют обязательные переменные окружения: {missing_variables}.')

PROGRAMM_STOP_WORK = (
    'Программа принудительно остановила работу из-за отсутствия'
    'обязательных переменных окружния: {missing_variables}.')

TRIAL_MASSAGE = 'Попытка отправки соoбщения: {message}'

SUCCESSFUL_DEPARTURE = 'Сообщение отправлено: {message}'

FAILED_DEPARTURE = 'Ошибка {error} при отправке сообщения: {message}'

SENDING_REQUEST = (
    'Отправлен запрос API {url}. Параметры: headers = {headers}, '
    'params = {params}.'
)

FAILED_REQUEST = (
    'Сбой в работе программы: Во время подключения к эндпоинту {url}. '
    'Параметры: headers = {headers}, params = {params} произошла ошибка.'
    'Текст исключения: не удаётся установить соединение с сервером.')


HTTP_ERROR = (
    'Ошибка HTTP: {status_code} при запросе к эндпоинту: {url}. '
    'Параметры запроса: headers = {headers}, params = {params}.'
    'Текст исключения: статус ответа API не OK.')

API_DICT = 'В ответе API тип данных не dict, a {data_type}'

API_LIST = (
    'В ответе API под ключом homeworks тип данных не list, '
    'a {data_type}')

NO_STATUS_KEY = 'В ответе API домашнего задания нет ключа status'

EMPTY_RESPONSE = 'Пришёл пустой ответ от API'

NO_HOMEWORK_KEY = 'В ответе API домашнего задания нет ключа homework_name'

UNEXPECTED_ACCEPTANCE = 'Неожиданное принятое значение: {status}'

NO_NEW_STATUS = 'Отсутствуют новые статусы домашних работ.'

CURRENT_STATUS = 'Текущий статус домашней работы: {message}'

FAILURE = 'Сбой в работе программы: {error}'


def check_tokens():
    """Проверка доступа переменных окружения."""
    missing_variables = [token for token in VARIABLES if not globals()[token]]

    if missing_variables:
        logging.critical(
            NO_VARIABLES.format(*missing_variables)
        )
        raise ValueError(
            PROGRAMM_STOP_WORK.format(*missing_variables)
        )


def send_message(bot, message):
    """Отправка сообщений в чат Telegram."""
    try:
        logging.debug(TRIAL_MASSAGE.format(message))
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logging.debug(SUCCESSFUL_DEPARTURE.format(message))
        return True
    except Exception as error:
        logging.exception(FAILED_DEPARTURE.format(error, message))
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
    except requests.RequestException:
        raise ConnectionError(
            FAILED_REQUEST.format(**request_parametrs),
        )
    if response.status_code != HTTPStatus.OK:
        raise NotOkStatusError(
            HTTP_ERROR.format(response.status_code, **request_parametrs)
        )
    if response.json()['error']:
        raise JsonError(**response)
    if response.json()['code']:
        raise JsonError(**response)
    return response.json()


def check_response(response):
    """Проверка ответа API на соотвествие документации."""
    if not isinstance(response, dict):
        raise TypeError(API_DICT.format(type(response)))

    if 'homeworks' not in response:
        raise EmptyJsonError(EMPTY_RESPONSE)

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError(API_LIST.format(type(homeworks)))
    return homeworks


def parse_status(homework):
    """Извлекает статус домашней работы."""
    if 'status' not in homework:
        raise KeyError(NO_STATUS_KEY)
    status = homework.get('status')
    if 'homework_name' not in homework:
        raise KeyError(NO_HOMEWORK_KEY)
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(UNEXPECTED_ACCEPTANCE.format(status))
    return CHANGE_STATUS_PHRASE.format(
        *[homework.get('homework_name'), HOMEWORK_VERDICTS.get(status)])


def main():
    """Основная логика работы бота."""
    check_tokens()
    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    last_message = ''

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if not homeworks:
                logging.debug(NO_NEW_STATUS)
                continue
            message = parse_status(homeworks[0])
            logging.debug(CURRENT_STATUS.format(message))
            if message != last_message and send_message(bot, message):
                last_message = message
                timestamp = response.get('current_date', timestamp)

        except Exception as error:
            error_message = FAILURE.format(error)
            logging.exception(message)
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
            logging.FileHandler(__file__ + '.log', encoding='utf-8'),
        ]
    )
    logger = logging.getLogger(__name__)
    main()
