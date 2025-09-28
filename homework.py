import logging
import os
import sys
import time
from http import HTTPStatus
from json.decoder import JSONDecodeError

import requests
import telegram
from dotenv import load_dotenv
from exceptions import EmptyResponseFromApiError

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


def check_tokens():
    """Проверка доступа переменных окружения."""
    variables = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'TELEGRAM_TOKEN': TELEGRAM_TOKEN,
        'TELEGRAM_CHAT_ID': TELEGRAM_CHAT_ID
    }
    all_variables = True

    for name, variable in variables:
        if variable:
            logging.debug(
                f'Переменная окружения {name} = {variable} поступила корректно'
            )
        else:
            logging.critical(
                f'Отсутствует обязательная переменная окружения {name}'
            )
            all_variables = False

    if not all_variables:
        raise SystemExit(
            'Программа принудительно остановила работу из-за отсутствия'
            'обязательныз переменныз окружния'
        )


def send_message(bot, message):
    """Отправка сообщений в чат Telegram."""
    try:
        logging.debug(f'Попытка отправки соoбщения: {message}')
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logging.debug(f'Сообщение отправлено: {message}')
        return True
    except telegram.TelegramError as tg_error:
        logging.error(f'Ошибка {tg_error} при отправке сообщения: {message}')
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
        logging.error('При запросе к API возникает исключение.')
        raise ConnectionError(
            'Сбой в работе программы: Во время подключения к эндпоинту {url} '
            'произошла непредвиденная ошибка.'
        )
    if response.status_code != (HTTPStatus.OK or HTTPStatus.BAD_REQUEST
                                or HTTPStatus.UNAUTHORIZED):
        logging.error('Ощибка ответа от API Практикума')
        raise requests.HTTPError(
            'Ошибка HTTP: {status_code}. Причина {reason}. '
            'Текст ответа: {text}.'.format(**response)
        )
    try:
        logging.debug('Запрос к энпоинду API-сервиса выполнен успешно.')
        return response.json()
    except JSONDecodeError:
        logging.error('Ошибка преобразования ответа API в json')


def check_response(response):
    """Проверка ответа API на соотвествие документации."""
    homeworks = response.get('homeworks')
    if not isinstance(response, dict):
        logging.error('В ответе API тип данных не dict')
        raise TypeError
    if 'homeworks' not in response:
        logging.error('Пришёл пустой ответ от API')
        raise EmptyResponseFromApiError
    if not isinstance(homeworks, list):
        logging.error('В ответе API под ключом homeworks - тип данных не list')
        raise TypeError
    if len(homeworks) == 0:
        logging.debug('Обновления статуса домашней работы нет')
        pass
    return homeworks[0]


def parse_status(homework):
    """Извлекает статус домашней работы."""
    if homework.get('homework_name') not in homework:
        logging.error('В ответе API домашнего задания нет ключа homework_name')
        raise KeyError
    if homework.get('status') not in homework:
        logging.error('В ответе API домашнего задания нет ключа status')
        raise KeyError
    if homework.get('status') not in HOMEWORK_VERDICTS:
        logging.error(
            f'Неожиданное принятое значение: {homework.get('status')}')
        raise ValueError
    homework_name = homework.get('homework_name')
    verdict = HOMEWORK_VERDICTS.get(homework.get('status'))
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    bot = telegram.Bot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())

    if not check_tokens():
        logging.critical('Отсутствуют обязательные переменные окружения')
        sys.exit()

    while True:
        try:
            response = get_api_answer(timestamp)
            homework = check_response(response)
            if homework is not None:
                status = parse_status(homework)
                send_message(bot, status)
            timestamp = response.get('current_date')

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            send_message(bot, message)

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        filemode='w',
        format='%(asctime)s, %(levelname)s, %(message)s'
    )
    logger = logging.getLogger(__name__)
    handler = logging.StreamHandler(stream=sys.stdout)
    logger.addHandler(handler)
    main()
