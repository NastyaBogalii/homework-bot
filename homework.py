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


def check_tokens():
    """Проверка доступа переменных окружения."""
    missing_variables = [token for token in VARIABLES if not globals()[token]]

    if missing_variables:
        logging.critical(
            f'Отсутствуют обязательные переменные окружения: '
            f'{*missing_variables, }'
        )
        raise ValueError(
            f'Программа принудительно остановила работу из-за отсутствия '
            f'обязательных переменных окружния: {*missing_variables, }'
        )


def send_message(bot, message):
    """Отправка сообщений в чат Telegram."""
    try:
        logging.debug(f'Попытка отправки соoбщения: {message}')
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logging.debug(f'Сообщение отправлено: {message}')
        return True
    except Exception as error:
        logging.error(error, exc_info=True)
        return False


def get_api_answer(timestamp):
    """Делает запрос к эндпоинту API-сервиса."""
    request_parametrs = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': {'from_date': timestamp}
    }

    logging.debug(
        'Отправлен запрос API {url}. Параметры: headers = {headers}, '
        'params = {params}.'.format(**request_parametrs)
    )

    try:
        response = requests.get(**request_parametrs)
    except requests.RequestException:
        raise ConnectionError(
            'Сбой в работе программы: Во время подключения к эндпоинту {url}. '
            'Параметры: headers = {headers}, params = {params} произошла '
            'ошибка. Текст исключения: не удаётся установить соединение с '
            'сервером.'.format(**request_parametrs)
        )
    if response.status_code != HTTPStatus.OK:
        raise NotOkStatusError(
            'Ошибка HTTP: {status_code} при запросе к эндпоинту: {url}. '
            'Параметры запроса: headers = {headers}, params = {params}. '
            'Текст исключения: статус ответа API не OK.'
            .format(response.status_code, **request_parametrs)
        )
    return response.json()


def check_response(response):
    """Проверка ответа API на соотвествие документации."""
    if not isinstance(response, dict):
        raise TypeError(
            f'В ответе API тип данных не dict, a {type(response)}')

    if 'homeworks' not in response:
        raise EmptyJsonError('Пришёл пустой ответ от API')
    if 'code' in response:
        raise JsonError(
            f'Проблема: '
            f'{response.get('message') or response.get('error')}')
    if 'error' in response:
        raise JsonError(
            f'Проблема: {response.get('error')}'
        )

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError(
            f'В ответе API под ключом homeworks тип данных не list, '
            f'a {(type(homeworks))}')
    return homeworks


def parse_status(homework):
    """Извлекает статус домашней работы."""
    if 'status' not in homework:
        raise KeyError('В ответе API домашнего задания нет ключа status')
    if 'homework_name' not in homework:
        raise KeyError(
            'В ответе API домашнего задания нет ключа homework_name')
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(
            f'Неожиданное принятое значение: {status}')
    return (
        f'Изменился статус проверки работы '
        f'"{homework.get('homework_name')}". '
        f'{HOMEWORK_VERDICTS.get(status)}')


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
                logging.debug('Отсутствуют новые статусы домашних работ.')
                continue
            message = parse_status(homeworks[0])
            logging.debug('Текущий статус домашней работы: {message}')
            if message != last_message and send_message(bot, message):
                last_message = message
                timestamp = response.get('current_date', timestamp)

        except Exception as error:
            error_message = f'Сбой в работе программы: {error}'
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
            logging.FileHandler(__file__ + '.log', encoding='utf-8'),
        ]
    )
    logger = logging.getLogger(__name__)
    main()
