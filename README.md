# Обёртка над Keitaro

Приложение на Vue 3 и FastAPI для создания кампаний и редактирования офферов в Keitaro. PostgreSQL хранит информацию о повторных запросах, закреплённых долях и удалённых из потока офферах. Сами кампании и потоки хранятся в Keitaro.

## Запуск

Понадобятся Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22.12+ и PostgreSQL. Команды ниже выполняются из корня репозитория. Для локальной базы можно использовать Docker Compose.

1. Войдите через GitHub в [админку тестового стенда](https://keitaro-for-tests.etolegko.com/admin/). Нажмите **API ключ** в верхней панели.
2. Скопируйте `.env.example` в `.env` и вставьте значение ключа в `KEITARO_API_KEY` без префикса `Api-Key:`. Для своей базы задайте `DATABASE_URL`, для другого трекера укажите полный адрес Admin API в `KEITARO_BASE_URL`.
3. Запустите PostgreSQL и примените миграции.

```sh
docker compose up -d --wait postgres
uv sync --project backend --locked --python 3.12
uv run --project backend --locked alembic -c backend/alembic.ini upgrade head
```

Compose открывает PostgreSQL на `127.0.0.1:5433`. Если у вас уже есть сервер PostgreSQL, создайте на нём пустую базу, обновите `DATABASE_URL` и выполните две команды `uv`.

В первом терминале запустите API. Параметр `--loop` обеспечивает совместимость Psycopg с Windows.

```sh
uv run --project backend --locked uvicorn keitaro_wrapper.main:app --loop asyncio:SelectorEventLoop --port 8000
```

Во втором терминале запустите Vue.

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Интерфейс откроется на [localhost:5173](http://localhost:5173), Swagger UI доступен на [localhost:8000/docs](http://localhost:8000/docs). Vite проксирует запросы `/api` в FastAPI. После `npm --prefix frontend run build` перезапущенный FastAPI также раздаёт собранный интерфейс на [localhost:8000](http://localhost:8000).

## Работа с кампаниями

- **Создание.** Укажите название, двухбуквенный код страны ISO 3166-1 и оффер. Домен, группу и источник можно выбрать из справочников Keitaro. Если в справочнике только один вариант, приложение подставит его. Первый поток направляет посетителей из указанной страны на Google. Второй обрабатывает оставшийся трафик и направляет его на выбранный оффер. Кампания включается после создания обоих потоков.
- **Редактирование.** Выберите кампанию и поток для офферов. Добавляйте офферы по названию или ID, удаляйте их и при необходимости возвращайте. **Опубликовать** применяет черновик в Keitaro, **Отменить** возвращает данные к последней загруженной версии. При конфликте сначала загрузите актуальную версию потока.
- **Доли.** Закреплённая доля остаётся заданной, остаток делится поровну между остальными активными офферами. Округление распределяется по порядку строк. Например, 25% закреплённой доли оставят двум остальным офферам 38% и 37%. Сумма активных долей равна 100%, пустой поток имеет 0%. После публикации удалённый оффер показывается с 0% и доступен для восстановления, пока он есть в каталоге.

Тестовый стенд позволяет проверить конфигурацию кампаний и доли офферов. Он не моделирует переходы пользователей и не отдаёт статистику.

При повторной отправке с тем же заголовком `Idempotency-Key` API возвращает предыдущий результат или завершает частично созданную кампанию. Используйте один ключ для повторов одного и того же запроса.

## Миграции и проверки

`upgrade head` создаёт обе таблицы. `downgrade -1` откатывает последнюю миграцию и удаляет сохранённые настройки долей и историю удалённых офферов в локальной БД. Миграции работают с PostgreSQL приложения.

```sh
uv run --project backend --locked alembic -c backend/alembic.ini current
uv run --project backend --locked alembic -c backend/alembic.ini check
uv run --project backend --locked pytest backend/tests
uv run --project backend --locked ruff check backend
uv run --project backend --locked ty check backend/src backend/tests
npm --prefix frontend run build
```

Интеграционные тесты используют отдельную базу PostgreSQL и подменяют ответы Keitaro. Создайте отдельную пустую БД, укажите её адрес в `DATABASE_URL`, примените к ней `upgrade head` и запустите pytest с тем же адресом в `TEST_DATABASE_URL`. Без `TEST_DATABASE_URL` выполняются проверки HTTP-контракта Keitaro.

[Полное ТЗ](https://app.notion.com/p/mnovikov/Adrobot-2b01eb78a7bb80a1b188c3a4a1cad55e) · [Демонстрация редактора](https://youtu.be/jNloscEWCjA) · [Документация API стенда](https://keitaro-for-tests.etolegko.com/admin/#!/docs/)
