import logging
import os
import sys
import time
from http import HTTPStatus
import requests

from exceptions import NotOkStatusError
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


def check_tokens():
    """Проверка доступа переменных окружения."""
    missing_variables = []
    for token in VARIABLES:
        for name, variable in globals()[token]:
            if variable:
                logging.debug(
                    f'Переменная окружения {name} '
                    f'= {variable} поступила корректно')
            else:
                missing_variables.append(name)
    if missing_variables:
        logging.critical(
            f'Отсутствуют обязательные переменные окружения: '
            f'{", ".join(missing_variables)}'
        )
        raise Exception(
            'Программа принудительно остановила работу из-за отсутствия'
            'обязательных переменных окружния'
        )


def send_message(bot, message):
    """Отправка сообщений в чат Telegram."""
    try:
        logging.debug(f'Попытка отправки соoбщения: {message}')
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logging.debug(f'Сообщение отправлено: {message}')
        return True
    except Exception as error:
        logging.exception(f'Ошибка {error} при отправке сообщения: {message}')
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
            'Параметры: headers = {headers} произошла ошибка.'
            'Текст исключения: {text}'
        )
    if response.status_code != (HTTPStatus.OK):
        raise NotOkStatusError(
            'Ошибка HTTP: {status_code}. Параметры запроса: '
            'headers = {headers}, params = {params}.'
        )
    return response.json()


def check_response(response):
    """Проверка ответа API на соотвествие документации."""
    if 'homeworks' not in response:
        raise KeyError('Пришёл пустой ответ от API')

    if not isinstance(response, dict):
        data_type = type(response)
        raise TypeError(
            f'В ответе API тип данных не dict, a {data_type}.')

    homeworks = response.get('homeworks')
    if not isinstance(homeworks, list):
        data_type = type(homeworks)
        raise TypeError(
            f'В ответе API под ключом homeworks тип данных не list, '
            f'a {data_type}')

    return homeworks


def parse_status(homework):
    """Извлекает статус домашней работы."""
    if 'status' not in homework:
        raise KeyError('В ответе API домашнего задания нет ключа status')
    status = homework.get('status')
    if 'homework_name' not in homework:
        raise KeyError(
            'В ответе API домашнего задания нет ключа homework_name')
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(
            f'Неожиданное принятое значение: {homework.get('status')}')
    parameters = {
        'homework_name': homework.get('homework_name'),
        'verdict': HOMEWORK_VERDICTS.get(status)
    }
    return CHANGE_STATUS_PHRASE.format(**parameters)


def main():
    """Основная логика работы бота."""
    check_tokens()
    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    homeworks_status_dict = {}

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if homeworks:
                verdict = parse_status(homeworks[0])
            else:
                verdict = 'Нет новых статусов.'
            if verdict != homeworks_status_dict.get('verdict'):
                if send_message(bot, verdict):
                    homeworks_status_dict['verdict'] = verdict
                    timestamp = response.get('current_date', timestamp)
            else:
                logger.info(f'Нет изменений в статусе: {verdict}')

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logger.error(message)
            if verdict != homeworks_status_dict.get('verdict'):
                send_message(bot, message)
                homeworks_status_dict['verdict'] = verdict

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s, %(levelname)s, %(message)s',
    )
    logger = logging.getLogger(__name__)
    handler = logging.StreamHandler(stream=sys.stdout)
    logger.addHandler(handler)
    main()
